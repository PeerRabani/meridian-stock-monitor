"""Pydantic schemas for Meridian Tri-Market Stock & Sector Flow Monitor."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from .config import CapTier, MarketCode


BreakoutStage = Literal[
    "BREAKOUT_CONFIRMED",
    "PRE_BREAKOUT",
    "SQUEEZE_COIL",
    "PULLBACK_EMA20",
    "EXTENDED",
    "NEUTRAL",
]

FlowRegime = Literal[
    "STRONG_INFLOW",
    "ACCUMULATION",
    "ROTATION",
    "DISTRIBUTION",
    "HEAVY_OUTFLOW",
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
    vcp_tightness: float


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
    rs_rating: int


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
    breakout_volume: int
    momentum_squeeze: int
    fundamentals: int
    relative_strength: int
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
    cap_tier: CapTier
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
    benchmark_id: str = ""
    market: MarketCode
    filter_exchange: Optional[str] = None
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
    small_cap_label: str
    small_cap_rule: str
    lot_size: int
    stock_count: int
    small_cap_count: int = 0
    breakout_count: int


class ScreenerResponse(BaseModel):
    stocks: List[StockAnalysis]
    benchmarks: List[MarketBenchmarkStatus]
    last_refreshed: Optional[str] = None
    data_source: str = "Yahoo Finance (Live)"
    excluded_small_caps: List[Dict[str, str]] = Field(default_factory=list)


# --- Sector Overview & Daily Investment Inflow / Outflow Models ---

class SectorFlowDay(BaseModel):
    time: str
    inflow: float
    outflow: float
    net_flow: float
    cumulative_flow: float
    turnover: float
    return_1d_pct: float


class SectorConstituentSummary(BaseModel):
    symbol: str
    name: str
    cap_tier: CapTier
    price: float
    change_1d_pct: float
    stage_label: str
    score: int
    rvol: float


class SectorSummaryCommentary(BaseModel):
    headline: str
    pattern_name: str
    flow_narrative: str
    trading_takeaway: str


class SectorOverviewItem(BaseModel):
    sector_id: str
    market: MarketCode
    market_name: str
    sector: str
    currency: str
    currency_symbol: str
    stock_count: int
    total_directory_count: int = 0
    large_count: int
    mid_count: int
    small_count: int
    breakout_count: int
    breadth_above_ema20_pct: float
    return_1d_pct: float
    return_5d_pct: float
    return_20d_pct: float
    today_inflow: float
    today_outflow: float
    today_net_flow: float
    today_inflow_fmt: str
    today_outflow_fmt: str
    today_net_flow_fmt: str
    net_flow_5d: float
    net_flow_5d_fmt: str
    net_flow_20d: float
    net_flow_20d_fmt: str
    cmf_20: float
    inflow_streak: int
    flow_regime: FlowRegime
    flow_regime_label: str
    summary: SectorSummaryCommentary
    history: List[SectorFlowDay]
    constituents: List[SectorConstituentSummary]
    updated_at: str


class DirectoryStockItem(BaseModel):
    symbol: str
    name: str
    market: MarketCode
    exchange: str
    sector: str
    sub_sector: str = ""
    default_cap_tier: CapTier
    index_group: str = ""
    is_scanned: bool = False
    price: Optional[float] = None
    change_1d_pct: Optional[float] = None
    stage_label: Optional[str] = None
    score: Optional[int] = None
    cap_tier: Optional[CapTier] = None


class DirectorySearchResponse(BaseModel):
    total_matching: int
    total_directory: int
    items: List[DirectoryStockItem]


class DirectoryStatsResponse(BaseModel):
    total: int
    by_market: Dict[str, int]
    scanned_count: int
    sources: List[str]


class SectorBatchScanResponse(BaseModel):
    sector_id: str
    newly_scanned: int
    total_scanned_in_sector: int
    total_directory_in_sector: int
    sector: Optional[SectorOverviewItem] = None


class MarketFlowRollup(BaseModel):
    market: MarketCode
    market_name: str
    currency_symbol: str
    broker_name: str
    today_net_flow: float
    today_net_flow_fmt: str
    net_flow_5d: float
    net_flow_5d_fmt: str
    net_flow_20d: float
    net_flow_20d_fmt: str
    top_inflow_sector: str
    top_outflow_sector: str
    market_summary: str


class SectorsResponse(BaseModel):
    markets: List[MarketFlowRollup]
    sectors: List[SectorOverviewItem]
    last_refreshed: Optional[str] = None


class AddTickerRequest(BaseModel):
    symbol: str
    market: Optional[MarketCode] = None
    allow_small_cap: bool = True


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


# --- User Accounts, Encrypted Customizations, Equity Buy/Sell Trades & Dev Analytics ---

TradeSide = Literal["BUY", "SELL"]
TradeStatus = Literal["OPEN", "PARTIAL", "CLOSED"]


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=24)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class UserCustomizations(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    default_market: str = "ALL"
    default_cap_tier: str = "LARGE_MID"
    default_setup_filter: str = "ALL"
    risk_pct: float = 1.0
    capital_jp: float = 3000000.0
    capital_us: float = 25000.0
    capital_in: float = 1000000.0
    watchlist: List[str] = Field(default_factory=list)
    custom_tickers: List[str] = Field(default_factory=list)
    stock_notes: Dict[str, str] = Field(default_factory=dict)


class UpdateCustomizationsRequest(BaseModel):
    theme: Optional[Literal["dark", "light"]] = None
    default_market: Optional[str] = None
    default_cap_tier: Optional[str] = None
    default_setup_filter: Optional[str] = None
    risk_pct: Optional[float] = Field(default=None, ge=0.1, le=20.0)
    capital_jp: Optional[float] = Field(default=None, gt=0)
    capital_us: Optional[float] = Field(default=None, gt=0)
    capital_in: Optional[float] = Field(default=None, gt=0)
    watchlist: Optional[List[str]] = None
    custom_tickers: Optional[List[str]] = None
    stock_notes: Optional[Dict[str, str]] = None


class UserProfileResponse(BaseModel):
    user_id: str
    username: str
    email: str
    created_at: str
    is_admin: bool = False
    storage_mode: str
    drive_connected: bool
    customizations: UserCustomizations


class VaultStatusResponse(BaseModel):
    storage_mode: str
    drive_connected: bool
    master_key_set: bool
    bridge_url_set: bool
    bridge_token_set: bool
    folder_name: Optional[str] = None
    message: str


class CreateTradeRequest(BaseModel):
    side: TradeSide
    symbol: str = Field(..., min_length=1, max_length=24)
    name: Optional[str] = ""
    market: MarketCode
    broker: Optional[str] = None
    quantity: int = Field(..., gt=0)
    price: float = Field(..., gt=0)
    stop_loss: Optional[float] = Field(default=None, gt=0)
    target_price: Optional[float] = Field(default=None, gt=0)
    fees: float = Field(default=0.0, ge=0.0)
    executed_at: Optional[str] = None
    linked_buy_id: Optional[str] = None
    setup_tag: Optional[str] = ""
    notes: Optional[str] = ""
    realized_pnl: Optional[float] = None


class UpdateTradeRequest(BaseModel):
    quantity: Optional[int] = Field(default=None, gt=0)
    price: Optional[float] = Field(default=None, gt=0)
    stop_loss: Optional[float] = Field(default=None, gt=0)
    target_price: Optional[float] = Field(default=None, gt=0)
    fees: Optional[float] = Field(default=None, ge=0.0)
    executed_at: Optional[str] = None
    status: Optional[TradeStatus] = None
    setup_tag: Optional[str] = None
    notes: Optional[str] = None
    realized_pnl: Optional[float] = None
    broker: Optional[str] = None


class TradeRecordView(BaseModel):
    trade_id: str
    side: TradeSide
    symbol: str
    name: str = ""
    market: MarketCode
    broker: str
    currency: str
    currency_symbol: str
    quantity: int
    remaining_quantity: int = 0
    price: float
    current_price: Optional[float] = None
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None
    fees: float = 0.0
    executed_at: str
    linked_buy_id: Optional[str] = None
    status: TradeStatus
    setup_tag: str = ""
    notes: str = ""
    realized_pnl: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    unrealized_pnl_pct: Optional[float] = None


class CurrencyPnLSummary(BaseModel):
    currency: str
    currency_symbol: str
    open_cost_basis: float
    open_market_value: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    open_positions: int
    closed_trades: int
    win_rate_pct: Optional[float] = None


class TradeListResponse(BaseModel):
    trades: List[TradeRecordView]
    summaries: List[CurrencyPnLSummary]
    total_trades: int
    open_positions: int
    closed_trades: int
    overall_win_rate_pct: Optional[float] = None


class AdminUserTradeAnalytics(BaseModel):
    user_id: str
    username: str
    email: str
    created_at: str
    is_admin: bool = False
    total_trades: int
    buy_count: int
    sell_count: int
    open_positions: int
    closed_trades: int
    win_rate_pct: Optional[float] = None
    top_symbols: List[str] = Field(default_factory=list)
    summaries: List[CurrencyPnLSummary] = Field(default_factory=list)
    trades: List[TradeRecordView] = Field(default_factory=list)


class AdminAnalyticsResponse(BaseModel):
    total_users: int
    active_traders: int
    total_trades: int
    open_positions: int
    closed_trades: int
    overall_win_rate_pct: Optional[float] = None
    storage_mode: str
    drive_connected: bool
    currency_totals: List[CurrencyPnLSummary]
    users: List[AdminUserTradeAnalytics]
    generated_at: str

