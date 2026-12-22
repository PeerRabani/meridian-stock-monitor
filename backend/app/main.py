"""FastAPI server for Meridian Tri-Market Stock Breakout Monitor (API + static React SPA)."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .brokers.moomoo import MoomooConnector
from .brokers.zerodha import ZerodhaKiteConnector
from .config import MarketCode
from .database import (
    get_broker_config,
    get_watchlist_map,
    init_db,
    load_scan_detail,
    remove_custom_ticker,
    save_broker_config,
    upsert_watchlist,
)
from .market_data import HEADERS, SmallCapExcludedError, TickerNotFoundError, scanner_service
from .models import (
    AddTickerRequest,
    BrokerConfigPayload,
    BrokerStatusItem,
    CandlePoint,
    DirectorySearchResponse,
    DirectoryStatsResponse,
    ScreenerResponse,
    SectorBatchScanResponse,
    SectorsResponse,
    StockDetailResponse,
    WatchlistUpdateRequest,
)

logger = logging.getLogger(__name__)

# Locate compiled frontend bundle (works both locally and inside Docker / Render)
_DEFAULT_STATIC = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
STATIC_DIR = Path(os.getenv("MERIDIAN_STATIC_DIR", str(_DEFAULT_STATIC)))


async def _background_warmup() -> None:
    """Warm cache after server binds port so Render health checks pass immediately."""
    try:
        cached = scanner_service.get_cached_screener()
        if not cached.stocks:
            await scanner_service.refresh_universe()
        else:
            import httpx

            async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
                await scanner_service._fetch_benchmarks(client)
    except Exception as exc:
        logger.warning("Background warmup warning: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    warmup_task = asyncio.create_task(_background_warmup())
    yield
    if not warmup_task.done():
        warmup_task.cancel()


from .user_routes import router as user_router

app = FastAPI(
    title="Meridian Tri-Market Breakout Monitor API",
    version="1.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "meridian-monitor"}


@app.get("/api/screener", response_model=ScreenerResponse)
async def get_screener(
    market: Optional[MarketCode] = Query(default=None),
    cap_tier: Optional[str] = Query(default=None, pattern="^(LARGE|MID|SMALL)$"),
    include_small_caps: bool = Query(default=True),
    watchlist_only: bool = Query(default=False),
):
    data = scanner_service.get_cached_screener()
    if not data.stocks:
        data = await scanner_service.refresh_universe()

    filtered = data.stocks
    if market:
        filtered = [s for s in filtered if s.market == market]
    if cap_tier:
        filtered = [s for s in filtered if s.cap_tier == cap_tier]
    elif not include_small_caps:
        filtered = [s for s in filtered if s.cap_tier != "SMALL"]
    if watchlist_only:
        filtered = [s for s in filtered if s.in_watchlist]

    return ScreenerResponse(
        stocks=filtered,
        benchmarks=data.benchmarks,
        last_refreshed=data.last_refreshed,
        data_source=data.data_source,
        excluded_small_caps=data.excluded_small_caps,
    )


@app.get("/api/directory/stats", response_model=DirectoryStatsResponse)
async def get_directory_stats():
    return scanner_service.get_directory_stats()


@app.get("/api/directory/search", response_model=DirectorySearchResponse)
async def search_directory(
    q: str = Query(default=""),
    market: Optional[str] = Query(default=None),
    sector_id: Optional[str] = Query(default=None),
    cap_tier: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    return scanner_service.search_directory(
        q=q,
        market=market,
        sector_id=sector_id,
        cap_tier=cap_tier,
        limit=limit,
        offset=offset,
    )


@app.post("/api/universe/sync", response_model=DirectoryStatsResponse)
async def sync_public_universe():
    return await scanner_service.sync_public_directories()


@app.get("/api/sectors", response_model=SectorsResponse)
async def get_sectors(market: Optional[MarketCode] = Query(default=None)):
    return await scanner_service.get_sectors(market=market)


@app.get("/api/sectors/{sector_id}/directory", response_model=DirectorySearchResponse)
async def get_sector_directory(
    sector_id: str,
    q: str = Query(default=""),
    cap_tier: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
):
    return scanner_service.search_directory(
        q=q,
        sector_id=sector_id,
        cap_tier=cap_tier,
        limit=limit,
        offset=offset,
    )


@app.post("/api/sectors/{sector_id}/scan", response_model=SectorBatchScanResponse)
async def scan_sector_stocks(
    sector_id: str,
    batch_size: int = Query(default=25, ge=1, le=60),
):
    try:
        return await scanner_service.scan_sector_batch(sector_id=sector_id, batch_size=batch_size)
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/scan/refresh", response_model=ScreenerResponse)
async def refresh_scan(
    market: Optional[MarketCode] = Query(default=None),
    force_fundamentals: bool = Query(default=False),
):
    return await scanner_service.refresh_universe(
        market_filter=market,
        force_fundamentals=force_fundamentals,
    )


@app.get("/api/stock/{symbol}", response_model=StockDetailResponse)
async def get_stock_detail(symbol: str):
    detail = load_scan_detail(symbol)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Stock '{symbol}' not found in scan cache.")
    analysis_dict, candles_raw = detail
    wl_map = get_watchlist_map()
    wl = wl_map.get(symbol, {})
    analysis_dict["in_watchlist"] = symbol in wl_map
    return StockDetailResponse(
        **analysis_dict,
        candles=[CandlePoint(**c) for c in candles_raw],
        notes=wl.get("notes", ""),
        alert_price=wl.get("alert_price"),
    )


@app.post("/api/tickers", response_model=StockDetailResponse)
async def add_ticker(req: AddTickerRequest):
    try:
        return await scanner_service.add_and_validate_custom_ticker(
            req.symbol, req.market, allow_small_cap=req.allow_small_cap
        )
    except SmallCapExcludedError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to analyze ticker: {exc}")


@app.delete("/api/tickers/{symbol}")
async def delete_custom_ticker(symbol: str):
    remove_custom_ticker(symbol)
    return {"removed": symbol}


@app.post("/api/watchlist")
async def update_watchlist(req: WatchlistUpdateRequest):
    upsert_watchlist(
        symbol=req.symbol,
        in_watchlist=req.in_watchlist,
        notes=req.notes,
        alert_price=req.alert_price,
    )
    return {"symbol": req.symbol, "in_watchlist": req.in_watchlist}


@app.get("/api/brokers/status", response_model=List[BrokerStatusItem])
async def get_brokers_status():
    cfg = get_broker_config()
    return [
        MoomooConnector(cfg).check_status(),
        ZerodhaKiteConnector(cfg).check_status(),
    ]


@app.get("/api/brokers/config", response_model=BrokerConfigPayload)
async def read_broker_config():
    return get_broker_config()


@app.put("/api/brokers/config", response_model=BrokerConfigPayload)
async def write_broker_config(payload: BrokerConfigPayload):
    save_broker_config(payload)
    return payload


@app.get("/api/brokers/{broker_id}/export.csv", response_class=PlainTextResponse)
async def export_broker_csv(
    broker_id: str,
    watchlist_only: bool = Query(default=False),
    min_score: int = Query(default=0, ge=0, le=100),
):
    cfg = get_broker_config()
    screener = scanner_service.get_cached_screener()
    stocks = screener.stocks
    if watchlist_only:
        stocks = [s for s in stocks if s.in_watchlist]
    if min_score > 0:
        stocks = [s for s in stocks if s.score.total >= min_score]

    if broker_id == "moomoo":
        csv_text = MoomooConnector(cfg).export_watchlist_csv(stocks)
        filename = "meridian_moomoo_us_jp_watchlist.csv"
    elif broker_id == "zerodha":
        csv_text = ZerodhaKiteConnector(cfg).export_watchlist_csv(stocks)
        filename = "meridian_zerodha_nse_watchlist.csv"
    else:
        raise HTTPException(status_code=404, detail="Unknown broker_id. Use 'moomoo' or 'zerodha'.")

    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Serve compiled React SPA in production (Render / Docker)
if STATIC_DIR.is_dir():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        index_html = STATIC_DIR / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))
        raise HTTPException(status_code=404, detail="Frontend build not found")
