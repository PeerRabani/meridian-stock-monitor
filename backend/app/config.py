"""Market configuration, large/mid-cap exclusion gates, and curated universe."""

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
        small_cap_rule="Excludes < $2B",
        open_hour=9,
        open_minute=30,
        close_hour=16,
        close_minute=0,
    ),
    "JP": MarketConfig(
        code="JP",
        name="Japan",
        exchange="TSE Prime",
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
        small_cap_rule="Excludes < ¥200B",
        open_hour=9,
        open_minute=0,
        close_hour=15,
        close_minute=30,                   # TSE extended close to 15:30 JST (Nov 2024+)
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
        small_cap_rule="Excludes < ₹15,000 Cr",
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
    default_cap_tier: Literal["LARGE", "MID"]


# Curated high-liquidity Large-Cap & Mid-Cap leaders (strictly zero small-caps).
# Actual cap tier is verified dynamically against live market cap from Yahoo Finance.
DEFAULT_UNIVERSE: List[SeedTicker] = [
    # --- UNITED STATES (moomoo) ---
    SeedTicker("NVDA", "US", "NVIDIA Corp.", "Semiconductors", "LARGE"),
    SeedTicker("MSFT", "US", "Microsoft Corp.", "Software", "LARGE"),
    SeedTicker("AAPL", "US", "Apple Inc.", "Technology", "LARGE"),
    SeedTicker("META", "US", "Meta Platforms", "Internet", "LARGE"),
    SeedTicker("AVGO", "US", "Broadcom Inc.", "Semiconductors", "LARGE"),
    SeedTicker("AMD", "US", "Advanced Micro Devices", "Semiconductors", "LARGE"),
    SeedTicker("JPM", "US", "JPMorgan Chase", "Financials", "LARGE"),
    SeedTicker("LLY", "US", "Eli Lilly & Co.", "Healthcare", "LARGE"),
    SeedTicker("CAT", "US", "Caterpillar Inc.", "Industrials", "LARGE"),
    SeedTicker("CRWD", "US", "CrowdStrike Holdings", "Cybersecurity", "LARGE"),
    SeedTicker("RMBS", "US", "Rambus Inc.", "Semiconductors", "MID"),
    SeedTicker("ONTO", "US", "Onto Innovation", "Semi Equipment", "MID"),
    SeedTicker("HALO", "US", "Halozyme Therapeutics", "Biotech", "MID"),
    SeedTicker("EXLS", "US", "ExlService Holdings", "IT Services", "MID"),
    SeedTicker("CROX", "US", "Crocs Inc.", "Consumer", "MID"),
    SeedTicker("LSCC", "US", "Lattice Semiconductor", "Semiconductors", "MID"),
    SeedTicker("DUOL", "US", "Duolingo Inc.", "Consumer Tech", "MID"),
    SeedTicker("CORT", "US", "Corcept Therapeutics", "Biotech", "MID"),

    # --- JAPAN (TSE Prime · moomoo) ---
    SeedTicker("7203.T", "JP", "Toyota Motor", "Automotive", "LARGE"),
    SeedTicker("6758.T", "JP", "Sony Group", "Consumer Tech", "LARGE"),
    SeedTicker("8035.T", "JP", "Tokyo Electron", "Semi Equipment", "LARGE"),
    SeedTicker("6857.T", "JP", "Advantest Corp.", "Semi Testing", "LARGE"),
    SeedTicker("6501.T", "JP", "Hitachi Ltd.", "Industrials", "LARGE"),
    SeedTicker("7011.T", "JP", "Mitsubishi Heavy Ind.", "Defense & Aero", "LARGE"),
    SeedTicker("8306.T", "JP", "Mitsubishi UFJ Fin.", "Financials", "LARGE"),
    SeedTicker("8058.T", "JP", "Mitsubishi Corp.", "Trading House", "LARGE"),
    SeedTicker("4063.T", "JP", "Shin-Etsu Chemical", "Materials", "LARGE"),
    SeedTicker("5803.T", "JP", "Fujikura Ltd.", "AI Infrastructure", "LARGE"),
    SeedTicker("7735.T", "JP", "SCREEN Holdings", "Semi Equipment", "MID"),
    SeedTicker("6920.T", "JP", "Lasertec Corp.", "Semi Inspection", "MID"),
    SeedTicker("7012.T", "JP", "Kawasaki Heavy Ind.", "Industrials", "MID"),
    SeedTicker("6323.T", "JP", "Rorze Corp.", "Automation", "MID"),
    SeedTicker("3697.T", "JP", "SHIFT Inc.", "Software QA", "MID"),
    SeedTicker("6526.T", "JP", "Socionext Inc.", "Semiconductors", "MID"),
    SeedTicker("4385.T", "JP", "Mercari Inc.", "E-Commerce", "MID"),
    SeedTicker("6963.T", "JP", "Rohm Co. Ltd.", "Power Semis", "MID"),

    # --- INDIA (NSE · Zerodha Kite) ---
    SeedTicker("RELIANCE.NS", "IN", "Reliance Industries", "Conglomerate", "LARGE"),
    SeedTicker("HDFCBANK.NS", "IN", "HDFC Bank", "Banking", "LARGE"),
    SeedTicker("ICICIBANK.NS", "IN", "ICICI Bank", "Banking", "LARGE"),
    SeedTicker("TCS.NS", "IN", "Tata Consultancy Svcs", "IT Services", "LARGE"),
    SeedTicker("INFY.NS", "IN", "Infosys Ltd.", "IT Services", "LARGE"),
    SeedTicker("BHARTIARTL.NS", "IN", "Bharti Airtel", "Telecom", "LARGE"),
    SeedTicker("LT.NS", "IN", "Larsen & Toubro", "Infrastructure", "LARGE"),
    SeedTicker("SUNPHARMA.NS", "IN", "Sun Pharmaceutical", "Pharma", "LARGE"),
    SeedTicker("M&M.NS", "IN", "Mahindra & Mahindra", "Automotive", "LARGE"),
    SeedTicker("HAL.NS", "IN", "Hindustan Aeronautics", "Defense & Aero", "LARGE"),
    SeedTicker("BEL.NS", "IN", "Bharat Electronics", "Defense Tech", "LARGE"),
    SeedTicker("TRENT.NS", "IN", "Trent Ltd.", "Retail", "LARGE"),
    SeedTicker("PERSISTENT.NS", "IN", "Persistent Systems", "IT Services", "MID"),
    SeedTicker("COFORGE.NS", "IN", "Coforge Ltd.", "IT Services", "MID"),
    SeedTicker("DIXON.NS", "IN", "Dixon Technologies", "Electronics Mfg", "MID"),
    SeedTicker("KPITTECH.NS", "IN", "KPIT Technologies", "Auto Software", "MID"),
    SeedTicker("ASTRAL.NS", "IN", "Astral Ltd.", "Building Materials", "MID"),
    SeedTicker("SONACOMS.NS", "IN", "Sona BLW Precision", "EV Components", "MID"),
    SeedTicker("EXIDEIND.NS", "IN", "Exide Industries", "Energy Storage", "MID"),
    SeedTicker("DEEPAKNTR.NS", "IN", "Deepak Nitrite", "Specialty Chem", "MID"),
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
    # Strip broker prefixes if user pasted from moomoo or Zerodha
    for prefix, forced_mkt in [("US.", "US"), ("JP.", "JP"), ("NSE:", "IN"), ("BSE:", "IN")]:
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
            market = forced_mkt
            break

    inferred = market or infer_market_from_symbol(raw)
    if inferred == "JP":
        # Strip leading zero from moomoo 5-digit JP codes like JP.07203
        code = raw.replace(".T", "")
        if len(code) == 5 and code.startswith("0") and code.isdigit():
            code = code[1:]
        return f"{code}.T", "JP"
    if inferred == "IN":
        if not raw.endswith(".NS") and not raw.endswith(".BO"):
            return f"{raw}.NS", "IN"
        return raw, "IN"
    return raw, "US"
