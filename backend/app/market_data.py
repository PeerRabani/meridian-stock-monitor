"""Live Yahoo Finance data provider with 11,001-stock public-domain directory, on-demand full-sector scanning, and Sector Flow aggregation."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import pandas as pd

from .analytics import (
    build_fundamentals,
    build_trade_plan,
    classify_stage,
    compute_period_returns,
    compute_technicals_and_candles,
    score_stock,
)
from .brokers.moomoo import MoomooConnector
from .brokers.zerodha import ZerodhaKiteConnector
from .config import (
    DEFAULT_UNIVERSE,
    MARKETS,
    NASDAQ_BENCHMARK_NAME,
    NASDAQ_BENCHMARK_SYMBOL,
    MarketCode,
    classify_market_cap,
    normalize_symbol,
)
from .database import (
    add_custom_ticker,
    get_broker_config,
    get_cached_fundamentals,
    get_watchlist_map,
    list_custom_tickers,
    load_all_scan_entries,
    load_sector_snapshot,
    save_cached_fundamentals,
    save_scan_entry,
    save_sector_snapshot,
)
from .models import (
    DirectorySearchResponse,
    DirectoryStatsResponse,
    DirectoryStockItem,
    MarketBenchmarkStatus,
    RelativeStrengthMetrics,
    ScreenerResponse,
    SectorBatchScanResponse,
    SectorsResponse,
    StockAnalysis,
    StockDetailResponse,
)
from .sector_analytics import compute_sector_overviews, make_sector_id
from .universe_importer import (
    fetch_public_directories,
    load_bundled_directory,
    select_default_scan_universe,
)

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

FUNDAMENTAL_TYPES = ",".join(
    [
        "quarterlyOperatingRevenue",
        "quarterlyTotalRevenue",
        "trailingTotalRevenue",
        "quarterlyOperatingIncome",
        "quarterlyPretaxIncome",
        "quarterlyNetIncome",
        "trailingNetIncome",
        "quarterlyStockholdersEquity",
        "quarterlyTotalDebt",
        "quarterlyOrdinarySharesNumber",
        "annualOrdinarySharesNumber",
    ]
)


class SmallCapExcludedError(Exception):
    """Raised when Small Caps are disabled and a user tries to add a Small Cap ticker."""


class TickerNotFoundError(Exception):
    """Raised when a ticker cannot be fetched from Yahoo Finance."""


async def _fetch_chart(client: httpx.AsyncClient, symbol: str) -> Optional[Tuple[pd.DataFrame, Dict[str, Any]]]:
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?range=1y&interval=1d"
    for attempt in range(2):
        try:
            resp = await client.get(url, timeout=12.0)
            if resp.status_code != 200:
                await asyncio.sleep(0.35 * (attempt + 1))
                continue
            payload = resp.json()
            results = payload.get("chart", {}).get("result")
            if not results:
                return None
            item = results[0]
            meta = item.get("meta", {})
            timestamps = item.get("timestamp") or []
            quotes = (item.get("indicators", {}).get("quote") or [{}])[0]
            if not timestamps or not quotes.get("close"):
                return None
            df = pd.DataFrame(
                {
                    "Open": quotes.get("open"),
                    "High": quotes.get("high"),
                    "Low": quotes.get("low"),
                    "Close": quotes.get("close"),
                    "Volume": quotes.get("volume"),
                },
                index=pd.to_datetime(timestamps, unit="s", utc=True),
            )
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            df.index = df.index.normalize()
            df = df[~df.index.duplicated(keep="last")].sort_index()
            if len(df) < 30:
                return None
            return df, meta
        except Exception as exc:
            logger.debug("Chart fetch error for %s (attempt %s): %s", symbol, attempt, exc)
            await asyncio.sleep(0.35)
    return None


def _extract_series_values(result_list: List[Dict[str, Any]], key: str) -> List[Tuple[str, float]]:
    for item in result_list:
        meta_types = item.get("meta", {}).get("type") or []
        if meta_types and meta_types[0] == key:
            entries = item.get(key) or []
            out: List[Tuple[str, float]] = []
            for e in entries:
                raw = (e.get("reportedValue") or {}).get("raw")
                as_of = e.get("asOfDate")
                if raw is not None and as_of:
                    out.append((as_of, float(raw)))
            return out
    return []


async def _fetch_fundamentals_info(
    client: httpx.AsyncClient,
    symbol: str,
    last_price: float,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Fetch live crumb-free quarterly financials from Yahoo Finance timeseries API."""
    if not force_refresh:
        cached = get_cached_fundamentals(symbol, max_age_hours=12)
        if cached is not None:
            shares = cached.get("_shares")
            if shares and last_price > 0:
                live_cap = shares * last_price
                cached["marketCap"] = live_cap
                ttm_ni = cached.get("_ttm_net_income")
                if ttm_ni and ttm_ni > 0:
                    cached["trailingPE"] = live_cap / ttm_ni
                ttm_rev = cached.get("_ttm_revenue")
                if ttm_rev and ttm_rev > 0:
                    cached["priceToSalesTrailing12Months"] = live_cap / ttm_rev
            return cached

    now_ts = int(datetime.now(timezone.utc).timestamp())
    start_ts = now_ts - 60 * 60 * 24 * 600
    url = (
        f"https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{symbol}"
        f"?type={FUNDAMENTAL_TYPES}&period1={start_ts}&period2={now_ts + 86400 * 30}"
    )
    info: Dict[str, Any] = {}
    try:
        resp = await client.get(url, timeout=12.0)
        if resp.status_code == 200:
            res_list = resp.json().get("timeseries", {}).get("result") or []

            shares_q = _extract_series_values(res_list, "quarterlyOrdinarySharesNumber")
            shares_a = _extract_series_values(res_list, "annualOrdinarySharesNumber")
            shares = shares_q[-1][1] if shares_q else (shares_a[-1][1] if shares_a else None)

            ni_q = _extract_series_values(res_list, "quarterlyNetIncome")
            ni_ttm_list = _extract_series_values(res_list, "trailingNetIncome")
            rev_q = _extract_series_values(res_list, "quarterlyOperatingRevenue") or _extract_series_values(
                res_list, "quarterlyTotalRevenue"
            )
            rev_ttm_list = _extract_series_values(res_list, "trailingTotalRevenue")
            op_q = _extract_series_values(res_list, "quarterlyOperatingIncome") or _extract_series_values(
                res_list, "quarterlyPretaxIncome"
            )
            eq_q = _extract_series_values(res_list, "quarterlyStockholdersEquity")
            debt_q = _extract_series_values(res_list, "quarterlyTotalDebt")

            ttm_ni = ni_ttm_list[-1][1] if ni_ttm_list else (sum(v for _, v in ni_q[-4:]) if len(ni_q) >= 4 else None)
            ttm_rev = rev_ttm_list[-1][1] if rev_ttm_list else (sum(v for _, v in rev_q[-4:]) if len(rev_q) >= 4 else None)

            if shares and last_price > 0:
                mcap = shares * last_price
                info["marketCap"] = mcap
                info["_shares"] = shares
                if ttm_ni and ttm_ni > 0:
                    info["trailingPE"] = mcap / ttm_ni
                    info["_ttm_net_income"] = ttm_ni
                if ttm_rev and ttm_rev > 0:
                    info["priceToSalesTrailing12Months"] = mcap / ttm_rev
                    info["_ttm_revenue"] = ttm_rev

            if ttm_ni is not None and eq_q and eq_q[-1][1] > 0:
                info["returnOnEquity"] = ttm_ni / eq_q[-1][1]

            if op_q and rev_q and rev_q[-1][1] > 0:
                info["operatingMargins"] = op_q[-1][1] / rev_q[-1][1]

            if debt_q and eq_q and eq_q[-1][1] > 0:
                info["debtToEquity"] = (debt_q[-1][1] / eq_q[-1][1]) * 100.0

            if len(ni_q) >= 5 and abs(ni_q[-5][1]) > 0:
                info["earningsQuarterlyGrowth"] = (ni_q[-1][1] - ni_q[-5][1]) / abs(ni_q[-5][1])
            elif len(ni_q) >= 2 and abs(ni_q[-2][1]) > 0:
                info["earningsQuarterlyGrowth"] = (ni_q[-1][1] - ni_q[-2][1]) / abs(ni_q[-2][1])

            if len(rev_q) >= 5 and abs(rev_q[-5][1]) > 0:
                info["revenueGrowth"] = (rev_q[-1][1] - rev_q[-5][1]) / abs(rev_q[-5][1])
            elif len(rev_q) >= 2 and abs(rev_q[-2][1]) > 0:
                info["revenueGrowth"] = (rev_q[-1][1] - rev_q[-2][1]) / abs(rev_q[-2][1])

            if info.get("trailingPE") and info.get("earningsQuarterlyGrowth") is not None:
                eg = info["earningsQuarterlyGrowth"]
                capped_growth = max(-0.35, min(0.60, eg))
                if (1.0 + capped_growth) > 0.4:
                    info["forwardPE"] = info["trailingPE"] / (1.0 + capped_growth)
                if eg > 0.04:
                    info["pegRatio"] = info["trailingPE"] / (min(eg, 0.85) * 100.0)

            latest_quarter_str = (rev_q[-1][0] if rev_q else (ni_q[-1][0] if ni_q else None))
            if latest_quarter_str:
                try:
                    q_end = datetime.strptime(latest_quarter_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    now_dt = datetime.now(timezone.utc)
                    est_release = q_end + timedelta(days=38)
                    while est_release.date() < now_dt.date():
                        q_end = q_end + timedelta(days=91)
                        est_release = q_end + timedelta(days=38)
                    info["earningsTimestamp"] = est_release.timestamp()
                except ValueError:
                    pass

            if info:
                save_cached_fundamentals(symbol, info)
    except Exception as exc:
        logger.debug("Fundamentals fetch error for %s: %s", symbol, exc)

    return info


def _market_session_status(market: MarketCode) -> Tuple[bool, str, str]:
    cfg = MARKETS[market]
    tz = ZoneInfo(cfg.timezone)
    now_local = datetime.now(tz)
    local_time_str = now_local.strftime("%H:%M %Z")
    session_str = f"{cfg.open_hour:02d}:{cfg.open_minute:02d}–{cfg.close_hour:02d}:{cfg.close_minute:02d}"
    if now_local.weekday() >= 5:
        return False, local_time_str, session_str
    mins = now_local.hour * 60 + now_local.minute
    open_mins = cfg.open_hour * 60 + cfg.open_minute
    close_mins = cfg.close_hour * 60 + cfg.close_minute
    return open_mins <= mins <= close_mins, local_time_str, session_str


def _session_elapsed_ratio(market: MarketCode, last_bar_date: pd.Timestamp) -> float:
    cfg = MARKETS[market]
    tz = ZoneInfo(cfg.timezone)
    now_local = datetime.now(tz)
    if now_local.weekday() >= 5:
        return 1.0
    if last_bar_date.date() != now_local.date():
        return 1.0
    mins = now_local.hour * 60 + now_local.minute
    open_mins = cfg.open_hour * 60 + cfg.open_minute
    close_mins = cfg.close_hour * 60 + cfg.close_minute
    if open_mins <= mins < close_mins:
        total = max(close_mins - open_mins, 60)
        return max(0.2, min(1.0, (mins - open_mins) / total))
    return 1.0


class MarketScannerService:
    """Orchestrates 11,001-stock public directory, live multi-market scanning, Sector Flows, and on-demand full-sector scanning."""

    def __init__(self) -> None:
        self._last_refreshed: Optional[str] = None
        self._benchmark_cache: Dict[str, Dict[str, Any]] = {}
        self._df_cache: Dict[str, pd.DataFrame] = {}
        self._refresh_lock = asyncio.Lock()
        self._directory: List[Dict[str, Any]] = []
        self._directory_by_symbol: Dict[str, Dict[str, Any]] = {}
        self._directory_sector_counts: Dict[Tuple[MarketCode, str], int] = {}
        self._sector_id_lookup: Dict[str, Tuple[MarketCode, str]] = {}
        self._load_directory_into_memory()

    def _load_directory_into_memory(self) -> None:
        items = load_bundled_directory()
        if not items:
            # Fallback to curated seeds if bundled file absent
            items = [
                {
                    "symbol": s.symbol,
                    "market": s.market,
                    "name": s.name,
                    "exchange": s.exchange or MARKETS[s.market].exchange,
                    "sector": s.sector,
                    "sub_sector": s.sector,
                    "default_cap_tier": s.default_cap_tier,
                    "index_group": "Curated",
                    "priority": 0,
                }
                for s in DEFAULT_UNIVERSE
            ]
        self._directory = items
        self._directory_by_symbol = {x["symbol"]: x for x in items}
        counts: Dict[Tuple[MarketCode, str], int] = {}
        id_map: Dict[str, Tuple[MarketCode, str]] = {}
        for x in items:
            key = (x["market"], x["sector"])
            counts[key] = counts.get(key, 0) + 1
            id_map[make_sector_id(x["market"], x["sector"])] = key
        self._directory_sector_counts = counts
        self._sector_id_lookup = id_map

    def _get_broker_links(self, symbol: str, market: MarketCode):
        cfg = get_broker_config()
        if market == "IN":
            return ZerodhaKiteConnector(cfg).build_links(symbol, market)
        return MoomooConnector(cfg).build_links(symbol, market)

    def _get_scan_universe(self, market_filter: Optional[MarketCode] = None) -> List[Dict[str, Any]]:
        """Default live scan covers all curated leaders + top stocks from EVERY official sector + custom tickers."""
        selected = select_default_scan_universe(self._directory, per_sector_limit=5)
        seen = set()
        items: List[Dict[str, Any]] = []
        for s in selected:
            if market_filter and s["market"] != market_filter:
                continue
            seen.add(s["symbol"])
            items.append({**s, "is_custom": False})
        for c in list_custom_tickers():
            if market_filter and c["market"] != market_filter:
                continue
            if c["symbol"] in seen:
                continue
            seen.add(c["symbol"])
            dir_match = self._directory_by_symbol.get(c["symbol"], {})
            items.append(
                {
                    "symbol": c["symbol"],
                    "market": c["market"],
                    "name": c["name"],
                    "sector": dir_match.get("sector") or c["sector"],
                    "default_cap_tier": dir_match.get("default_cap_tier") or "MID",
                    "exchange": dir_match.get("exchange") or MARKETS[c["market"]].exchange,
                    "is_custom": True,
                }
            )
        return items

    async def _fetch_benchmarks(self, client: httpx.AsyncClient) -> Dict[str, Dict[str, Any]]:
        targets: List[Tuple[str, str]] = [
            ("US", MARKETS["US"].benchmark_symbol),
            ("NASDAQ", NASDAQ_BENCHMARK_SYMBOL),
            ("JP", MARKETS["JP"].benchmark_symbol),
            ("IN", MARKETS["IN"].benchmark_symbol),
        ]

        async def _one(key: str, bm_sym: str):
            res = await _fetch_chart(client, bm_sym)
            if not res:
                return key, {"price": None, "change_1d": None, "ret_1m": 0.0, "ret_3m": 0.0}
            df, _meta = res
            last = float(df["Close"].iloc[-1])
            prev = float(df["Close"].iloc[-2]) if len(df) >= 2 else last
            chg = ((last - prev) / prev * 100.0) if prev > 0 else 0.0
            r1m, r3m = compute_period_returns(df)
            return key, {
                "price": round(last, 2),
                "change_1d": round(chg, 2),
                "ret_1m": r1m,
                "ret_3m": r3m,
            }

        results = await asyncio.gather(*[_one(k, s) for k, s in targets])
        for key, data in results:
            self._benchmark_cache[key] = data
        return self._benchmark_cache

    async def _scan_entries(
        self,
        entries: List[Dict[str, Any]],
        force_fundamentals: bool = False,
    ) -> List[StockAnalysis]:
        """Fetch OHLCV + fundamentals for a list of stock entries, score them, and persist to SQLite."""
        watchlist_map = get_watchlist_map()
        sem = asyncio.Semaphore(14)

        async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
            if not self._benchmark_cache:
                await self._fetch_benchmarks(client)
            benchmarks = self._benchmark_cache

            async def _process_one(entry: Dict[str, Any]):
                async with sem:
                    sym = entry["symbol"]
                    chart_res = await _fetch_chart(client, sym)
                    if not chart_res:
                        return None
                    df, meta = chart_res
                    last_price = float(df["Close"].iloc[-1])
                    info = await _fetch_fundamentals_info(
                        client, sym, last_price, force_refresh=force_fundamentals
                    )
                    return entry, df, meta, info

            raw_results = await asyncio.gather(*[_process_one(u) for u in entries])

        staged: List[Dict[str, Any]] = []
        for item in raw_results:
            if not item:
                continue
            entry, df, meta, info = item
            sym = entry["symbol"]
            mkt: MarketCode = entry["market"]
            self._df_cache[sym] = df
            try:
                tech, candles, chg_1d, chg_5d = compute_technicals_and_candles(
                    df, _session_elapsed_ratio(mkt, df.index[-1])
                )
            except Exception as exc:
                logger.debug("Analytics skipped for %s: %s", sym, exc)
                continue

            price = round(float(df["Close"].iloc[-1]), 2)
            fund = build_fundamentals(mkt, info)
            detected_tier = classify_market_cap(mkt, fund.market_cap)
            cap_tier = detected_tier or entry.get("default_cap_tier") or "MID"

            exch = entry.get("exchange") or MARKETS[mkt].exchange
            if mkt == "US" and exch == MARKETS["US"].exchange:
                meta_ex = str(meta.get("exchangeName") or "").upper()
                if "NAS" in meta_ex or "NMS" in meta_ex or "NGM" in meta_ex:
                    exch = "NASDAQ"
                elif "NYQ" in meta_ex or "NYSE" in meta_ex:
                    exch = "NYSE"

            use_nasdaq_bm = mkt == "US" and exch == "NASDAQ" and "NASDAQ" in benchmarks
            bm_key = "NASDAQ" if use_nasdaq_bm else mkt
            bm = benchmarks.get(bm_key, {"ret_1m": 0.0, "ret_3m": 0.0})

            ret_1m, ret_3m = compute_period_returns(df)
            alpha_1m = round(ret_1m - bm["ret_1m"], 2)
            alpha_3m = round(ret_3m - bm["ret_3m"], 2)
            rs_raw = 0.6 * alpha_1m + 0.4 * alpha_3m

            staged.append(
                {
                    "entry": entry,
                    "exchange": exch,
                    "use_nasdaq_bm": use_nasdaq_bm,
                    "price": price,
                    "chg_1d": chg_1d,
                    "chg_5d": chg_5d,
                    "tech": tech,
                    "candles": candles,
                    "fund": fund,
                    "cap_tier": cap_tier,
                    "ret_1m": ret_1m,
                    "ret_3m": ret_3m,
                    "bm_ret_1m": bm["ret_1m"],
                    "bm_ret_3m": bm["ret_3m"],
                    "alpha_1m": alpha_1m,
                    "alpha_3m": alpha_3m,
                    "rs_raw": rs_raw,
                    "display_name": entry.get("name") or meta.get("shortName") or meta.get("longName") or sym,
                }
            )

        by_market: Dict[MarketCode, List[Dict[str, Any]]] = {"US": [], "JP": [], "IN": []}
        for row in staged:
            by_market[row["entry"]["market"]].append(row)

        now_iso = datetime.now(timezone.utc).isoformat()
        final_analyses: List[StockAnalysis] = []

        for mkt, group in by_market.items():
            if not group:
                continue
            rs_values = [g["rs_raw"] for g in group]
            cfg = MARKETS[mkt]
            for g in group:
                if len(rs_values) > 1:
                    rank = sum(1 for v in rs_values if v <= g["rs_raw"])
                    rs_rating = int(np.clip(round((rank / len(rs_values)) * 98), 1, 99))
                else:
                    rs_rating = int(np.clip(round(50 + g["rs_raw"] * 2.2), 1, 99))

                bm_sym = NASDAQ_BENCHMARK_SYMBOL if g["use_nasdaq_bm"] else cfg.benchmark_symbol
                bm_name = NASDAQ_BENCHMARK_NAME if g["use_nasdaq_bm"] else cfg.benchmark_name

                rs_metrics = RelativeStrengthMetrics(
                    benchmark_symbol=bm_sym,
                    benchmark_name=bm_name,
                    stock_return_1m=g["ret_1m"],
                    stock_return_3m=g["ret_3m"],
                    benchmark_return_1m=g["bm_ret_1m"],
                    benchmark_return_3m=g["bm_ret_3m"],
                    alpha_1m=g["alpha_1m"],
                    alpha_3m=g["alpha_3m"],
                    rs_rating=rs_rating,
                )

                stage, stage_label = classify_stage(g["price"], g["tech"])
                trade_plan = build_trade_plan(mkt, g["price"], g["tech"], stage)
                score = score_stock(g["price"], g["tech"], g["fund"], rs_metrics, stage)
                if g["cap_tier"] == "SMALL" and "Small Cap — higher volatility" not in score.warnings:
                    score.warnings.append("Small Cap — higher volatility")
                sym = g["entry"]["symbol"]

                analysis = StockAnalysis(
                    symbol=sym,
                    name=g["display_name"],
                    market=mkt,
                    exchange=g["exchange"],
                    currency=cfg.currency,
                    currency_symbol=cfg.currency_symbol,
                    sector=g["entry"]["sector"],
                    cap_tier=g["cap_tier"],
                    price=g["price"],
                    change_1d_pct=g["chg_1d"],
                    change_5d_pct=g["chg_5d"],
                    stage=stage,
                    stage_label=stage_label,
                    technicals=g["tech"],
                    fundamentals=g["fund"],
                    relative_strength=rs_metrics,
                    trade_plan=trade_plan,
                    score=score,
                    broker=self._get_broker_links(sym, mkt),
                    in_watchlist=sym in watchlist_map,
                    is_custom=bool(g["entry"].get("is_custom", False)),
                    updated_at=now_iso,
                )
                final_analyses.append(analysis)
                save_scan_entry(
                    sym,
                    mkt,
                    analysis.model_dump(),
                    [c.model_dump() for c in g["candles"]],
                )

        self._last_refreshed = now_iso
        return final_analyses

    def _rebuild_sector_snapshot(self) -> Optional[SectorsResponse]:
        all_cached = self.get_cached_screener().stocks
        rollups, sectors = compute_sector_overviews(
            all_cached,
            self._df_cache,
            directory_counts=self._directory_sector_counts,
        )
        if not sectors:
            return None
        resp = SectorsResponse(
            markets=rollups,
            sectors=sectors,
            last_refreshed=self._last_refreshed or datetime.now(timezone.utc).isoformat(),
        )
        save_sector_snapshot(resp.model_dump())
        return resp

    async def refresh_universe(
        self,
        market_filter: Optional[MarketCode] = None,
        force_fundamentals: bool = False,
    ) -> ScreenerResponse:
        async with self._refresh_lock:
            async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
                await self._fetch_benchmarks(client)
            entries = self._get_scan_universe(market_filter)
            await self._scan_entries(entries, force_fundamentals=force_fundamentals)
            self._rebuild_sector_snapshot()
            return self.get_cached_screener()

    async def scan_sector_batch(
        self,
        sector_id: str,
        batch_size: int = 25,
    ) -> SectorBatchScanResponse:
        """Scan the next `batch_size` unscanned public-domain stocks in a clicked sector and refresh its flow chart."""
        target = self._sector_id_lookup.get(sector_id)
        if not target:
            raise TickerNotFoundError(f"Unknown sector_id '{sector_id}'.")
        mkt, sector_name = target

        already_scanned = {s.symbol for s in self.get_cached_screener().stocks}
        sector_all = [
            x for x in self._directory if x["market"] == mkt and x["sector"] == sector_name
        ]
        unscanned = [x for x in sector_all if x["symbol"] not in already_scanned]
        batch = unscanned[: max(1, min(batch_size, 60))]

        newly_scanned = 0
        if batch:
            async with self._refresh_lock:
                if not self._benchmark_cache:
                    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
                        await self._fetch_benchmarks(client)
                results = await self._scan_entries(batch, force_fundamentals=False)
                newly_scanned = len(results)
                self._rebuild_sector_snapshot()

        sec_resp = await self.get_sectors(market=mkt)
        updated_sector = next((s for s in sec_resp.sectors if s.sector_id == sector_id), None)
        return SectorBatchScanResponse(
            sector_id=sector_id,
            newly_scanned=newly_scanned,
            total_scanned_in_sector=updated_sector.stock_count if updated_sector else 0,
            total_directory_in_sector=len(sector_all),
            sector=updated_sector,
        )

    async def sync_public_directories(self) -> DirectoryStatsResponse:
        """Re-fetch official public-domain directories from JPX, S&P 500, NASDAQ Trader, and NSE India."""
        await fetch_public_directories()
        self._load_directory_into_memory()
        return self.get_directory_stats()

    def get_directory_stats(self) -> DirectoryStatsResponse:
        by_mkt = dict(Counter(x["market"] for x in self._directory))
        scanned_cnt = len(load_all_scan_entries())
        return DirectoryStatsResponse(
            total=len(self._directory),
            by_market=by_mkt,
            scanned_count=scanned_cnt,
            sources=[
                "JPX Official TSE Directory (Prime/Standard/Growth)",
                "US S&P 500 + NASDAQ Trader (NASDAQ & NYSE)",
                "NSE India Nifty 500 + Full Mainboard Directory",
            ],
        )

    def search_directory(
        self,
        q: str = "",
        market: Optional[str] = None,
        sector_id: Optional[str] = None,
        cap_tier: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> DirectorySearchResponse:
        """Instant search across all 11,001 public-domain stocks merged with live scanned scores."""
        scanned_map = {s.symbol: s for s in self.get_cached_screener().stocks}
        target_sec = self._sector_id_lookup.get(sector_id) if sector_id else None
        needle = q.strip().lower()

        matched: List[DirectoryStockItem] = []
        for x in self._directory:
            if target_sec:
                if x["market"] != target_sec[0] or x["sector"] != target_sec[1]:
                    continue
            elif market and market != "ALL":
                if market == "NASDAQ":
                    if x["market"] != "US" or x["exchange"] != "NASDAQ":
                        continue
                elif x["market"] != market:
                    continue

            live = scanned_map.get(x["symbol"])
            effective_cap = live.cap_tier if live else x["default_cap_tier"]
            if cap_tier and cap_tier not in ("ALL", "LARGE_MID"):
                if effective_cap != cap_tier:
                    continue
            elif cap_tier == "LARGE_MID" and effective_cap == "SMALL":
                continue

            if needle:
                hay = f"{x['symbol']} {x['name']} {x['sector']} {x.get('sub_sector', '')}".lower()
                if needle not in hay:
                    continue

            matched.append(
                DirectoryStockItem(
                    symbol=x["symbol"],
                    name=live.name if live else x["name"],
                    market=x["market"],
                    exchange=live.exchange if live else x["exchange"],
                    sector=live.sector if live else x["sector"],
                    sub_sector=x.get("sub_sector", ""),
                    default_cap_tier=x["default_cap_tier"],
                    index_group=x.get("index_group", ""),
                    is_scanned=live is not None,
                    price=live.price if live else None,
                    change_1d_pct=live.change_1d_pct if live else None,
                    stage_label=live.stage_label if live else None,
                    score=live.score.total if live else None,
                    cap_tier=effective_cap,
                )
            )

        # Sort: exact symbol match first (if searching), then live scanned by score desc, then priority
        def _sort_key(item: DirectoryStockItem):
            exact = 0 if (needle and item.symbol.lower().startswith(needle)) else 1
            scanned_rank = 0 if item.is_scanned else 1
            score_rank = -(item.score or 0)
            prio = self._directory_by_symbol.get(item.symbol, {}).get("priority", 5)
            return (exact, scanned_rank, score_rank, prio, item.symbol)

        matched.sort(key=_sort_key)
        page = matched[offset : offset + limit]
        return DirectorySearchResponse(
            total_matching=len(matched),
            total_directory=len(self._directory),
            items=page,
        )

    async def add_and_validate_custom_ticker(
        self,
        raw_symbol: str,
        market_hint: Optional[MarketCode] = None,
        allow_small_cap: bool = True,
    ) -> StockDetailResponse:
        """Fetch any ticker (from public directory or custom), classify its cap tier, and store it."""
        sym, mkt = normalize_symbol(raw_symbol, market_hint)
        cfg = MARKETS[mkt]
        dir_match = self._directory_by_symbol.get(sym, {})

        async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
            if mkt not in self._benchmark_cache:
                await self._fetch_benchmarks(client)
            chart_res = await _fetch_chart(client, sym)
            if not chart_res:
                raise TickerNotFoundError(
                    f"Could not find market data for '{sym}' on {cfg.exchange}. Check symbol format (e.g., NVDA, 7203.T, RELIANCE.NS)."
                )
            df, meta = chart_res
            self._df_cache[sym] = df
            price = round(float(df["Close"].iloc[-1]), 2)
            info = await _fetch_fundamentals_info(client, sym, price, force_refresh=True)

        fund = build_fundamentals(mkt, info)
        cap_tier = classify_market_cap(mkt, fund.market_cap) or dir_match.get("default_cap_tier") or "SMALL"
        if cap_tier == "SMALL" and not allow_small_cap:
            raise SmallCapExcludedError(
                f"{sym} ({fund.market_cap_formatted}) is a Small Cap ({cfg.small_cap_label}). "
                f"Turn on 'Small Caps: ON' in the cap selector to add Small Cap stocks."
            )

        name = dir_match.get("name") or meta.get("shortName") or meta.get("longName") or sym
        sector = dir_match.get("sector") or "Custom Watch"
        add_custom_ticker(sym, mkt, name, sector)

        exch = dir_match.get("exchange") or cfg.exchange
        if mkt == "US" and exch == cfg.exchange:
            meta_ex = str(meta.get("exchangeName") or "").upper()
            if "NAS" in meta_ex or "NMS" in meta_ex or "NGM" in meta_ex:
                exch = "NASDAQ"
            elif "NYQ" in meta_ex or "NYSE" in meta_ex:
                exch = "NYSE"

        use_nasdaq = mkt == "US" and exch == "NASDAQ" and "NASDAQ" in self._benchmark_cache
        tech, candles, chg_1d, chg_5d = compute_technicals_and_candles(
            df, _session_elapsed_ratio(mkt, df.index[-1])
        )
        ret_1m, ret_3m = compute_period_returns(df)
        bm = self._benchmark_cache.get("NASDAQ" if use_nasdaq else mkt, {"ret_1m": 0.0, "ret_3m": 0.0})
        alpha_1m = round(ret_1m - bm["ret_1m"], 2)
        alpha_3m = round(ret_3m - bm["ret_3m"], 2)
        rs_raw = 0.6 * alpha_1m + 0.4 * alpha_3m
        rs_rating = int(np.clip(round(50 + rs_raw * 2.2), 1, 99))

        rs_metrics = RelativeStrengthMetrics(
            benchmark_symbol=NASDAQ_BENCHMARK_SYMBOL if use_nasdaq else cfg.benchmark_symbol,
            benchmark_name=NASDAQ_BENCHMARK_NAME if use_nasdaq else cfg.benchmark_name,
            stock_return_1m=ret_1m,
            stock_return_3m=ret_3m,
            benchmark_return_1m=bm["ret_1m"],
            benchmark_return_3m=bm["ret_3m"],
            alpha_1m=alpha_1m,
            alpha_3m=alpha_3m,
            rs_rating=rs_rating,
        )
        stage, stage_label = classify_stage(price, tech)
        trade_plan = build_trade_plan(mkt, price, tech, stage)
        score = score_stock(price, tech, fund, rs_metrics, stage)
        if cap_tier == "SMALL":
            score.warnings.append("Small Cap — higher volatility")
        now_iso = datetime.now(timezone.utc).isoformat()
        watchlist_map = get_watchlist_map()

        analysis = StockAnalysis(
            symbol=sym,
            name=name,
            market=mkt,
            exchange=exch,
            currency=cfg.currency,
            currency_symbol=cfg.currency_symbol,
            sector=sector,
            cap_tier=cap_tier,
            price=price,
            change_1d_pct=chg_1d,
            change_5d_pct=chg_5d,
            stage=stage,
            stage_label=stage_label,
            technicals=tech,
            fundamentals=fund,
            relative_strength=rs_metrics,
            trade_plan=trade_plan,
            score=score,
            broker=self._get_broker_links(sym, mkt),
            in_watchlist=sym in watchlist_map,
            is_custom=True,
            updated_at=now_iso,
        )
        save_scan_entry(sym, mkt, analysis.model_dump(), [c.model_dump() for c in candles])
        self._rebuild_sector_snapshot()

        wl_entry = watchlist_map.get(sym, {})
        return StockDetailResponse(
            **analysis.model_dump(),
            candles=candles,
            notes=wl_entry.get("notes", ""),
            alert_price=wl_entry.get("alert_price"),
        )

    def get_cached_screener(self) -> ScreenerResponse:
        watchlist_map = get_watchlist_map()
        raw_entries = load_all_scan_entries()
        stocks: List[StockAnalysis] = []
        for entry in raw_entries:
            entry["in_watchlist"] = entry["symbol"] in watchlist_map
            stocks.append(StockAnalysis(**entry))

        stocks.sort(key=lambda s: (s.score.total, s.technicals.rvol), reverse=True)

        benchmarks: List[MarketBenchmarkStatus] = []
        for m_code in ("JP", "US", "IN"):
            cfg = MARKETS[m_code]
            bm = self._benchmark_cache.get(m_code, {})
            is_open, local_time, session_hours = _market_session_status(m_code)
            m_stocks = [s for s in stocks if s.market == m_code]
            m_small = [s for s in m_stocks if s.cap_tier == "SMALL"]
            m_breakouts = [
                s for s in m_stocks if s.stage in ("BREAKOUT_CONFIRMED", "SQUEEZE_COIL", "PRE_BREAKOUT")
            ]
            benchmarks.append(
                MarketBenchmarkStatus(
                    benchmark_id=m_code,
                    market=m_code,
                    filter_exchange=None,
                    name=cfg.name,
                    exchange=cfg.exchange,
                    broker_name=cfg.broker_name,
                    benchmark_symbol=cfg.benchmark_symbol,
                    benchmark_name=cfg.benchmark_name,
                    benchmark_price=bm.get("price"),
                    benchmark_change_1d_pct=bm.get("change_1d"),
                    is_open=is_open,
                    local_time=local_time,
                    session_hours=session_hours,
                    large_cap_label=cfg.large_cap_label,
                    mid_cap_label=cfg.mid_cap_label,
                    small_cap_label=cfg.small_cap_label,
                    small_cap_rule=cfg.small_cap_rule,
                    lot_size=cfg.lot_size,
                    stock_count=len(m_stocks),
                    small_cap_count=len(m_small),
                    breakout_count=len(m_breakouts),
                )
            )
            if m_code == "US":
                nq_bm = self._benchmark_cache.get("NASDAQ", {})
                nq_stocks = [s for s in m_stocks if s.exchange == "NASDAQ"]
                nq_small = [s for s in nq_stocks if s.cap_tier == "SMALL"]
                nq_breakouts = [
                    s for s in nq_stocks if s.stage in ("BREAKOUT_CONFIRMED", "SQUEEZE_COIL", "PRE_BREAKOUT")
                ]
                benchmarks.append(
                    MarketBenchmarkStatus(
                        benchmark_id="NASDAQ",
                        market="US",
                        filter_exchange="NASDAQ",
                        name="US · NASDAQ",
                        exchange="NASDAQ",
                        broker_name=cfg.broker_name,
                        benchmark_symbol=NASDAQ_BENCHMARK_SYMBOL,
                        benchmark_name=NASDAQ_BENCHMARK_NAME,
                        benchmark_price=nq_bm.get("price"),
                        benchmark_change_1d_pct=nq_bm.get("change_1d"),
                        is_open=is_open,
                        local_time=local_time,
                        session_hours=session_hours,
                        large_cap_label=cfg.large_cap_label,
                        mid_cap_label=cfg.mid_cap_label,
                        small_cap_label=cfg.small_cap_label,
                        small_cap_rule=cfg.small_cap_rule,
                        lot_size=cfg.lot_size,
                        stock_count=len(nq_stocks),
                        small_cap_count=len(nq_small),
                        breakout_count=len(nq_breakouts),
                    )
                )

        last_ref = self._last_refreshed or (stocks[0].updated_at if stocks else None)
        return ScreenerResponse(
            stocks=stocks,
            benchmarks=benchmarks,
            last_refreshed=last_ref,
            data_source="Yahoo Finance + Official Exchange Directories (JPX, NASDAQ Trader, S&P 500, NSE)",
            excluded_small_caps=[],
        )

    async def get_sectors(self, market: Optional[MarketCode] = None) -> SectorsResponse:
        cached = load_sector_snapshot()
        if not cached:
            await self.refresh_universe()
            cached = load_sector_snapshot()
        if not cached:
            return SectorsResponse(markets=[], sectors=[], last_refreshed=self._last_refreshed)
        resp = SectorsResponse(**cached)
        if market:
            resp = SectorsResponse(
                markets=[m for m in resp.markets if m.market == market],
                sectors=[s for s in resp.sectors if s.market == market],
                last_refreshed=resp.last_refreshed,
            )
        return resp


scanner_service = MarketScannerService()
