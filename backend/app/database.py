"""SQLite storage for watchlists, custom tickers, cached scans, and broker settings."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import MarketCode
from .models import BrokerConfigPayload

DB_PATH = Path(os.getenv("MERIDIAN_DB_PATH", str(Path(__file__).resolve().parent.parent / "meridian.db")))


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY,
                notes TEXT DEFAULT '',
                alert_price REAL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS custom_tickers (
                symbol TEXT PRIMARY KEY,
                market TEXT NOT NULL,
                name TEXT NOT NULL,
                sector TEXT DEFAULT 'Custom',
                added_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS fundamentals_cache (
                symbol TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                fetched_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scan_cache (
                symbol TEXT PRIMARY KEY,
                market TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                candles_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sector_cache (
                id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )


def get_watchlist_map() -> Dict[str, Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT symbol, notes, alert_price, updated_at FROM watchlist").fetchall()
    return {
        row["symbol"]: {
            "notes": row["notes"] or "",
            "alert_price": row["alert_price"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    }


def upsert_watchlist(
    symbol: str,
    in_watchlist: bool,
    notes: Optional[str] = None,
    alert_price: Optional[float] = None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        if not in_watchlist:
            conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))
            return
        existing = conn.execute(
            "SELECT notes, alert_price FROM watchlist WHERE symbol = ?", (symbol,)
        ).fetchone()
        final_notes = notes if notes is not None else (existing["notes"] if existing else "")
        final_alert = alert_price if alert_price is not None else (existing["alert_price"] if existing else None)
        conn.execute(
            """
            INSERT INTO watchlist (symbol, notes, alert_price, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                notes = excluded.notes,
                alert_price = excluded.alert_price,
                updated_at = excluded.updated_at
            """,
            (symbol, final_notes, final_alert, now),
        )


def list_custom_tickers() -> List[Dict[str, str]]:
    with _connect() as conn:
        rows = conn.execute("SELECT symbol, market, name, sector FROM custom_tickers").fetchall()
    return [dict(r) for r in rows]


def add_custom_ticker(symbol: str, market: MarketCode, name: str, sector: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO custom_tickers (symbol, market, name, sector, added_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (symbol, market, name, sector, now),
        )


def remove_custom_ticker(symbol: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM custom_tickers WHERE symbol = ?", (symbol,))
        conn.execute("DELETE FROM scan_cache WHERE symbol = ?", (symbol,))
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))


def get_cached_fundamentals(symbol: str, max_age_hours: int = 6) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT payload, fetched_at FROM fundamentals_cache WHERE symbol = ?", (symbol,)
        ).fetchone()
    if not row:
        return None
    fetched = datetime.fromisoformat(row["fetched_at"])
    age_hours = (datetime.now(timezone.utc) - fetched).total_seconds() / 3600.0
    if age_hours > max_age_hours:
        return None
    return json.loads(row["payload"])


def save_cached_fundamentals(symbol: str, payload: Dict[str, Any]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO fundamentals_cache (symbol, payload, fetched_at)
            VALUES (?, ?, ?)
            """,
            (symbol, json.dumps(payload), now),
        )


def save_scan_entry(symbol: str, market: MarketCode, analysis_dict: Dict[str, Any], candles: List[Dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO scan_cache (symbol, market, analysis_json, candles_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (symbol, market, json.dumps(analysis_dict), json.dumps(candles), now),
        )


def load_all_scan_entries() -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT analysis_json FROM scan_cache").fetchall()
    return [json.loads(r["analysis_json"]) for r in rows]


def load_scan_detail(symbol: str) -> Optional[tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT analysis_json, candles_json FROM scan_cache WHERE symbol = ?", (symbol,)
        ).fetchone()
    if not row:
        return None
    return json.loads(row["analysis_json"]), json.loads(row["candles_json"])


def save_sector_snapshot(payload_dict: Dict[str, Any]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sector_cache (id, payload, updated_at) VALUES ('latest', ?, ?)",
            (json.dumps(payload_dict), now),
        )


def load_sector_snapshot() -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        row = conn.execute("SELECT payload FROM sector_cache WHERE id = 'latest'").fetchone()
    if not row:
        return None
    return json.loads(row["payload"])


def get_broker_config() -> BrokerConfigPayload:
    with _connect() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'broker_config'").fetchone()
    if not row:
        return BrokerConfigPayload()
    return BrokerConfigPayload(**json.loads(row["value"]))


def save_broker_config(cfg: BrokerConfigPayload) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('broker_config', ?)",
            (cfg.model_dump_json(),),
        )
