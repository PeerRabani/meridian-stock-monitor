"""Market configuration, Large/Mid/Small cap thresholds, and curated tri-market universe."""

from dataclasses import dataclass
from typing import Dict, List, Literal

MarketCode = Literal["US", "JP", "IN"]
CapTier = Literal["LARGE", "MID", "SMALL"]


@dataclass(frozen=True)
class MarketConfig:
    code: MarketCode
    name: str
    exchange: str
    currency: str
    currency_symbol: str
    broker_name: str
    broker_id: str
    benchmark_symbol: str
    benchmark_name: str
    timezone: str
    lot_size: int
    # Market cap thresholds in local currency
    mid_cap_min: float
    large_cap_min: float
    mid_cap_label: str
    large_cap_label: str
    small_cap_label: str
    small_cap_rule: str
    open_hour: int
    open_minute: int
    close_hour: int
    close_minute: int


MARKETS: Dict[MarketCode, MarketConfig] = {
    "US": MarketConfig(
        code="US",
        name="United States",
        exchange="NYSE / NASDAQ",
        currency="USD",
        currency_symbol="$",
        broker_name="moomoo",
        broker_id="moomoo",
        benchmark_symbol="^GSPC",
        benchmark_name="S&P 500",
        timezone="America/New_York",
        lot_size=1,
        mid_cap_min=2_000_000_000.0,       # $2B
        large_cap_min=10_000_000_000.0,    # $10B
        mid_cap_label="$2B – $10B",
        large_cap_label="≥ $10B",
        small_cap_label="< $2B",
        small_cap_rule="Small < $2B (Optional)",
        open_hour=9,
        open_minute=30,
        close_hour=16,
        close_minute=0,
    ),
    "JP": MarketConfig(
        code="JP",
        name="Japan",
        exchange="TSE",
        currency="JPY",
        currency_symbol="¥",
        broker_name="moomoo",
        broker_id="moomoo",
        benchmark_symbol="^N225",
        benchmark_name="Nikkei 225",
        timezone="Asia/Tokyo",
        lot_size=100,                      # TSE 100-share board lot (単元株)
        mid_cap_min=200_000_000_000.0,     # ¥200B
        large_cap_min=1_000_000_000_000.0, # ¥1T
        mid_cap_label="¥200B – ¥1T",
        large_cap_label="≥ ¥1T",
        small_cap_label="< ¥200B",
        small_cap_rule="Small < ¥200B (Optional)",
        open_hour=9,
        open_minute=0,
        close_hour=15,
        close_minute=30,
    ),
    "IN": MarketConfig(
        code="IN",
        name="India",
        exchange="NSE",
        currency="INR",
        currency_symbol="₹",
        broker_name="Zerodha Kite",
        broker_id="zerodha",
        benchmark_symbol="^NSEI",
        benchmark_name="Nifty 50",
        timezone="Asia/Kolkata",
        lot_size=1,
        mid_cap_min=150_000_000_000.0,     # ₹15,000 Cr
        large_cap_min=500_000_000_000.0,   # ₹50,000 Cr
        mid_cap_label="₹15k – ₹50k Cr",
        large_cap_label="≥ ₹50,000 Cr",
        small_cap_label="< ₹15,000 Cr",
        small_cap_rule="Small < ₹15k Cr (Optional)",
        open_hour=9,
        open_minute=15,
        close_hour=15,
        close_minute=30,
    ),
}


@dataclass(frozen=True)
class SeedTicker:
    symbol: str
    market: MarketCode
    name: str
    sector: str
    default_cap_tier: CapTier
    exchange: str = ""


NASDAQ_BENCHMARK_SYMBOL = "^IXIC"
NASDAQ_BENCHMARK_NAME = "NASDAQ"


