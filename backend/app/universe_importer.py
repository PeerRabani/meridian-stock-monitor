"""Public-domain stock directory importer for Japan (JPX/TSE), US (S&P 500 + NASDAQ Trader), and India (NSE Nifty 500 + EQUITY_L)."""

from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from .config import DEFAULT_UNIVERSE, CapTier, MarketCode

logger = logging.getLogger(__name__)

DATA_FILE = Path(__file__).resolve().parent / "data" / "public_universe.json.gz"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}

URL_US_SP500 = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
URL_US_NASDAQ = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
URL_US_OTHER = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
URL_IN_NIFTY500 = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
URL_IN_NSE_ALL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
URL_JP_JPX_XLSX = "https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xlsx"

# Canonical JPX 17-sector -> clean display sector
JP_SECTOR_MAP: Dict[str, str] = {
    "ELECTRIC APPLIANCES & PRECISION INSTRUMENTS": "Electric Appliances & Tech",
    "IT & SERVICES, OTHERS": "IT & Services",
    "AUTOMOBILES & TRANSPORTATION EQUIPMENT": "Autos & Transport Equip.",
    "MACHINERY": "Machinery & Industrials",
    "CONSTRUCTION & MATERIALS": "Machinery & Industrials",
    "TRANSPORTATION & LOGISTICS": "Machinery & Industrials",
    "BANKS": "Banks & Financials",
    "FINANCIALS (EX BANKS)": "Banks & Financials",
    "COMMERCIAL & WHOLESALE TRADE": "Trading & Retail",
    "RETAIL TRADE": "Trading & Retail",
    "RAW MATERIALS & CHEMICALS": "Chemicals & Materials",
    "STEEL & NONFERROUS METALS": "Chemicals & Materials",
    "PHARMACEUTICAL": "Pharma & Healthcare",
    "ENERGY RESOURCES": "Energy & Utilities",
    "ELECTRIC POWER & GAS": "Energy & Utilities",
    "FOODS": "Foods & Real Estate",
    "REAL ESTATE": "Foods & Real Estate",
}

# Canonical NSE Nifty 500 Industry -> clean display sector
IN_SECTOR_MAP: Dict[str, str] = {
    "Financial Services": "Financial Services",
    "Information Technology": "Information Technology",
    "Healthcare": "Healthcare & Pharma",
    "Capital Goods": "Capital Goods & Defense",
    "Construction": "Capital Goods & Defense",
    "Automobile and Auto Components": "Automobile & Auto Comp.",
    "Oil Gas & Consumable Fuels": "Oil, Gas & Power",
    "Power": "Oil, Gas & Power",
    "Fast Moving Consumer Goods": "FMCG & Consumer",
    "Consumer Durables": "FMCG & Consumer",
    "Consumer Services": "FMCG & Consumer",
    "Textiles": "FMCG & Consumer",
    "Chemicals": "Chemicals & Materials",
    "Metals & Mining": "Chemicals & Materials",
    "Construction Materials": "Chemicals & Materials",
    "Telecommunication": "Telecom & Media",
    "Media Entertainment & Publication": "Telecom & Media",
    "Realty": "Realty & Services",
    "Services": "Realty & Services",
    "Diversified": "Realty & Services",
}

# Map curated seed sectors to the unified canonical sector taxonomy
SEED_SECTOR_REMAP: Dict[tuple[MarketCode, str], str] = {
    ("US", "Semiconductors & Hardware"): "Information Technology",
    ("US", "Software, Cloud & AI"): "Information Technology",
    ("US", "Internet & Consumer"): "Communication Services",
    ("US", "Healthcare & Biotech"): "Health Care",
    ("US", "Financials"): "Financials",
    ("US", "Industrials & Energy"): "Industrials",
    ("JP", "Semiconductors & Equipment"): "Electric Appliances & Tech",
    ("JP", "Industrials & Defense"): "Machinery & Industrials",
    ("JP", "Automotive & Consumer"): "Autos & Transport Equip.",
    ("JP", "Software & AI Services"): "IT & Services",
    ("JP", "Financials & Trading"): "Banks & Financials",
    ("JP", "Materials & Chemicals"): "Chemicals & Materials",
    ("IN", "Banking & Financials"): "Financial Services",
    ("IN", "IT & Digital Services"): "Information Technology",
    ("IN", "Defense & Infrastructure"): "Capital Goods & Defense",
    ("IN", "Automotive & EV"): "Automobile & Auto Comp.",
    ("IN", "Pharma & Healthcare"): "Healthcare & Pharma",
    ("IN", "Energy, Telecom & Retail"): "Oil, Gas & Power",
}


