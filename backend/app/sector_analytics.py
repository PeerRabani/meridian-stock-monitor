"""Daily historical sector investment inflow/outflow, Chaikin Money Flow, chart pattern detection, and quant commentary."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from .config import MARKETS, MarketCode
from .models import (
    FlowRegime,
    MarketFlowRollup,
    SectorConstituentSummary,
    SectorFlowDay,
    SectorOverviewItem,
    SectorSummaryCommentary,
    StockAnalysis,
)


def format_flow_currency(market: MarketCode, value: float, signed: bool = True) -> str:
    """Format daily investment inflow/outflow in local institutional units ($B/$M, ¥B, ₹Cr)."""
    sign = ""
    if signed:
        if value > 0:
            sign = "+"
        elif value < 0:
            sign = "-"
    abs_val = abs(value)

    if market == "US":
        if abs_val >= 1e9:
            return f"{sign}${abs_val / 1e9:.2f}B"
        if abs_val >= 1e6:
            return f"{sign}${abs_val / 1e6:.0f}M"
        return f"{sign}${abs_val:,.0f}"

    if market == "JP":
        if abs_val >= 1e12:
            return f"{sign}¥{abs_val / 1e12:.2f}T"
        if abs_val >= 1e9:
            return f"{sign}¥{abs_val / 1e9:.1f}B"
        return f"{sign}¥{abs_val / 1e6:.0f}M"

    # India: Crores (1 Cr = 1e7 INR)
    crores = abs_val / 1e7
    if crores >= 1000:
        return f"{sign}₹{crores:,.0f} Cr"
    if crores >= 10:
        return f"{sign}₹{crores:.0f} Cr"
    return f"{sign}₹{crores:.1f} Cr"


def _compute_stock_daily_money_flow(df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily buying inflow, selling outflow, net money flow, turnover, and 1D return."""
    data = df.dropna(subset=["High", "Low", "Close"]).copy()
    high = data["High"].astype(float)
    low = data["Low"].astype(float)
    close = data["Close"].astype(float)
    vol = data["Volume"].fillna(0.0).astype(float)

    hl_range = (high - low).replace(0, np.nan)
    # Close Location Value (Money Flow Multiplier) in [-1, +1]
    mfm = (((close - low) - (high - close)) / hl_range).fillna(0.0).clip(-1.0, 1.0)
    typical = (high + low + close) / 3.0
    turnover = (typical * vol).fillna(0.0)

    inflow = turnover * (1.0 + mfm) * 0.5
    outflow = turnover * (1.0 - mfm) * 0.5
    net_flow = inflow - outflow
    ret_1d = close.pct_change().fillna(0.0) * 100.0

    out = pd.DataFrame(
        {
            "inflow": inflow,
            "outflow": outflow,
            "net_flow": net_flow,
            "turnover": turnover,
            "ret_1d": ret_1d,
        },
        index=data.index,
    )
    return out.tail(65)


def _classify_flow_regime(cmf_20: float, net_5d: float, turnover_5d: float) -> Tuple[FlowRegime, str]:
    ratio_5d = net_5d / max(turnover_5d, 1.0)
    if cmf_20 >= 0.12 or (cmf_20 >= 0.06 and ratio_5d >= 0.15):
        return "STRONG_INFLOW", "Strong Accumulation"
    if cmf_20 >= 0.035 or ratio_5d >= 0.08:
        return "ACCUMULATION", "Inflow Building"
    if cmf_20 <= -0.12 or (cmf_20 <= -0.06 and ratio_5d <= -0.15):
        return "HEAVY_OUTFLOW", "Heavy Outflow"
    if cmf_20 <= -0.035 or ratio_5d <= -0.08:
        return "DISTRIBUTION", "Distribution"
    return "ROTATION", "Balanced Rotation"