# Curated high-liquidity universe across Large, Mid, and Optional Small Caps
# grouped into clean canonical sectors per market for sector flow analysis.
DEFAULT_UNIVERSE: List[SeedTicker] = [
    # --- UNITED STATES (moomoo · NASDAQ & NYSE) ---
    # Semiconductors & Hardware
    SeedTicker("NVDA", "US", "NVIDIA Corp.", "Semiconductors & Hardware", "LARGE", "NASDAQ"),
    SeedTicker("AVGO", "US", "Broadcom Inc.", "Semiconductors & Hardware", "LARGE", "NASDAQ"),
    SeedTicker("AMD", "US", "Advanced Micro Devices", "Semiconductors & Hardware", "LARGE", "NASDAQ"),
    SeedTicker("AAPL", "US", "Apple Inc.", "Semiconductors & Hardware", "LARGE", "NASDAQ"),
    SeedTicker("RMBS", "US", "Rambus Inc.", "Semiconductors & Hardware", "MID", "NASDAQ"),
    SeedTicker("ONTO", "US", "Onto Innovation", "Semiconductors & Hardware", "MID", "NYSE"),
    SeedTicker("LSCC", "US", "Lattice Semiconductor", "Semiconductors & Hardware", "MID", "NASDAQ"),
    SeedTicker("AOSL", "US", "Alpha & Omega Semi", "Semiconductors & Hardware", "SMALL", "NASDAQ"),
    SeedTicker("INDI", "US", "indie Semiconductor", "Semiconductors & Hardware", "SMALL", "NASDAQ"),
    # Software, Cloud & AI
    SeedTicker("MSFT", "US", "Microsoft Corp.", "Software, Cloud & AI", "LARGE", "NASDAQ"),
    SeedTicker("CRWD", "US", "CrowdStrike Holdings", "Software, Cloud & AI", "LARGE", "NASDAQ"),
    SeedTicker("PLTR", "US", "Palantir Technologies", "Software, Cloud & AI", "LARGE", "NASDAQ"),
    SeedTicker("EXLS", "US", "ExlService Holdings", "Software, Cloud & AI", "MID", "NASDAQ"),
    SeedTicker("SOUN", "US", "SoundHound AI", "Software, Cloud & AI", "SMALL", "NASDAQ"),
    SeedTicker("EVLV", "US", "Evolv Technologies", "Software, Cloud & AI", "SMALL", "NASDAQ"),
    SeedTicker("BBAI", "US", "BigBear.ai Holdings", "Software, Cloud & AI", "SMALL", "NYSE"),
    # Internet & Consumer
    SeedTicker("META", "US", "Meta Platforms", "Internet & Consumer", "LARGE", "NASDAQ"),
    SeedTicker("GOOGL", "US", "Alphabet Inc.", "Internet & Consumer", "LARGE", "NASDAQ"),
    SeedTicker("AMZN", "US", "Amazon.com Inc.", "Internet & Consumer", "LARGE", "NASDAQ"),
    SeedTicker("TSLA", "US", "Tesla Inc.", "Internet & Consumer", "LARGE", "NASDAQ"),
    SeedTicker("NFLX", "US", "Netflix Inc.", "Internet & Consumer", "LARGE", "NASDAQ"),
    SeedTicker("CROX", "US", "Crocs Inc.", "Internet & Consumer", "MID", "NASDAQ"),
    SeedTicker("DUOL", "US", "Duolingo Inc.", "Internet & Consumer", "MID", "NASDAQ"),
    # Healthcare & Biotech
    SeedTicker("LLY", "US", "Eli Lilly & Co.", "Healthcare & Biotech", "LARGE", "NYSE"),
    SeedTicker("HALO", "US", "Halozyme Therapeutics", "Healthcare & Biotech", "MID", "NASDAQ"),
    SeedTicker("CORT", "US", "Corcept Therapeutics", "Healthcare & Biotech", "MID", "NASDAQ"),
    # Financials
    SeedTicker("JPM", "US", "JPMorgan Chase", "Financials", "LARGE", "NYSE"),
    SeedTicker("GS", "US", "Goldman Sachs", "Financials", "LARGE", "NYSE"),
    # Industrials & Energy
    SeedTicker("CAT", "US", "Caterpillar Inc.", "Industrials & Energy", "LARGE", "NYSE"),
    SeedTicker("XOM", "US", "Exxon Mobil Corp.", "Industrials & Energy", "LARGE", "NYSE"),

    # --- JAPAN (TSE · moomoo) ---
    # Semiconductors & Equipment
    SeedTicker("8035.T", "JP", "Tokyo Electron", "Semiconductors & Equipment", "LARGE"),
    SeedTicker("6857.T", "JP", "Advantest Corp.", "Semiconductors & Equipment", "LARGE"),
    SeedTicker("7735.T", "JP", "SCREEN Holdings", "Semiconductors & Equipment", "MID"),
    SeedTicker("6920.T", "JP", "Lasertec Corp.", "Semiconductors & Equipment", "MID"),
    SeedTicker("6526.T", "JP", "Socionext Inc.", "Semiconductors & Equipment", "MID"),
    SeedTicker("6963.T", "JP", "Rohm Co. Ltd.", "Semiconductors & Equipment", "MID"),
    # Industrials, Defense & AI Infra
    SeedTicker("6501.T", "JP", "Hitachi Ltd.", "Industrials & Defense", "LARGE"),
    SeedTicker("7011.T", "JP", "Mitsubishi Heavy Ind.", "Industrials & Defense", "LARGE"),
    SeedTicker("5803.T", "JP", "Fujikura Ltd.", "Industrials & Defense", "LARGE"),
    SeedTicker("7012.T", "JP", "Kawasaki Heavy Ind.", "Industrials & Defense", "MID"),
    SeedTicker("6323.T", "JP", "Rorze Corp.", "Industrials & Defense", "MID"),
    # Automotive & Consumer Tech
    SeedTicker("7203.T", "JP", "Toyota Motor", "Automotive & Consumer", "LARGE"),
    SeedTicker("6758.T", "JP", "Sony Group", "Automotive & Consumer", "LARGE"),
    SeedTicker("4385.T", "JP", "Mercari Inc.", "Automotive & Consumer", "MID"),
    SeedTicker("5253.T", "JP", "Cover Corp.", "Automotive & Consumer", "SMALL"),
    # Software & AI Services
    SeedTicker("3697.T", "JP", "SHIFT Inc.", "Software & AI Services", "MID"),
    SeedTicker("4478.T", "JP", "freee K.K.", "Software & AI Services", "SMALL"),
    SeedTicker("4180.T", "JP", "Appier Group", "Software & AI Services", "SMALL"),
    SeedTicker("6027.T", "JP", "Bengoshi.com", "Software & AI Services", "SMALL"),
    SeedTicker("3993.T", "JP", "PKSHA Technology", "Software & AI Services", "SMALL"),
    # Financials & Trading Houses
    SeedTicker("8306.T", "JP", "Mitsubishi UFJ Fin.", "Financials & Trading", "LARGE"),
    SeedTicker("8316.T", "JP", "Sumitomo Mitsui Fin.", "Financials & Trading", "LARGE"),
    SeedTicker("8058.T", "JP", "Mitsubishi Corp.", "Financials & Trading", "LARGE"),
    # Materials & Chemicals
    SeedTicker("4063.T", "JP", "Shin-Etsu Chemical", "Materials & Chemicals", "LARGE"),
    SeedTicker("4188.T", "JP", "Mitsubishi Chemical", "Materials & Chemicals", "LARGE"),

    # --- INDIA (NSE · Zerodha Kite) ---
    # Banking & Financials
    SeedTicker("HDFCBANK.NS", "IN", "HDFC Bank", "Banking & Financials", "LARGE"),
    SeedTicker("ICICIBANK.NS", "IN", "ICICI Bank", "Banking & Financials", "LARGE"),
    SeedTicker("SBIN.NS", "IN", "State Bank of India", "Banking & Financials", "LARGE"),
    # IT & Digital Services
    SeedTicker("TCS.NS", "IN", "Tata Consultancy Svcs", "IT & Digital Services", "LARGE"),
    SeedTicker("INFY.NS", "IN", "Infosys Ltd.", "IT & Digital Services", "LARGE"),
    SeedTicker("PERSISTENT.NS", "IN", "Persistent Systems", "IT & Digital Services", "MID"),
    SeedTicker("COFORGE.NS", "IN", "Coforge Ltd.", "IT & Digital Services", "MID"),
    SeedTicker("KPITTECH.NS", "IN", "KPIT Technologies", "IT & Digital Services", "MID"),
    SeedTicker("TANLA.NS", "IN", "Tanla Platforms", "IT & Digital Services", "SMALL"),
    SeedTicker("MASTEK.NS", "IN", "Mastek Ltd.", "IT & Digital Services", "SMALL"),
    SeedTicker("HAPPSTMNDS.NS", "IN", "Happiest Minds Tech", "IT & Digital Services", "SMALL"),
    SeedTicker("LATENTVIEW.NS", "IN", "LatentView Analytics", "IT & Digital Services", "SMALL"),
    SeedTicker("ROUTE.NS", "IN", "Route Mobile", "IT & Digital Services", "SMALL"),
    # Defense, Infra & Electronics
    SeedTicker("HAL.NS", "IN", "Hindustan Aeronautics", "Defense & Infrastructure", "LARGE"),
    SeedTicker("BEL.NS", "IN", "Bharat Electronics", "Defense & Infrastructure", "LARGE"),
    SeedTicker("LT.NS", "IN", "Larsen & Toubro", "Defense & Infrastructure", "LARGE"),
    SeedTicker("DIXON.NS", "IN", "Dixon Technologies", "Defense & Infrastructure", "MID"),
    # Automotive & EV
    SeedTicker("M&M.NS", "IN", "Mahindra & Mahindra", "Automotive & EV", "LARGE"),
    SeedTicker("SONACOMS.NS", "IN", "Sona BLW Precision", "Automotive & EV", "MID"),
    SeedTicker("EXIDEIND.NS", "IN", "Exide Industries", "Automotive & EV", "MID"),
    # Pharma & Healthcare
    SeedTicker("SUNPHARMA.NS", "IN", "Sun Pharmaceutical", "Pharma & Healthcare", "LARGE"),
    SeedTicker("CIPLA.NS", "IN", "Cipla Ltd.", "Pharma & Healthcare", "LARGE"),
    # Energy, Telecom & Materials
    SeedTicker("RELIANCE.NS", "IN", "Reliance Industries", "Energy, Telecom & Retail", "LARGE"),
    SeedTicker("BHARTIARTL.NS", "IN", "Bharti Airtel", "Energy, Telecom & Retail", "LARGE"),
    SeedTicker("TRENT.NS", "IN", "Trent Ltd.", "Energy, Telecom & Retail", "LARGE"),
    SeedTicker("ASTRAL.NS", "IN", "Astral Ltd.", "Energy, Telecom & Retail", "MID"),
    SeedTicker("DEEPAKNTR.NS", "IN", "Deepak Nitrite", "Energy, Telecom & Retail", "MID"),
]