def _parse_jpx_xlsx(content: bytes) -> List[Dict[str, Any]]:
    """Parse official JPX TSE listed companies XLSX using Python stdlib only."""
    z = zipfile.ZipFile(io.BytesIO(content))
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared: List[str] = []
    if "xl/sharedStrings.xml" in z.namelist():
        root_ss = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root_ss.findall("s:si", ns):
            shared.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))

    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    out: List[Dict[str, Any]] = []
    first = True
    for row in sheet.findall(".//s:sheetData/s:row", ns):
        vals: List[str] = []
        for cell in row.findall("s:c", ns):
            t = cell.attrib.get("t")
            v = cell.find("s:v", ns)
            val = v.text if v is not None else ""
            if t == "s" and val.isdigit():
                val = shared[int(val)]
            vals.append(val.strip())
        if first:
            first = False
            continue
        if len(vals) < 10:
            continue
        code, name, section, _s33c, s33_name, _s17c, s17_name, _szc, sz_name = vals[1:10]
        # Domestic equities only (Prime, Standard, Growth); skip ETFs, REITs, PRO Market
        if "Domestic" not in section:
            continue
        if not re.match(r"^[0-9A-Z]{4}$", code):
            continue

        canonical_sector = JP_SECTOR_MAP.get(s17_name.upper(), "IT & Services")
        if "Core30" in sz_name or "Large70" in sz_name:
            cap_tier: CapTier = "LARGE"
            priority = 1
        elif "Mid400" in sz_name:
            cap_tier = "MID"
            priority = 2
        else:
            cap_tier = "SMALL"
            priority = 3 if "Prime" in section else 4

        exch_label = "TSE Prime" if "Prime" in section else ("TSE Growth" if "Growth" in section else "TSE Standard")
        out.append(
            {
                "symbol": f"{code}.T",
                "market": "JP",
                "name": name.title() if name.isupper() else name,
                "exchange": exch_label,
                "sector": canonical_sector,
                "sub_sector": s33_name or s17_name,
                "default_cap_tier": cap_tier,
                "index_group": sz_name if sz_name != "-" else exch_label,
                "priority": priority,
            }
        )
    return out


def _clean_us_common_stock(name: str, sym: str) -> bool:
    """Filter out warrants, rights, units, preferreds, and test symbols from NASDAQ Trader feeds."""
    if not sym or not re.match(r"^[A-Z]{1,5}$", sym):
        return False
    low = name.lower()
    skip_tokens = [
        "warrant", "preferred", "depositary", "etf", "fund", "trust", "notes due",
        "debenture", "right", "unit", "acquisition corp", "spac", "bond", "series ",
    ]
    return not any(tok in low for tok in skip_tokens)