def _detect_flow_pattern_and_summary(
    market: MarketCode,
    sector: str,
    history: List[SectorFlowDay],
    cmf_20: float,
    inflow_streak: int,
    ret_5d: float,
    ret_20d: float,
    breadth_pct: float,
    breakout_count: int,
    net_5d: float,
    net_20d: float,
    constituents: List[SectorConstituentSummary],
) -> SectorSummaryCommentary:
    """Analyze cumulative money flow curve pattern and generate institutional short-term commentary."""
    cum_vals = [h.cumulative_flow for h in history]
    recent_20 = cum_vals[-20:] if len(cum_vals) >= 20 else cum_vals
    last_cum = cum_vals[-1] if cum_vals else 0.0
    max_20 = max(recent_20) if recent_20 else 0.0
    min_20 = min(recent_20) if recent_20 else 0.0
    cum_10_ago = cum_vals[-11] if len(cum_vals) >= 11 else cum_vals[0]

    net_5d_fmt = format_flow_currency(market, net_5d)
    net_20d_fmt = format_flow_currency(market, net_20d)
    today_fmt = format_flow_currency(market, history[-1].net_flow) if history else "0"
    leaders = [c.symbol for c in constituents[:3]]
    leader_str = ", ".join(leaders) if leaders else "sector leaders"

    # Chart Pattern Recognition on Cumulative Investment Flow
    if last_cum >= max_20 * 0.995 and net_5d > 0 and cmf_20 > 0.04:
        pattern = "Cumulative Flow Breakout"
        headline = f"{sector} is breaking out on institutional net inflows ({net_5d_fmt} over 5D)."
    elif last_cum > cum_10_ago and ret_5d <= 0.5 and cmf_20 >= 0.02:
        pattern = "Stealth Accumulation Divergence"
        headline = f"Positive money-flow divergence in {sector}: inflows rising while price consolidates."
    elif net_5d > 0 and net_20d > 0 and breadth_pct >= 55:
        pattern = "Sustained Accumulation Trend"
        headline = f"Steady institutional sponsorship across {sector} with {breadth_pct:.0f}% EMA20 breadth."
    elif ret_20d > 4.0 and net_5d < 0 and last_cum < max_20:
        pattern = "Distribution / Profit-Taking"
        headline = f"Short-term profit-taking emerging in {sector} ({net_5d_fmt} 5D outflow after rally)."
    elif last_cum <= min_20 * 1.005 and net_5d < 0:
        pattern = "Capital Outflow Breakdown"
        headline = f"Persistent net outflows pressing {sector} ({net_20d_fmt} over 20D)."
    else:
        pattern = "Sideways Capital Rotation"
        headline = f"Mixed two-way rotation in {sector} ({net_5d_fmt} 5D net flow)."

    # Narrative sentence
    if inflow_streak >= 2:
        streak_txt = f"{inflow_streak} consecutive net-inflow sessions"
    elif inflow_streak <= -2:
        streak_txt = f"{abs(inflow_streak)} consecutive net-outflow sessions"
    else:
        streak_txt = f"latest daily net flow of {today_fmt}"

    flow_narrative = (
        f"{sector} logged {streak_txt}, bringing 5-day net flow to {net_5d_fmt} and 20-day net flow to "
        f"{net_20d_fmt} (20D Chaikin Money Flow {cmf_20:+.2f}). Sector performance stands at "
        f"{ret_5d:+.1f}% (5D) and {ret_20d:+.1f}% (1M), with {breadth_pct:.0f}% of tracked stocks above EMA20."
    )

    # Actionable short-term swing takeaway
    if cmf_20 >= 0.05 and breadth_pct >= 50:
        trading_takeaway = (
            f"Favor long swing breakouts and EMA20 pullbacks in top-scoring leaders ({leader_str}); "
            f"{breakout_count} active breakout/pre-breakout setup(s) currently tracked."
        )
    elif pattern == "Stealth Accumulation Divergence":
        trading_takeaway = (
            f"Watch for a volume-confirmed pivot trigger in {leader_str} — stealth buying during tight consolidation "
            f"often precedes sharp 1–3 week upside expansion."
        )
    elif cmf_20 <= -0.05:
        trading_takeaway = (
            f"Avoid chasing breakouts in {sector} while institutional outflows persist; wait for CMF(20) to reclaim "
            f"positive territory and net inflows to stabilize before sizing up."
        )
    else:
        trading_takeaway = (
            f"Selective stock-picking environment. Focus strictly on relative-strength outperformers ({leader_str}) "
            f"with RVOL ≥ 1.5x rather than broad sector beta."
        )

    return SectorSummaryCommentary(
        headline=headline,
        pattern_name=pattern,
        flow_narrative=flow_narrative,
        trading_takeaway=trading_takeaway,
    )


def make_sector_id(market: MarketCode, sector_name: str) -> str:
    return (
        f"{market}_{sector_name.lower().replace(' ', '_').replace('&', 'and').replace(',', '').replace('.', '')}"
    )


