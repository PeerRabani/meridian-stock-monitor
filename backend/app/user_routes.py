"""FastAPI router for encrypted user accounts, per-user customizations, individual
equity Buy/Sell tracking, and Master Developer P&L analytics."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from .config import MARKETS
from .market_data import scanner_service
from .models import (
    AdminAnalyticsResponse,
    AdminUserTradeAnalytics,
    CreateTradeRequest,
    CurrencyPnLSummary,
    LoginRequest,
    RegisterRequest,
    TradeListResponse,
    TradeRecordView,
    UpdateCustomizationsRequest,
    UpdateTradeRequest,
    UserCustomizations,
    UserProfileResponse,
    VaultStatusResponse,
    WatchlistUpdateRequest,
)
from .vault import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    AuthError,
    VaultError,
    create_session_token,
    vault_store,
    verify_session_token,
)

router = APIRouter()

CURRENCY_SYMBOLS = {"JPY": "¥", "USD": "$", "INR": "₹"}


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "")
    return proto.lower() == "https" or request.url.scheme == "https"


def _set_session_cookie(response: Response, request: Request, user_id: str, username: str) -> None:
    token = create_session_token(user_id, username, vault_store.get_jwt_secret(), ttl_days=SESSION_TTL_DAYS)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=_is_https(request),
        samesite="lax",
        max_age=SESSION_TTL_DAYS * 86400,
        path="/",
    )


def _clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=_is_https(request),
        samesite="lax",
        path="/",
    )


async def _get_optional_profile(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = verify_session_token(token, vault_store.get_jwt_secret())
    if not payload or not payload.get("sub"):
        return None
    try:
        return await vault_store.get_user_profile(str(payload["sub"]))
    except (AuthError, VaultError):
        return None


async def _require_profile(request: Request) -> Dict[str, Any]:
    profile = await _get_optional_profile(request)
    if not profile:
        raise HTTPException(status_code=401, detail="Please sign in to access your account.")
    return profile


async def _require_master_developer(request: Request) -> Dict[str, Any]:
    profile = await _require_profile(request)
    if not vault_store.is_master_developer(profile["username"], profile["email"]):
        raise HTTPException(status_code=403, detail="Master developer login required.")
    return profile


def _to_profile_response(profile: Dict[str, Any]) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=profile["user_id"],
        username=profile["username"],
        email=profile["email"],
        created_at=profile["created_at"],
        is_admin=vault_store.is_master_developer(profile["username"], profile["email"]),
        storage_mode=vault_store.storage_mode,
        drive_connected=vault_store.drive_configured,
        customizations=UserCustomizations(**(profile.get("customizations") or {})),
    )


def _live_price_map() -> Dict[str, float]:
    cached = scanner_service.get_cached_screener()
    return {s.symbol.upper(): float(s.price) for s in cached.stocks if s.price is not None}


def _enrich_trades(
    raw_records: List[Dict[str, Any]],
    price_map: Dict[str, float],
) -> Tuple[List[TradeRecordView], List[CurrencyPnLSummary], int, int, Optional[float]]:
    sold_by_buy: Dict[str, int] = {}
    for rec in raw_records:
        if rec.get("side") == "SELL" and rec.get("linked_buy_id"):
            bid = str(rec["linked_buy_id"])
            sold_by_buy[bid] = sold_by_buy.get(bid, 0) + int(rec.get("quantity", 0))

    views: List[TradeRecordView] = []
    buckets: Dict[str, Dict[str, Any]] = {}
    total_wins = 0
    total_closed_evals = 0

    for rec in raw_records:
        side = str(rec.get("side", "BUY")).upper()
        sym = str(rec.get("symbol", "")).upper()
        qty = int(rec.get("quantity", 0))
        price = float(rec.get("price", 0.0))
        fees = float(rec.get("fees") or 0.0)
        currency = str(rec.get("currency", "USD")).upper()
        curr_sym = str(rec.get("currency_symbol") or CURRENCY_SYMBOLS.get(currency, "$"))
        cur_price = price_map.get(sym)
        realized = rec.get("realized_pnl")

        remaining_qty = 0
        unrealized: Optional[float] = None
        unrealized_pct: Optional[float] = None

        b = buckets.setdefault(
            currency,
            {
                "currency": currency,
                "currency_symbol": curr_sym,
                "open_cost_basis": 0.0,
                "open_market_value": 0.0,
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0,
                "open_positions": 0,
                "closed_trades": 0,
                "wins": 0,
                "closed_evals": 0,
            },
        )

        if side == "BUY":
            sold = sold_by_buy.get(rec["trade_id"], 0)
            remaining_qty = max(0, qty - sold) if rec.get("status") != "CLOSED" else 0
            if remaining_qty > 0:
                cost = remaining_qty * price
                b["open_cost_basis"] += cost
                b["open_positions"] += 1
                if cur_price is not None:
                    mkt_val = remaining_qty * cur_price
                    u_pnl = round(mkt_val - cost - fees, 2)
                    unrealized = u_pnl
                    unrealized_pct = round(((cur_price - price) / price) * 100.0, 2) if price > 0 else 0.0
                    b["open_market_value"] += mkt_val
                    b["unrealized_pnl"] += u_pnl
                else:
                    b["open_market_value"] += cost
        else:
            b["closed_trades"] += 1
            if realized is not None:
                r_val = float(realized)
                b["realized_pnl"] += r_val
                b["closed_evals"] += 1
                total_closed_evals += 1
                if r_val > 0:
                    b["wins"] += 1
                    total_wins += 1

        views.append(
            TradeRecordView(
                trade_id=rec["trade_id"],
                side=side,
                symbol=sym,
                name=rec.get("name", ""),
                market=rec["market"],
                broker=rec.get("broker", "moomoo"),
                currency=currency,
                currency_symbol=curr_sym,
                quantity=qty,
                remaining_quantity=remaining_qty,
                price=price,
                current_price=cur_price,
                stop_loss=rec.get("stop_loss"),
                target_price=rec.get("target_price"),
                fees=fees,
                executed_at=rec.get("executed_at", ""),
                linked_buy_id=rec.get("linked_buy_id"),
                status=rec.get("status", "OPEN"),
                setup_tag=rec.get("setup_tag", ""),
                notes=rec.get("notes", ""),
                realized_pnl=round(float(realized), 2) if realized is not None else None,
                unrealized_pnl=unrealized,
                unrealized_pnl_pct=unrealized_pct,
            )
        )

    summaries: List[CurrencyPnLSummary] = []
    for cur in ("USD", "JPY", "INR"):
        if cur in buckets:
            b = buckets[cur]
            wr = round((b["wins"] / b["closed_evals"]) * 100.0, 1) if b["closed_evals"] > 0 else None
            summaries.append(
                CurrencyPnLSummary(
                    currency=b["currency"],
                    currency_symbol=b["currency_symbol"],
                    open_cost_basis=round(b["open_cost_basis"], 2),
                    open_market_value=round(b["open_market_value"], 2),
                    unrealized_pnl=round(b["unrealized_pnl"], 2),
                    realized_pnl=round(b["realized_pnl"], 2),
                    total_pnl=round(b["unrealized_pnl"] + b["realized_pnl"], 2),
                    open_positions=b["open_positions"],
                    closed_trades=b["closed_trades"],
                    win_rate_pct=wr,
                )
            )

    open_positions = sum(s.open_positions for s in summaries)
    closed_trades = sum(s.closed_trades for s in summaries)
    overall_wr = round((total_wins / total_closed_evals) * 100.0, 1) if total_closed_evals > 0 else None
    return views, summaries, open_positions, closed_trades, overall_wr


# ---------------------------------------------------------------------------
# Auth & Encrypted Vault Status Endpoints
# ---------------------------------------------------------------------------

@router.get("/api/auth/vault-status", response_model=VaultStatusResponse)
async def get_vault_status():
    status = await vault_store.ping_drive()
    return VaultStatusResponse(**status)


@router.get("/api/auth/me")
async def get_current_session(request: Request):
    profile = await _get_optional_profile(request)
    if not profile:
        return {
            "authenticated": False,
            "user": None,
            "storage_mode": vault_store.storage_mode,
            "drive_connected": vault_store.drive_configured,
        }
    return {
        "authenticated": True,
        "user": _to_profile_response(profile).model_dump(),
        "storage_mode": vault_store.storage_mode,
        "drive_connected": vault_store.drive_configured,
    }


@router.post("/api/auth/register", response_model=UserProfileResponse)
async def register_account(req: RegisterRequest, request: Request, response: Response):
    try:
        profile = await vault_store.register_user(req.username, req.email, req.password)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    _set_session_cookie(response, request, profile["user_id"], profile["username"])
    return _to_profile_response(profile)


@router.post("/api/auth/login", response_model=UserProfileResponse)
async def login_account(req: LoginRequest, request: Request, response: Response):
    try:
        profile = await vault_store.authenticate_user(req.identifier, req.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    _set_session_cookie(response, request, profile["user_id"], profile["username"])
    return _to_profile_response(profile)


@router.post("/api/auth/logout")
async def logout_account(request: Request, response: Response):
    _clear_session_cookie(response, request)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Per-User Encrypted Customizations & Watchlist
# ---------------------------------------------------------------------------

@router.put("/api/user/customizations", response_model=UserProfileResponse)
async def save_user_customizations(req: UpdateCustomizationsRequest, request: Request):
    profile = await _require_profile(request)
    patch = {k: v for k, v in req.model_dump().items() if v is not None}
    try:
        updated = await vault_store.update_customizations(profile["user_id"], patch)
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return _to_profile_response(updated)


@router.post("/api/user/watchlist", response_model=UserProfileResponse)
async def save_user_watchlist(req: WatchlistUpdateRequest, request: Request):
    profile = await _require_profile(request)
    try:
        updated = await vault_store.update_user_watchlist_item(
            profile["user_id"],
            symbol=req.symbol,
            in_watchlist=req.in_watchlist,
            notes=req.notes,
        )
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return _to_profile_response(updated)


# ---------------------------------------------------------------------------
# Per-User Individual Equity Buy & Sell Trades
# ---------------------------------------------------------------------------

@router.get("/api/trades", response_model=TradeListResponse)
async def list_user_trades(request: Request):
    profile = await _require_profile(request)
    try:
        raw = await vault_store.get_trades(profile["user_id"])
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    views, summaries, open_pos, closed_cnt, overall_wr = _enrich_trades(raw, _live_price_map())
    return TradeListResponse(
        trades=views,
        summaries=summaries,
        total_trades=len(views),
        open_positions=open_pos,
        closed_trades=closed_cnt,
        overall_win_rate_pct=overall_wr,
    )


@router.post("/api/trades", response_model=TradeRecordView)
async def log_user_trade(req: CreateTradeRequest, request: Request):
    profile = await _require_profile(request)
    mcfg = MARKETS[req.market]
    payload = req.model_dump()
    payload["currency"] = mcfg.currency
    payload["currency_symbol"] = mcfg.currency_symbol
    if not payload.get("broker"):
        payload["broker"] = mcfg.broker_name
    try:
        created = await vault_store.create_trade(profile["user_id"], payload)
        all_raw = await vault_store.get_trades(profile["user_id"])
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    views, _, _, _, _ = _enrich_trades(all_raw, _live_price_map())
    match = next((v for v in views if v.trade_id == created["trade_id"]), None)
    if not match:
        raise HTTPException(status_code=500, detail="Trade saved but could not be reloaded.")
    return match


@router.put("/api/trades/{trade_id}", response_model=TradeRecordView)
async def edit_user_trade(trade_id: str, req: UpdateTradeRequest, request: Request):
    profile = await _require_profile(request)
    patch = {k: v for k, v in req.model_dump().items() if v is not None}
    try:
        await vault_store.update_trade(profile["user_id"], trade_id, patch)
        all_raw = await vault_store.get_trades(profile["user_id"])
    except VaultError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    views, _, _, _, _ = _enrich_trades(all_raw, _live_price_map())
    match = next((v for v in views if v.trade_id == trade_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Trade not found.")
    return match


@router.delete("/api/trades/{trade_id}")
async def remove_user_trade(trade_id: str, request: Request):
    profile = await _require_profile(request)
    try:
        ok = await vault_store.delete_trade(profile["user_id"], trade_id)
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Trade not found.")
    return {"deleted": trade_id}


@router.get("/api/trades/export.csv")
async def export_user_trades_csv(request: Request):
    profile = await _require_profile(request)
    raw = await vault_store.get_trades(profile["user_id"])
    views, _, _, _, _ = _enrich_trades(raw, _live_price_map())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Trade ID",
            "Executed At",
            "Side",
            "Symbol",
            "Name",
            "Market",
            "Broker",
            "Currency",
            "Quantity",
            "Remaining Qty",
            "Price",
            "Live Price",
            "Stop Loss",
            "Target",
            "Fees",
            "Status",
            "Realized P&L",
            "Unrealized P&L",
            "Setup Tag",
            "Notes",
        ]
    )
    for t in views:
        writer.writerow(
            [
                t.trade_id,
                t.executed_at,
                t.side,
                t.symbol,
                t.name,
                t.market,
                t.broker,
                t.currency,
                t.quantity,
                t.remaining_quantity,
                t.price,
                t.current_price if t.current_price is not None else "",
                t.stop_loss if t.stop_loss is not None else "",
                t.target_price if t.target_price is not None else "",
                t.fees,
                t.status,
                t.realized_pnl if t.realized_pnl is not None else "",
                t.unrealized_pnl if t.unrealized_pnl is not None else "",
                t.setup_tag,
                t.notes,
            ]
        )
    filename = f"meridian_trades_{profile['username']}.csv"
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Master Developer Only — Cross-User Trade & P&L Analytics
# ---------------------------------------------------------------------------

@router.get("/api/admin/analytics", response_model=AdminAnalyticsResponse)
async def get_master_developer_analytics(request: Request):
    await _require_master_developer(request)
    try:
        all_users = await vault_store.list_all_users_with_trades()
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    price_map = _live_price_map()
    user_reports: List[AdminUserTradeAnalytics] = []
    global_currency: Dict[str, Dict[str, Any]] = {}
    total_trades = 0
    active_traders = 0
    total_open = 0
    total_closed = 0
    global_wins = 0
    global_evals = 0

    for u in all_users:
        raw_trades = u["trades"]
        views, summaries, open_pos, closed_cnt, wr = _enrich_trades(raw_trades, price_map)
        buy_cnt = sum(1 for t in views if t.side == "BUY")
        sell_cnt = sum(1 for t in views if t.side == "SELL")
        top_syms = [sym for sym, _ in Counter(t.symbol for t in views).most_common(5)]

        if views:
            active_traders += 1
        total_trades += len(views)
        total_open += open_pos
        total_closed += closed_cnt

        for t in views:
            if t.side == "SELL" and t.realized_pnl is not None:
                global_evals += 1
                if t.realized_pnl > 0:
                    global_wins += 1

        for s in summaries:
            gb = global_currency.setdefault(
                s.currency,
                {
                    "currency": s.currency,
                    "currency_symbol": s.currency_symbol,
                    "open_cost_basis": 0.0,
                    "open_market_value": 0.0,
                    "unrealized_pnl": 0.0,
                    "realized_pnl": 0.0,
                    "open_positions": 0,
                    "closed_trades": 0,
                    "wins": 0,
                    "evals": 0,
                },
            )
            gb["open_cost_basis"] += s.open_cost_basis
            gb["open_market_value"] += s.open_market_value
            gb["unrealized_pnl"] += s.unrealized_pnl
            gb["realized_pnl"] += s.realized_pnl
            gb["open_positions"] += s.open_positions
            gb["closed_trades"] += s.closed_trades

        for t in views:
            if t.side == "SELL" and t.realized_pnl is not None and t.currency in global_currency:
                global_currency[t.currency]["evals"] += 1
                if t.realized_pnl > 0:
                    global_currency[t.currency]["wins"] += 1

        user_reports.append(
            AdminUserTradeAnalytics(
                user_id=u["user_id"],
                username=u["username"],
                email=u["email"],
                created_at=u["created_at"],
                is_admin=u["is_admin"],
                total_trades=len(views),
                buy_count=buy_cnt,
                sell_count=sell_cnt,
                open_positions=open_pos,
                closed_trades=closed_cnt,
                win_rate_pct=wr,
                top_symbols=top_syms,
                summaries=summaries,
                trades=views,
            )
        )

    currency_totals: List[CurrencyPnLSummary] = []
    for cur in ("USD", "JPY", "INR"):
        if cur in global_currency:
            gb = global_currency[cur]
            c_wr = round((gb["wins"] / gb["evals"]) * 100.0, 1) if gb["evals"] > 0 else None
            currency_totals.append(
                CurrencyPnLSummary(
                    currency=gb["currency"],
                    currency_symbol=gb["currency_symbol"],
                    open_cost_basis=round(gb["open_cost_basis"], 2),
                    open_market_value=round(gb["open_market_value"], 2),
                    unrealized_pnl=round(gb["unrealized_pnl"], 2),
                    realized_pnl=round(gb["realized_pnl"], 2),
                    total_pnl=round(gb["unrealized_pnl"] + gb["realized_pnl"], 2),
                    open_positions=gb["open_positions"],
                    closed_trades=gb["closed_trades"],
                    win_rate_pct=c_wr,
                )
            )

    overall_wr = round((global_wins / global_evals) * 100.0, 1) if global_evals > 0 else None
    return AdminAnalyticsResponse(
        total_users=len(user_reports),
        active_traders=active_traders,
        total_trades=total_trades,
        open_positions=total_open,
        closed_trades=total_closed,
        overall_win_rate_pct=overall_wr,
        storage_mode=vault_store.storage_mode,
        drive_connected=vault_store.drive_configured,
        currency_totals=currency_totals,
        users=user_reports,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


@router.get("/api/admin/analytics/export.csv")
async def export_master_developer_analytics_csv(request: Request):
    await _require_master_developer(request)
    all_users = await vault_store.list_all_users_with_trades()
    price_map = _live_price_map()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "User ID",
            "Username",
            "Email",
            "Trade ID",
            "Executed At",
            "Side",
            "Symbol",
            "Market",
            "Broker",
            "Currency",
            "Quantity",
            "Remaining Qty",
            "Price",
            "Live Price",
            "Stop Loss",
            "Target",
            "Fees",
            "Status",
            "Realized P&L",
            "Unrealized P&L",
            "Unrealized P&L %",
            "Setup Tag",
            "Notes",
        ]
    )
    for u in all_users:
        views, _, _, _, _ = _enrich_trades(u["trades"], price_map)
        for t in views:
            writer.writerow(
                [
                    u["user_id"],
                    u["username"],
                    u["email"],
                    t.trade_id,
                    t.executed_at,
                    t.side,
                    t.symbol,
                    t.market,
                    t.broker,
                    t.currency,
                    t.quantity,
                    t.remaining_quantity,
                    t.price,
                    t.current_price if t.current_price is not None else "",
                    t.stop_loss if t.stop_loss is not None else "",
                    t.target_price if t.target_price is not None else "",
                    t.fees,
                    t.status,
                    t.realized_pnl if t.realized_pnl is not None else "",
                    t.unrealized_pnl if t.unrealized_pnl is not None else "",
                    t.unrealized_pnl_pct if t.unrealized_pnl_pct is not None else "",
                    t.setup_tag,
                    t.notes,
                ]
            )
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="meridian_all_users_analytics.csv"'},
    )