async def fetch_public_directories() -> Dict[str, Any]:
    """Fetch official public-domain stock directories for Japan, US (NYSE/NASDAQ), and India (NSE)."""
    records: Dict[str, Dict[str, Any]] = {}
    sources: Dict[str, int] = {}

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=20.0) as client:
        # 1. US S&P 500 (official GICS sectors + Exchange)
        try:
            r = await client.get(URL_US_SP500)
            if r.status_code == 200:
                sp_rows = list(csv.DictReader(io.StringIO(r.text)))
                cnt = 0
                for row in sp_rows:
                    raw_sym = (row.get("Symbol") or "").strip().upper().replace(".", "-")
                    if not raw_sym:
                        continue
                    ex_raw = (row.get("Exchange") or "").upper()
                    exch = "NASDAQ" if "NAS" in ex_raw else "NYSE"
                    records[raw_sym] = {
                        "symbol": raw_sym,
                        "market": "US",
                        "name": (row.get("Security") or raw_sym).strip(),
                        "exchange": exch,
                        "sector": (row.get("GICS Sector") or "Information Technology").strip(),
                        "sub_sector": (row.get("GICS Sub-Industry") or "").strip(),
                        "default_cap_tier": "LARGE",
                        "index_group": "S&P 500",
                        "priority": 1,
                    }
                    cnt += 1
                sources["US S&P 500"] = cnt
        except Exception as exc:
            logger.warning("US S&P 500 import warning: %s", exc)

        # 2. US NASDAQ Trader (ALL NASDAQ + NYSE listed common equities)
        nasdaq_cnt = 0
        try:
            r = await client.get(URL_US_NASDAQ)
            if r.status_code == 200:
                for line in r.text.splitlines()[1:]:
                    parts = line.split("|")
                    if len(parts) < 7:
                        continue
                    sym, sec_name, _mkt_cat, test_issue, _fin, _lot, etf = parts[:7]
                    sym = sym.strip().upper()
                    if test_issue == "Y" or etf == "Y" or not _clean_us_common_stock(sec_name, sym):
                        continue
                    if sym in records:
                        records[sym]["exchange"] = "NASDAQ"
                        continue
                    clean_name = sec_name.split(" - ")[0].strip()
                    records[sym] = {
                        "symbol": sym,
                        "market": "US",
                        "name": clean_name[:60],
                        "exchange": "NASDAQ",
                        "sector": "NASDAQ Listed",
                        "sub_sector": "Common Stock",
                        "default_cap_tier": "SMALL",
                        "index_group": "NASDAQ",
                        "priority": 4,
                    }
                    nasdaq_cnt += 1
                sources["US NASDAQ Directory"] = nasdaq_cnt
        except Exception as exc:
            logger.warning("US NASDAQ directory import warning: %s", exc)

        nyse_cnt = 0
        try:
            r = await client.get(URL_US_OTHER)
            if r.status_code == 200:
                for line in r.text.splitlines()[1:]:
                    parts = line.split("|")
                    if len(parts) < 7:
                        continue
                    sym, sec_name, ex_code, _cqs, etf, _lot, test_issue = parts[:7]
                    sym = sym.strip().upper()
                    if test_issue == "Y" or etf == "Y" or ex_code not in ("N", "A", "P"):
                        continue
                    if not _clean_us_common_stock(sec_name, sym):
                        continue
                    if sym in records:
                        continue
                    clean_name = sec_name.split(" - ")[0].strip()
                    records[sym] = {
                        "symbol": sym,
                        "market": "US",
                        "name": clean_name[:60],
                        "exchange": "NYSE",
                        "sector": "NYSE Listed",
                        "sub_sector": "Common Stock",
                        "default_cap_tier": "SMALL",
                        "index_group": "NYSE",
                        "priority": 4,
                    }
                    nyse_cnt += 1
                sources["US NYSE Directory"] = nyse_cnt
        except Exception as exc:
            logger.warning("US NYSE directory import warning: %s", exc)

        # 3. India NSE Nifty 500 (ALL 500 Large/Mid/Small Cap NSE stocks with exact Industry)
        try:
            r = await client.get(URL_IN_NIFTY500)
            if r.status_code == 200:
                in_rows = list(csv.DictReader(io.StringIO(r.text)))
                cnt = 0
                for idx, row in enumerate(in_rows):
                    sym_code = (row.get("Symbol") or "").strip().upper()
                    if not sym_code:
                        continue
                    yf_sym = f"{sym_code}.NS"
                    raw_ind = (row.get("Industry") or "Services").strip()
                    canonical = IN_SECTOR_MAP.get(raw_ind, "Realty & Services")
                    # Nifty 500 covers Large + Mid + Small
                    records[yf_sym] = {
                        "symbol": yf_sym,
                        "market": "IN",
                        "name": (row.get("Company Name") or sym_code).strip(),
                        "exchange": "NSE",
                        "sector": canonical,
                        "sub_sector": raw_ind,
                        "default_cap_tier": "MID",
                        "index_group": "Nifty 500",
                        "priority": 2,
                    }
                    cnt += 1
                sources["India Nifty 500"] = cnt
        except Exception as exc:
            logger.warning("India Nifty 500 import warning: %s", exc)

        # 4. India Full NSE Equity Directory (EQUITY_L.csv)
        try:
            r = await client.get(URL_IN_NSE_ALL)
            if r.status_code == 200:
                all_in_rows = list(csv.DictReader(io.StringIO(r.text)))
                extra_in = 0
                for row in all_in_rows:
                    sym_code = (row.get("SYMBOL") or "").strip().upper()
                    series = (row.get(" SERIES") or row.get("SERIES") or "").strip().upper()
                    if not sym_code or series != "EQ":
                        continue
                    yf_sym = f"{sym_code}.NS"
                    if yf_sym in records:
                        continue
                    name = (row.get("NAME OF COMPANY") or sym_code).strip()
                    records[yf_sym] = {
                        "symbol": yf_sym,
                        "market": "IN",
                        "name": name,
                        "exchange": "NSE",
                        "sector": "NSE Listed (Other)",
                        "sub_sector": "Equity",
                        "default_cap_tier": "SMALL",
                        "index_group": "NSE Mainboard",
                        "priority": 4,
                    }
                    extra_in += 1
                sources["India NSE Full List"] = extra_in
        except Exception as exc:
            logger.warning("India NSE full directory import warning: %s", exc)

        # 5. Japan JPX Official TSE Directory (ALL Prime/Standard/Growth equities with 33/17 sectors & TOPIX size)
        try:
            r = await client.get(URL_JP_JPX_XLSX)
            if r.status_code == 200:
                jp_items = _parse_jpx_xlsx(r.content)
                for item in jp_items:
                    records[item["symbol"]] = item
                sources["Japan JPX TSE Official"] = len(jp_items)
        except Exception as exc:
            logger.warning("Japan JPX directory import warning: %s", exc)

    # Overlay our curated seed leaders so priority=0 and canonical sectors stay accurate
    for s in DEFAULT_UNIVERSE:
        remapped_sector = SEED_SECTOR_REMAP.get((s.market, s.sector), s.sector)
        existing = records.get(s.symbol)
        if existing:
            existing["priority"] = 0
            # Keep official S&P500 / JPX / Nifty500 sector when already categorized cleanly
            if existing["sector"] in ("NASDAQ Listed", "NYSE Listed", "NSE Listed (Other)"):
                existing["sector"] = remapped_sector
            if s.exchange:
                existing["exchange"] = s.exchange
            existing["default_cap_tier"] = s.default_cap_tier
        else:
            records[s.symbol] = {
                "symbol": s.symbol,
                "market": s.market,
                "name": s.name,
                "exchange": s.exchange or ("TSE Prime" if s.market == "JP" else ("NSE" if s.market == "IN" else "NASDAQ")),
                "sector": remapped_sector,
                "sub_sector": s.sector,
                "default_cap_tier": s.default_cap_tier,
                "index_group": "Curated Leader",
                "priority": 0,
            }

    all_list = sorted(records.values(), key=lambda x: (x["market"], x["priority"], x["symbol"]))
    payload = {
        "sources": sources,
        "total": len(all_list),
        "stocks": all_list,
    }
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(DATA_FILE, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, separators=(",", ":"))
    return payload


