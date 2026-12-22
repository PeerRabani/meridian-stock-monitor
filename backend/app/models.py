"""Pydantic schemas for Meridian Tri-Market Stock Monitor."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from .config import MarketCode


BreakoutStage = Literal[
    "BREAKOUT_CONFIRMED",
    "PRE_BREAKOUT",
    "SQUEEZE_COIL",
    "PULLBACK_EMA20",
    "EXTENDED",
    "NEUTRAL",
]


class CandlePoint(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    ema20: Optional[float] = None
    ema50: Optional[float] = None
    bb_upper: Optional[float] = None
    bb_lower: Optional[float] = None


class TechnicalMetrics(BaseModel):
    ema10: float
    ema20: float
    ema50: float
    sma200: Optional[float] = None
    ema_stack_aligned: bool
    rsi14: float
    macd: float
    macd_signal: float
    macd_hist: float
    macd_bullish: bool
    adx14: float
    atr14: float
    atr_pct: float
    rvol: float
    avg_vol20: float
    high_20d: float
    low_20d: float
    high_52w: float
    pct_from_20d_high: float
    pct_from_52w_high: float
    breakout_20d: bool
    breakout_52w: bool
    squeeze_on: bool
    squeeze_fired: bool
    squeeze_bars: int
    vcp_tightness: float  # 0-100 higher = tighter volatility contraction


class FundamentalMetrics(BaseModel):
    market_cap: Optional[float] = None
    market_cap_formatted: str = "N/A"
    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    peg_ratio: Optional[float] = None
    price_to_sales: Optional[float] = None
    roe_pct: Optional[float] = None
    operating_margin_pct: Optional[float] = None
    revenue_growth_pct: Optional[float] = None
    earnings_growth_pct: Optional[float] = None
    debt_to_equity: Optional[float] = None
    next_earnings_date: Optional[str] = None
    days_to_earnings: Optional[int] = None
    earnings_risk: Literal["SAFE", "CAUTION", "IMMINENT", "UNKNOWN"] = "UNKNOWN"


class RelativeStrengthMetrics(BaseModel):
    benchmark_symbol: str
    benchmark_name: str
    stock_return_1m: float
    stock_return_3m: float
    benchmark_return_1m: float
    benchmark_return_3m: float
    alpha_1m: float
    alpha_3m: float
    rs_rating: int  # 1-99 percentile within market universe


class TradePlan(BaseModel):
    entry_price: float
    breakout_pivot: float
    stop_loss: float
    stop_loss_pct: float
    target_1: float
    target_1_pct: float
    target_2: float
    target_2_pct: float
    risk_reward_t1: float
    risk_reward_t2: float
    lot_size: int
    horizon_note: str


class ScoreBreakdown(BaseModel):
    total: int
    breakout_volume: int   # 0-35
    momentum_squeeze: int  # 0-25
    fundamentals: int      # 0-20
    relative_strength: int # 0-20
    signals: List[str]
    warnings: List[str]


class BrokerLinks(BaseModel):
    broker_id: str
    broker_name: str
    broker_symbol: str
    primary_url: str
    chart_url: str
    research_url: str


class StockAnalysis(BaseModel):
    symbol: str
    name: str
    market: MarketCode
    exchange: str
    currency: str
    currency_symbol: str
    sector: str
    cap_tier: Literal["LARGE", "MID"]
    price: float
    change_1d_pct: float
    change_5d_pct: float
    stage: BreakoutStage
    stage_label: str
    technicals: TechnicalMetrics
    fundamentals: FundamentalMetrics
    relative_strength: RelativeStrengthMetrics
    trade_plan: TradePlan
    score: ScoreBreakdown
    broker: BrokerLinks
    in_watchlist: bool = False
    is_custom: bool = False
    updated_at: str


class StockDetailResponse(StockAnalysis):
    candles: List[CandlePoint]
    notes: str = ""
    alert_price: Optional[float] = None


class MarketBenchmarkStatus(BaseModel):
    market: MarketCode
    name: str
    exchange: str
    broker_name: str
    benchmark_symbol: str
    benchmark_name: str
    benchmark_price: Optional[float] = None
    benchmark_change_1d_pct: Optional[float] = None
    is_open: bool
    local_time: str
    session_hours: str
    large_cap_label: str
    mid_cap_label: str
    small_cap_rule: str
    lot_size: int
    stock_count: int
    breakout_count: int


class ScreenerResponse(BaseModel):
    stocks: List[StockAnalysis]
    benchmarks: List[MarketBenchmarkStatus]
    last_refreshed: Optional[str] = None
    data_source: str = "Yahoo Finance (Live)"
    excluded_small_caps: List[Dict[str, str]] = Field(default_factory=list)


class AddTickerRequest(BaseModel):
    symbol: str
    market: Optional[MarketCode] = None


class WatchlistUpdateRequest(BaseModel):
    symbol: str
    in_watchlist: bool
    notes: Optional[str] = None
    alert_price: Optional[float] = None


class BrokerConfigPayload(BaseModel):
    moomoo_host: str = "127.0.0.1"
    moomoo_port: int = 11111
    moomoo_enabled: bool = False
    zerodha_api_key_set: bool = False
    zerodha_enabled: bool = False
    default_capital_us: float = 25000.0
    default_capital_jp: float = 3000000.0
    default_capital_in: float = 1000000.0
    default_risk_pct: float = 1.0


class BrokerStatusItem(BaseModel):
    broker_id: str
    name: str
    markets: List[MarketCode]
    mode: Literal["DEEP_LINK_AND_CSV", "LIVE_API_CONNECTED", "API_DISCONNECTED"]
    connected: bool
    details: str
    setup_steps: List[str]
    sdk_package: str