def classify_market_cap(market: MarketCode, market_cap: float | None) -> CapTier | None:
    """Classify a stock into LARGE, MID, or SMALL using market-specific gates."""
    if market_cap is None or market_cap <= 0:
        return None
    cfg = MARKETS[market]
    if market_cap >= cfg.large_cap_min:
        return "LARGE"
    if market_cap >= cfg.mid_cap_min:
        return "MID"
    return "SMALL"


def infer_market_from_symbol(symbol: str) -> MarketCode:
    s = symbol.strip().upper()
    if s.endswith(".T") or (s.isdigit() and len(s) == 4):
        return "JP"
    if s.endswith(".NS") or s.endswith(".BO"):
        return "IN"
    return "US"


def normalize_symbol(symbol: str, market: MarketCode | None = None) -> tuple[str, MarketCode]:
    """Normalize user input (e.g. '7203', 'RELIANCE', 'NVDA') to Yahoo Finance symbol + market."""
    raw = symbol.strip().upper()
    for prefix, forced_mkt in [("US.", "US"), ("JP.", "JP"), ("NSE:", "IN"), ("BSE:", "IN")]:
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
            market = forced_mkt
            break

    inferred = market or infer_market_from_symbol(raw)
    if inferred == "JP":
        code = raw.replace(".T", "")
        if len(code) == 5 and code.startswith("0") and code.isdigit():
            code = code[1:]
        return f"{code}.T", "JP"
    if inferred == "IN":
        if not raw.endswith(".NS") and not raw.endswith(".BO"):
            return f"{raw}.NS", "IN"
        return raw, "IN"
    return raw, "US"
