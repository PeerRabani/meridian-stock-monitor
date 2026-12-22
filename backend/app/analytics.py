"""Technical breakout, squeeze/VCP, fundamental quality, RS, and ATR trade-plan engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import math

import numpy as np
import pandas as pd

from .config import MARKETS, MarketCode
from .models import (
    BreakoutStage,
    CandlePoint,
    FundamentalMetrics,
    RelativeStrengthMetrics,
    ScoreBreakdown,
    TechnicalMetrics,
    TradePlan,
)


def _safe_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None:
        return default
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (TypeError, ValueError):
        return default


def format_market_cap(market: MarketCode, cap: Optional[float]) -> str:
    if cap is None or cap <= 0:
        return "N/A"
    if market == "US":
        if cap >= 1e12:
            return f"${cap / 1e12:.2f}T"
        return f"${cap / 1e9:.1f}B"
    if market == "JP":
        if cap >= 1e12:
            return f"¥{cap / 1e12:.2f}T"
        return f"¥{cap / 1e9:.0f}B"
    # India: 1 Crore = 1e7 INR
    crores = cap / 1e7
    if crores >= 100_000:
        return f"₹{crores / 100_000:.2f}L Cr"
    return f"₹{crores:,.0f} Cr"


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["High"]
    low = df["Low"]
    prev_close = df["Close"].shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["High"]
    low = df["Low"]
    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    atr = compute_atr(df, period).replace(0, np.nan)
    plus_di = 100.0 * pd.Series(plus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    minus_di = 100.0 * pd.Series(minus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    denom = (plus_di + minus_di).replace(0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / denom
    adx = dx.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    return adx.fillna(15.0)


def compute_technicals_and_candles(
    df: pd.DataFrame,
    session_elapsed_ratio: float = 1.0,
) -> Tuple[TechnicalMetrics, List[CandlePoint], float, float]:
    """Compute technical indicators and return metrics, chart candles, 1D%, and 5D%."""
    data = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if len(data) < 30:
        raise ValueError(f"Insufficient price history ({len(data)} rows)")

    close = data["Close"].astype(float)
    high = data["High"].astype(float)
    low = data["Low"].astype(float)
    open_ = data["Open"].astype(float)
    vol = data["Volume"].fillna(0.0).astype(float)

    ema10 = close.ewm(span=10, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    sma200 = close.rolling(200).mean() if len(data) >= 200 else pd.Series(np.nan, index=data.index)

    rsi = compute_rsi(close, 14)
    atr = compute_atr(data, 14)
    adx = compute_adx(data, 14)

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    # Bollinger Bands (20, 2.0) vs Keltner Channels (20, 1.5 * ATR) -> TTM Squeeze
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2.0 * bb_std
    bb_lower = bb_mid - 2.0 * bb_std

    kc_upper = ema20 + 1.5 * atr
    kc_lower = ema20 - 1.5 * atr
    squeeze_series = (bb_upper < kc_upper) & (bb_lower > kc_lower)

    # Squeeze duration and firing check
    squeeze_on = bool(squeeze_series.iloc[-1])
    squeeze_bars = 0
    for val in reversed(squeeze_series.tolist()):
        if val:
            squeeze_bars += 1
        else:
            break
    prior_squeeze_recent = bool(squeeze_series.iloc[-4:-1].any()) if len(squeeze_series) >= 5 else False
    squeeze_fired = (not squeeze_on) and prior_squeeze_recent and float(close.iloc[-1]) > float(ema20.iloc[-1])

    # VCP Tightness: compare recent 10-day range contraction vs 40-day baseline
    daily_range_pct = ((high - low) / close.replace(0, np.nan)) * 100.0
    short_range = float(daily_range_pct.iloc[-10:].mean())
    base_range = float(daily_range_pct.iloc[-40:].mean()) if len(data) >= 40 else float(daily_range_pct.mean())
    range_ratio = short_range / max(base_range, 0.25)
    # Ratio <= 0.65 => very tight (90+), ratio >= 1.3 => loose (15)
    vcp_tightness = round(float(np.clip((1.35 - range_ratio) / 0.80 * 100.0, 5.0, 99.0)), 1)

    # Breakout levels using PRIOR bars (excluding current bar to avoid self-referencing)
    prior_20_high = float(high.iloc[-21:-1].max()) if len(high) > 21 else float(high.iloc[:-1].max())
    prior_20_low = float(low.iloc[-21:-1].min()) if len(low) > 21 else float(low.iloc[:-1].min())
    lookback_52w = min(len(high) - 1, 252)
    prior_52w_high = float(high.iloc[-lookback_52w - 1 : -1].max())

    last_close = float(close.iloc[-1])
    prev_close = float(close.iloc[-2]) if len(close) >= 2 else last_close
    close_5d_ago = float(close.iloc[-6]) if len(close) >= 6 else float(close.iloc[0])

    change_1d_pct = ((last_close - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
    change_5d_pct = ((last_close - close_5d_ago) / close_5d_ago * 100.0) if close_5d_ago > 0 else 0.0

    # Relative Volume (pace-adjusted during active trading session; guard against zero latest volume)
    latest_vol = float(vol.iloc[-1])
    used_prev_bar = False
    if latest_vol <= 0 and len(vol) >= 2:
        latest_vol = float(vol.iloc[-2])
        used_prev_bar = True
    avg_vol20 = float(vol.iloc[-21:-1].replace(0, np.nan).mean()) if len(vol) > 21 else float(vol.mean())
    if math.isnan(avg_vol20) or avg_vol20 <= 0:
        avg_vol20 = max(latest_vol, 1.0)
    elapsed = 1.0 if used_prev_bar else float(np.clip(session_elapsed_ratio, 0.2, 1.0))
    rvol = round((latest_vol / avg_vol20) / elapsed, 2)

    pct_from_20d_high = ((last_close - prior_20_high) / prior_20_high * 100.0) if prior_20_high > 0 else 0.0
    pct_from_52w_high = ((last_close - prior_52w_high) / prior_52w_high * 100.0) if prior_52w_high > 0 else 0.0

    breakout_20d = last_close >= prior_20_high * 0.998
    breakout_52w = last_close >= prior_52w_high * 0.995

    last_ema10 = float(ema10.iloc[-1])
    last_ema20 = float(ema20.iloc[-1])
    last_ema50 = float(ema50.iloc[-1])
    last_sma200 = _safe_float(sma200.iloc[-1])

    ema_stack_aligned = (
        last_close > last_ema10 > last_ema20 > last_ema50
        and (last_sma200 is None or last_ema50 > last_sma200)
    )

    last_macd = float(macd.iloc[-1])
    last_macd_sig = float(macd_sig.iloc[-1])
    last_macd_hist = float(macd_hist.iloc[-1])
    prev_macd_hist = float(macd_hist.iloc[-2]) if len(macd_hist) >= 2 else last_macd_hist
    macd_bullish = (last_macd > last_macd_sig) and (last_macd_hist >= prev_macd_hist * 0.95)

    last_atr = float(atr.iloc[-1])
    atr_pct = (last_atr / last_close * 100.0) if last_close > 0 else 2.0

    metrics = TechnicalMetrics(
        ema10=round(last_ema10, 2),
        ema20=round(last_ema20, 2),
        ema50=round(last_ema50, 2),
        sma200=round(last_sma200, 2) if last_sma200 is not None else None,
        ema_stack_aligned=ema_stack_aligned,
        rsi14=round(float(rsi.iloc[-1]), 1),
        macd=round(last_macd, 3),
        macd_signal=round(last_macd_sig, 3),
        macd_hist=round(last_macd_hist, 3),
        macd_bullish=macd_bullish,
        adx14=round(float(adx.iloc[-1]), 1),
        atr14=round(last_atr, 2),
        atr_pct=round(atr_pct, 2),
        rvol=rvol,
        avg_vol20=round(avg_vol20, 0),
        high_20d=round(prior_20_high, 2),
        low_20d=round(prior_20_low, 2),
        high_52w=round(prior_52w_high, 2),
        pct_from_20d_high=round(pct_from_20d_high, 2),
        pct_from_52w_high=round(pct_from_52w_high, 2),
        breakout_20d=breakout_20d,
        breakout_52w=breakout_52w,
        squeeze_on=squeeze_on,
        squeeze_fired=squeeze_fired,
        squeeze_bars=squeeze_bars,
        vcp_tightness=vcp_tightness,
    )

    # Build last 130 trading days of chart candles (~6 months) for lightweight-charts
    tail = data.iloc[-130:]
    candles: List[CandlePoint] = []
    for idx, row in tail.iterrows():
        ts = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
        candles.append(
            CandlePoint(
                time=ts,
                open=round(float(row["Open"]), 2),
                high=round(float(row["High"]), 2),
                low=round(float(row["Low"]), 2),
                close=round(float(row["Close"]), 2),
                volume=round(float(row["Volume"]) if not pd.isna(row["Volume"]) else 0.0, 0),
                ema20=round(float(ema20.loc[idx]), 2) if not pd.isna(ema20.loc[idx]) else None,
                ema50=round(float(ema50.loc[idx]), 2) if not pd.isna(ema50.loc[idx]) else None,
                bb_upper=round(float(bb_upper.loc[idx]), 2) if not pd.isna(bb_upper.loc[idx]) else None,
                bb_lower=round(float(bb_lower.loc[idx]), 2) if not pd.isna(bb_lower.loc[idx]) else None,
            )
        )

    return metrics, candles, round(change_1d_pct, 2), round(change_5d_pct, 2)


def build_fundamentals(market: MarketCode, info: Dict[str, Any]) -> FundamentalMetrics:
    """Extract short-term swing fundamental quality metrics and earnings date risk guard."""
    market_cap = _safe_float(info.get("marketCap"))
    trailing_pe = _safe_float(info.get("trailingPE"))
    forward_pe = _safe_float(info.get("forwardPE"))
    peg_ratio = _safe_float(info.get("pegRatio") or info.get("trailingPegRatio"))
    price_to_sales = _safe_float(info.get("priceToSalesTrailing12Months"))

    roe = _safe_float(info.get("returnOnEquity"))
    op_margin = _safe_float(info.get("operatingMargins"))
    rev_growth = _safe_float(info.get("revenueGrowth"))
    earn_growth = _safe_float(info.get("earningsQuarterlyGrowth") or info.get("earningsGrowth"))
    debt_to_equity = _safe_float(info.get("debtToEquity"))

    # Next earnings date guard
    next_earnings_date: Optional[str] = None
    days_to_earnings: Optional[int] = None
    earnings_risk: str = "UNKNOWN"

    now_utc = datetime.now(timezone.utc)
    ts_candidates = [
        info.get("earningsTimestampStart"),
        info.get("earningsTimestamp"),
        info.get("earningsTimestampEnd"),
    ]
    for ts in ts_candidates:
        ts_val = _safe_float(ts)
        if ts_val and ts_val > 1_000_000_000:
            dt = datetime.fromtimestamp(ts_val, tz=timezone.utc)
            delta_days = (dt.date() - now_utc.date()).days
            if -1 <= delta_days <= 180:
                next_earnings_date = dt.strftime("%Y-%m-%d")
                days_to_earnings = max(delta_days, 0)
                if days_to_earnings <= 7:
                    earnings_risk = "IMMINENT"
                elif days_to_earnings <= 14:
                    earnings_risk = "CAUTION"
                else:
                    earnings_risk = "SAFE"
                break

    return FundamentalMetrics(
        market_cap=market_cap,
        market_cap_formatted=format_market_cap(market, market_cap),
        trailing_pe=round(trailing_pe, 1) if trailing_pe is not None else None,
        forward_pe=round(forward_pe, 1) if forward_pe is not None else None,
        peg_ratio=round(peg_ratio, 2) if peg_ratio is not None else None,
        price_to_sales=round(price_to_sales, 2) if price_to_sales is not None else None,
        roe_pct=round(roe * 100.0, 1) if roe is not None else None,
        operating_margin_pct=round(op_margin * 100.0, 1) if op_margin is not None else None,
        revenue_growth_pct=round(rev_growth * 100.0, 1) if rev_growth is not None else None,
        earnings_growth_pct=round(earn_growth * 100.0, 1) if earn_growth is not None else None,
        debt_to_equity=round(debt_to_equity, 1) if debt_to_equity is not None else None,
        next_earnings_date=next_earnings_date,
        days_to_earnings=days_to_earnings,
        earnings_risk=earnings_risk,
    )


def compute_period_returns(df: pd.DataFrame) -> Tuple[float, float]:
    """Return 1-month (~21 trading days) and 3-month (~63 trading days) percentage returns."""
    close = df["Close"].dropna().astype(float)
    if len(close) < 2:
        return 0.0, 0.0
    last = float(close.iloc[-1])
    c_1m = float(close.iloc[-22]) if len(close) >= 22 else float(close.iloc[0])
    c_3m = float(close.iloc[-64]) if len(close) >= 64 else float(close.iloc[0])
    ret_1m = ((last - c_1m) / c_1m * 100.0) if c_1m > 0 else 0.0
    ret_3m = ((last - c_3m) / c_3m * 100.0) if c_3m > 0 else 0.0
    return round(ret_1m, 2), round(ret_3m, 2)


def classify_stage(price: float, tech: TechnicalMetrics) -> Tuple[BreakoutStage, str]:
    if (tech.breakout_20d or tech.breakout_52w) and tech.rvol >= 1.3 and price >= tech.ema20:
        return "BREAKOUT_CONFIRMED", "Breakout Confirmed"
    if tech.squeeze_fired and price >= tech.ema20:
        return "BREAKOUT_CONFIRMED", "Squeeze Breakout"
    if tech.squeeze_on and price >= tech.ema50 and tech.pct_from_20d_high >= -6.0:
        return "SQUEEZE_COIL", "Squeeze Coil"
    if tech.pct_from_20d_high >= -3.5 and price >= tech.ema20 and (tech.ema20 >= tech.ema50 or tech.vcp_tightness >= 60):
        return "PRE_BREAKOUT", "Pre-Breakout"
    if tech.ema_stack_aligned and abs((price - tech.ema20) / max(tech.ema20, 0.01) * 100.0) <= 2.5 and tech.rsi14 >= 45:
        return "PULLBACK_EMA20", "EMA20 Pullback"
    if price > tech.ema20 * 1.11 and tech.rsi14 >= 74:
        return "EXTENDED", "Extended"
    return "NEUTRAL", "Consolidating"


def build_trade_plan(market: MarketCode, price: float, tech: TechnicalMetrics, stage: BreakoutStage) -> TradePlan:
    cfg = MARKETS[market]
    pivot = tech.high_20d if tech.high_20d > 0 else price
    entry = price if stage in ("BREAKOUT_CONFIRMED", "PULLBACK_EMA20") else max(price, round(pivot * 1.002, 2))

    # ATR stop bounded between 2.2% and 8.5% for 1-4 week swing risk control
    raw_stop = entry - 1.5 * tech.atr14
    min_stop = entry * 0.915
    max_stop = entry * 0.978
    # Prefer EMA20 as trailing structural floor if within reasonable range
    if tech.ema20 < entry and tech.ema20 >= min_stop:
        structural_stop = min(raw_stop, tech.ema20 * 0.992)
    else:
        structural_stop = raw_stop
    stop_loss = round(float(np.clip(structural_stop, min_stop, max_stop)), 2)

    risk_per_share = max(entry - stop_loss, entry * 0.02)
    stop_loss_pct = round((entry - stop_loss) / entry * 100.0, 2)

    target_1 = round(entry + 1.5 * risk_per_share, 2)
    target_2 = round(entry + 2.5 * risk_per_share, 2)
    target_1_pct = round((target_1 - entry) / entry * 100.0, 2)
    target_2_pct = round((target_2 - entry) / entry * 100.0, 2)

    if stage == "BREAKOUT_CONFIRMED":
        horizon_note = "Active 1–3 wk swing breakout. Trail stop to EMA10/EMA20 once T1 hits."
    elif stage in ("PRE_BREAKOUT", "SQUEEZE_COIL"):
        horizon_note = f"Wait for close/volume surge above pivot ({cfg.currency_symbol}{pivot:,.2f}) with RVOL ≥ 1.5x."
    elif stage == "PULLBACK_EMA20":
        horizon_note = "Low-risk pullback entry in Stage 2 uptrend near EMA20 support."
    elif stage == "EXTENDED":
        horizon_note = "Stretched >11% above EMA20 — avoid chasing; wait for 3–5 day consolidation."
    else:
        horizon_note = "Base building. Monitor for EMA20 reclaim and volatility contraction."

    return TradePlan(
        entry_price=round(entry, 2),
        breakout_pivot=round(pivot, 2),
        stop_loss=stop_loss,
        stop_loss_pct=stop_loss_pct,
        target_1=target_1,
        target_1_pct=target_1_pct,
        target_2=target_2,
        target_2_pct=target_2_pct,
        risk_reward_t1=1.5,
        risk_reward_t2=2.5,
        lot_size=cfg.lot_size,
        horizon_note=horizon_note,
    )


def score_stock(
    price: float,
    tech: TechnicalMetrics,
    fund: FundamentalMetrics,
    rs: RelativeStrengthMetrics,
    stage: BreakoutStage,
) -> ScoreBreakdown:
    """Compute transparent 0–100 Short-Term Swing Conviction Score across 4 pillars."""
    signals: List[str] = []
    warnings: List[str] = []

    # 1) Breakout & Volume (0-35)
    bv = 0
    if tech.breakout_52w:
        bv += 14
        signals.append("52-Week High Breakout")
    elif tech.breakout_20d:
        bv += 12
        signals.append("20-Day Resistance Breakout")
    elif tech.pct_from_20d_high >= -2.5:
        bv += 9
        signals.append(f"Within {abs(tech.pct_from_20d_high):.1f}% of 20D Pivot")
    elif tech.pct_from_20d_high >= -5.0:
        bv += 5

    if tech.rvol >= 2.0:
        bv += 13
        signals.append(f"Institutional Volume Surge ({tech.rvol:.1f}x RVOL)")
    elif tech.rvol >= 1.5:
        bv += 10
        signals.append(f"Volume Expansion ({tech.rvol:.1f}x RVOL)")
    elif tech.rvol >= 1.15:
        bv += 6
    elif tech.rvol >= 0.85:
        bv += 3
    else:
        if tech.breakout_20d:
            warnings.append(f"Light breakout volume ({tech.rvol:.1f}x RVOL)")

    if tech.pct_from_52w_high >= -8.0:
        bv += 8
    elif tech.pct_from_52w_high >= -15.0:
        bv += 5
    elif tech.pct_from_52w_high >= -25.0:
        bv += 2
    bv = min(35, bv)

    # 2) Momentum & Volatility Squeeze / VCP (0-25)
    ms = 0
    if tech.ema_stack_aligned:
        ms += 8
        signals.append("Stage 2 EMA Stack (10>20>50)")
    elif price > tech.ema20 and tech.ema20 > tech.ema50:
        ms += 5

    if tech.squeeze_fired:
        ms += 6
        signals.append("BB/KC Squeeze Fired")
    elif tech.squeeze_on:
        ms += 5
        signals.append(f"BB/KC Squeeze Coiling ({tech.squeeze_bars}d)")
    elif tech.vcp_tightness >= 68:
        ms += 4
        signals.append(f"VCP Tight Base ({tech.vcp_tightness:.0f}/100)")

    if 54 <= tech.rsi14 <= 72:
        ms += 5
    elif 45 <= tech.rsi14 < 54:
        ms += 3
    elif tech.rsi14 > 78:
        ms += 1
        warnings.append(f"Overbought RSI ({tech.rsi14:.0f}) — pullback risk")

    if tech.macd_bullish:
        ms += 3
    if tech.adx14 >= 22:
        ms += 3
    elif tech.adx14 >= 16:
        ms += 1
    ms = min(25, ms)

    # 3) Fundamental Quality & Catalyst Guard (0-20)
    f_score = 4  # neutral baseline when fields are partially unavailable
    if fund.earnings_growth_pct is not None:
        if fund.earnings_growth_pct >= 20:
            f_score += 5
            signals.append(f"Strong EPS Growth (+{fund.earnings_growth_pct:.0f}%)")
        elif fund.earnings_growth_pct >= 8:
            f_score += 3
        elif fund.earnings_growth_pct < -15:
            f_score -= 2
            warnings.append(f"Contracting EPS ({fund.earnings_growth_pct:.0f}%)")

    if fund.revenue_growth_pct is not None:
        if fund.revenue_growth_pct >= 12:
            f_score += 4
        elif fund.revenue_growth_pct >= 5:
            f_score += 2

    if fund.roe_pct is not None:
        if fund.roe_pct >= 15:
            f_score += 4
            signals.append(f"High Quality ROE ({fund.roe_pct:.0f}%)")
        elif fund.roe_pct >= 10:
            f_score += 2

    if fund.debt_to_equity is not None:
        if fund.debt_to_equity <= 80:
            f_score += 2
        elif fund.debt_to_equity > 200:
            f_score -= 2
            warnings.append(f"Elevated Leverage (D/E {fund.debt_to_equity:.0f}%)")

    if fund.forward_pe is not None and 5 <= fund.forward_pe <= 35:
        f_score += 2
    elif fund.peg_ratio is not None and 0 < fund.peg_ratio <= 2.0:
        f_score += 2

    if fund.earnings_risk == "IMMINENT" and fund.days_to_earnings is not None:
        f_score -= 3
        warnings.append(f"Earnings in {fund.days_to_earnings}d — binary gap risk")
    elif fund.earnings_risk == "CAUTION" and fund.days_to_earnings is not None:
        warnings.append(f"Earnings in {fund.days_to_earnings}d — size carefully")

    f_score = int(np.clip(f_score, 0, 20))

    # 4) Relative Strength vs Local Benchmark (0-20)
    rs_score = 0
    if rs.rs_rating >= 80:
        rs_score += 10
        signals.append(f"Leader vs {rs.benchmark_name} (RS {rs.rs_rating})")
    elif rs.rs_rating >= 60:
        rs_score += 7
    elif rs.rs_rating >= 40:
        rs_score += 4
    else:
        rs_score += 1

    if rs.alpha_1m > 3.0:
        rs_score += 6
    elif rs.alpha_1m > 0:
        rs_score += 4
    elif rs.alpha_1m > -3.0:
        rs_score += 2

    if rs.alpha_3m > 5.0:
        rs_score += 4
    elif rs.alpha_3m > 0:
        rs_score += 2
    rs_score = min(20, rs_score)

    if stage == "EXTENDED":
        warnings.append("Extended >11% above EMA20")

    total = int(np.clip(bv + ms + f_score + rs_score, 0, 100))
    return ScoreBreakdown(
        total=total,
        breakout_volume=bv,
        momentum_squeeze=ms,
        fundamentals=f_score,
        relative_strength=rs_score,
        signals=signals[:5],
        warnings=warnings[:4],
    )