def compute_sector_overviews(
    analyses: List[StockAnalysis],
    df_map: Dict[str, pd.DataFrame],
    directory_counts: Dict[Tuple[MarketCode, str], int] | None = None,
) -> Tuple[List[MarketFlowRollup], List[SectorOverviewItem]]:
    """Aggregate daily investment inflows/outflows across every market and sector."""
    now_iso = datetime.now(timezone.utc).isoformat()
    dir_counts = directory_counts or {}
    grouped: Dict[Tuple[MarketCode, str], List[StockAnalysis]] = {}
    for s in analyses:
        grouped.setdefault((s.market, s.sector), []).append(s)

    sector_items: List[SectorOverviewItem] = []

    for (mkt, sector_name), members in grouped.items():
        cfg = MARKETS[mkt]
        daily_frames = []
        for m in members:
            df = df_map.get(m.symbol)
            if df is not None and len(df) >= 15:
                daily_frames.append(_compute_stock_daily_money_flow(df))
        if not daily_frames:
            continue

        all_dates = sorted(set().union(*(f.index for f in daily_frames)))[-60:]
        inflow_s = pd.Series(0.0, index=all_dates)
        outflow_s = pd.Series(0.0, index=all_dates)
        net_s = pd.Series(0.0, index=all_dates)
        turn_s = pd.Series(0.0, index=all_dates)
        ret_sum = pd.Series(0.0, index=all_dates)
        ret_cnt = pd.Series(0.0, index=all_dates)

        for f in daily_frames:
            aligned = f.reindex(all_dates)
            inflow_s = inflow_s.add(aligned["inflow"].fillna(0.0), fill_value=0.0)
            outflow_s = outflow_s.add(aligned["outflow"].fillna(0.0), fill_value=0.0)
            net_s = net_s.add(aligned["net_flow"].fillna(0.0), fill_value=0.0)
            turn_s = turn_s.add(aligned["turnover"].fillna(0.0), fill_value=0.0)
            valid_ret = aligned["ret_1d"].notna()
            ret_sum = ret_sum.add(aligned["ret_1d"].fillna(0.0), fill_value=0.0)
            ret_cnt = ret_cnt.add(valid_ret.astype(float), fill_value=0.0)

        avg_ret_s = (ret_sum / ret_cnt.replace(0.0, 1.0)).fillna(0.0)
        cum_net_s = net_s.cumsum()

        history: List[SectorFlowDay] = []
        for dt in all_dates:
            ts = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10]
            history.append(
                SectorFlowDay(
                    time=ts,
                    inflow=round(float(inflow_s.loc[dt]), 2),
                    outflow=round(float(outflow_s.loc[dt]), 2),
                    net_flow=round(float(net_s.loc[dt]), 2),
                    cumulative_flow=round(float(cum_net_s.loc[dt]), 2),
                    turnover=round(float(turn_s.loc[dt]), 2),
                    return_1d_pct=round(float(avg_ret_s.loc[dt]), 2),
                )
            )

        if not history:
            continue

        today = history[-1]
        net_5d = sum(h.net_flow for h in history[-5:])
        turn_5d = sum(h.turnover for h in history[-5:])
        net_20d = sum(h.net_flow for h in history[-20:])
        turn_20d = sum(h.turnover for h in history[-20:])
        cmf_20 = round(net_20d / max(turn_20d, 1.0), 3)

        streak = 0
        if history[-1].net_flow > 0:
            for h in reversed(history):
                if h.net_flow > 0:
                    streak += 1
                else:
                    break
        elif history[-1].net_flow < 0:
            for h in reversed(history):
                if h.net_flow < 0:
                    streak -= 1
                else:
                    break

        ret_1d = round(float(avg_ret_s.iloc[-1]), 2)
        ret_5d = round(float(((1.0 + avg_ret_s.iloc[-5:] / 100.0).prod() - 1.0) * 100.0), 2)
        ret_20d = round(float(((1.0 + avg_ret_s.iloc[-20:] / 100.0).prod() - 1.0) * 100.0), 2)

        above_ema20 = sum(1 for m in members if m.price >= m.technicals.ema20)
        breadth_pct = round((above_ema20 / len(members)) * 100.0, 1)
        breakout_cnt = sum(
            1 for m in members if m.stage in ("BREAKOUT_CONFIRMED", "PRE_BREAKOUT", "SQUEEZE_COIL")
        )

        members_sorted = sorted(members, key=lambda x: x.score.total, reverse=True)
        constituents = [
            SectorConstituentSummary(
                symbol=m.symbol,
                name=m.name,
                cap_tier=m.cap_tier,
                price=m.price,
                change_1d_pct=m.change_1d_pct,
                stage_label=m.stage_label,
                score=m.score.total,
                rvol=m.technicals.rvol,
            )
            for m in members_sorted
        ]

        regime, regime_label = _classify_flow_regime(cmf_20, net_5d, turn_5d)
        summary = _detect_flow_pattern_and_summary(
            market=mkt,
            sector=sector_name,
            history=history,
            cmf_20=cmf_20,
            inflow_streak=streak,
            ret_5d=ret_5d,
            ret_20d=ret_20d,
            breadth_pct=breadth_pct,
            breakout_count=breakout_cnt,
            net_5d=net_5d,
            net_20d=net_20d,
            constituents=constituents,
        )

        sector_slug = make_sector_id(mkt, sector_name)
        total_dir = max(len(members), dir_counts.get((mkt, sector_name), len(members)))
        sector_items.append(
            SectorOverviewItem(
                sector_id=sector_slug,
                market=mkt,
                market_name=cfg.name,
                sector=sector_name,
                currency=cfg.currency,
                currency_symbol=cfg.currency_symbol,
                stock_count=len(members),
                total_directory_count=total_dir,
                large_count=sum(1 for m in members if m.cap_tier == "LARGE"),
                mid_count=sum(1 for m in members if m.cap_tier == "MID"),
                small_count=sum(1 for m in members if m.cap_tier == "SMALL"),
                breakout_count=breakout_cnt,
                breadth_above_ema20_pct=breadth_pct,
                return_1d_pct=ret_1d,
                return_5d_pct=ret_5d,
                return_20d_pct=ret_20d,
                today_inflow=today.inflow,
                today_outflow=today.outflow,
                today_net_flow=today.net_flow,
                today_inflow_fmt=format_flow_currency(mkt, today.inflow, signed=False),
                today_outflow_fmt=format_flow_currency(mkt, today.outflow, signed=False),
                today_net_flow_fmt=format_flow_currency(mkt, today.net_flow, signed=True),
                net_flow_5d=round(net_5d, 2),
                net_flow_5d_fmt=format_flow_currency(mkt, net_5d, signed=True),
                net_flow_20d=round(net_20d, 2),
                net_flow_20d_fmt=format_flow_currency(mkt, net_20d, signed=True),
                cmf_20=cmf_20,
                inflow_streak=streak,
                flow_regime=regime,
                flow_regime_label=regime_label,
                summary=summary,
                history=history,
                constituents=constituents,
                updated_at=now_iso,
            )
        )

    # Sort sectors by CMF(20) descending so strongest institutional inflows appear first
    sector_items.sort(key=lambda x: (x.cmf_20, x.net_flow_5d), reverse=True)

    # Build Market-Level Rollup Cards (JP, US, IN)
    rollups: List[MarketFlowRollup] = []
    for mkt in ("JP", "US", "IN"):
        cfg = MARKETS[mkt]
        m_secs = [s for s in sector_items if s.market == mkt]
        if not m_secs:
            continue
        t_net = sum(s.today_net_flow for s in m_secs)
        n5 = sum(s.net_flow_5d for s in m_secs)
        n20 = sum(s.net_flow_20d for s in m_secs)
        best = max(m_secs, key=lambda s: s.net_flow_5d)
        worst = min(m_secs, key=lambda s: s.net_flow_5d)
        tone = "net accumulation" if n5 > 0 else "selective distribution"
        worst_phrase = (
            f"while {worst.sector} ({worst.net_flow_5d_fmt}) sees the heaviest outflows."
            if worst.net_flow_5d < 0
            else f"while {worst.sector} ({worst.net_flow_5d_fmt}) lags with the lightest inflows."
        )
        m_summary = (
            f"{cfg.name} shows {tone} ({format_flow_currency(mkt, n5)} 5D net flow). "
            f"Capital is rotating into {best.sector} ({best.net_flow_5d_fmt}) "
            f"{worst_phrase}"
        )
        rollups.append(
            MarketFlowRollup(
                market=mkt,
                market_name=cfg.name,
                currency_symbol=cfg.currency_symbol,
                broker_name=cfg.broker_name,
                today_net_flow=round(t_net, 2),
                today_net_flow_fmt=format_flow_currency(mkt, t_net, signed=True),
                net_flow_5d=round(n5, 2),
                net_flow_5d_fmt=format_flow_currency(mkt, n5, signed=True),
                net_flow_20d=round(n20, 2),
                net_flow_20d_fmt=format_flow_currency(mkt, n20, signed=True),
                top_inflow_sector=best.sector,
                top_outflow_sector=worst.sector,
                market_summary=m_summary,
            )
        )

    return rollups, sector_items