def load_bundled_directory() -> List[Dict[str, Any]]:
    """Load the pre-imported public-domain stock directory from gzipped seed file."""
    if not DATA_FILE.is_file():
        return []
    with gzip.open(DATA_FILE, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("stocks", [])


def select_default_scan_universe(directory: List[Dict[str, Any]], per_sector_limit: int = 5) -> List[Dict[str, Any]]:
    """Pick all priority-0 leaders plus top stocks from EVERY official sector so all 31 sectors have live flows immediately."""
    picked: Dict[str, Dict[str, Any]] = {}
    sector_counts: Dict[tuple[str, str], int] = {}

    # 1. Include all curated priority-0 stocks first (ensures Large, Mid, and Small Cap balance)
    for item in directory:
        if item.get("priority", 9) == 0:
            picked[item["symbol"]] = item
            key = (item["market"], item["sector"])
            sector_counts[key] = sector_counts.get(key, 0) + 1

    # 2. Ensure EVERY real sector (excluding generic uncategorized buckets) has at least `per_sector_limit` live stocks
    skip_generic = {"NASDAQ Listed", "NYSE Listed", "NSE Listed (Other)"}
    for item in directory:
        if item["symbol"] in picked:
            continue
        sec = item["sector"]
        if sec in skip_generic:
            continue
        key = (item["market"], sec)
        if sector_counts.get(key, 0) < per_sector_limit:
            picked[item["symbol"]] = item
            sector_counts[key] = sector_counts.get(key, 0) + 1

    return list(picked.values())
