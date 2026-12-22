"""Encrypted user vault backed by a private Google Apps Script Google Drive bridge.

Security guarantees:
- All user credentials, customizations, and Buy/Sell trade records are encrypted
  inside Python using AES-256-GCM with per-scope HKDF-SHA256 derived keys BEFORE
  leaving the server.
- Google Apps Script only receives and stores opaque .enc ciphertext envelopes in
  a private Google Drive folder (never plaintext).
- Passwords are hashed with memory-hard scrypt (unique 16-byte salt per user) and
  verified in constant time.
- No secrets, keys, or user data are ever stored in Git or in the frontend bundle.
- Falls back cleanly to a local encrypted folder under /tmp when Google Drive env
  vars are not yet configured, and surfaces live vault status to the UI.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

logger = logging.getLogger(__name__)

USERS_INDEX_FILE = "users_index.enc"
SESSION_COOKIE_NAME = "meridian_session"
SESSION_TTL_DAYS = 14

USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,23}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class VaultError(Exception):
    """Raised when vault encryption, authentication, or Drive sync fails."""


class AuthError(Exception):
    """Raised on invalid credentials or session tokens."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


# ---------------------------------------------------------------------------
# Password hashing (scrypt, built into Python 3.12 OpenSSL)
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_b64, dk_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Compact HS256 JWT (stdlib only)
# ---------------------------------------------------------------------------

def create_session_token(user_id: str, username: str, secret_key: bytes, ttl_days: int = SESSION_TTL_DAYS) -> str:
    now = int(datetime.now(timezone.utc).timestamp())
    exp = int((datetime.now(timezone.utc) + timedelta(days=ttl_days)).timestamp())
    header = _b64u_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64u_encode(
        json.dumps({"sub": user_id, "usr": username, "iat": now, "exp": exp}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64u_encode(hmac.new(secret_key, signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def verify_session_token(token: str, secret_key: bytes) -> Optional[Dict[str, Any]]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64u_encode(hmac.new(secret_key, signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None
        payload = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
        now = int(datetime.now(timezone.utc).timestamp())
        if int(payload.get("exp", 0)) < now:
            return None
        return payload
    except Exception:
        return None


# ---------------------------------------------------------------------------
# AES-256-GCM + HKDF-SHA256 Envelope Encryption
# ---------------------------------------------------------------------------

def _derive_key(master_key: bytes, scope: str) -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"meridian-encrypted-vault-v1",
        info=scope.encode("utf-8"),
    )
    return hkdf.derive(master_key)


def encrypt_json_envelope(data: Any, master_key: bytes, scope: str) -> str:
    key = _derive_key(master_key, scope)
    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(12)
    plaintext = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, scope.encode("utf-8"))
    envelope = {
        "v": 1,
        "alg": "AES-256-GCM",
        "kdf": "HKDF-SHA256",
        "scope": scope,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "updated_at": _utc_now_iso(),
    }
    return json.dumps(envelope, separators=(",", ":"))


def decrypt_json_envelope(raw_envelope: str, master_key: bytes, expected_scope: str) -> Any:
    try:
        envelope = json.loads(raw_envelope)
        if envelope.get("v") != 1 or envelope.get("alg") != "AES-256-GCM":
            raise VaultError("Unsupported encrypted envelope format.")
        scope = str(envelope.get("scope", ""))
        if scope != expected_scope:
            raise VaultError("Encrypted vault scope mismatch.")
        key = _derive_key(master_key, scope)
        aesgcm = AESGCM(key)
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ciphertext"])
        plaintext = aesgcm.decrypt(nonce, ciphertext, scope.encode("utf-8"))
        return json.loads(plaintext.decode("utf-8"))
    except InvalidTag as exc:
        raise VaultError("Failed to decrypt vault file (invalid key or tampered data).") from exc
    except VaultError:
        raise
    except Exception as exc:
        raise VaultError(f"Corrupt encrypted vault file: {exc}") from exc


# ---------------------------------------------------------------------------
# Encrypted Vault Store (Google Apps Script Drive Bridge + Local Encrypted Fallback)
# ---------------------------------------------------------------------------

class EncryptedVaultStore:
    """Manages encrypted .enc files in Google Drive (via private Apps Script bridge)
    with a transparent in-memory cache and local /tmp encrypted fallback when Drive
    env vars are not yet configured."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._cache: Dict[str, Any] = {}
        self._ephemeral_key: Optional[bytes] = None

    @property
    def bridge_url(self) -> str:
        return os.getenv("GDRIVE_BRIDGE_URL", "").strip()

    @property
    def bridge_token(self) -> str:
        return os.getenv("GDRIVE_BRIDGE_TOKEN", "").strip()

    @property
    def has_master_key(self) -> bool:
        return bool(os.getenv("MERIDIAN_MASTER_KEY", "").strip())

    @property
    def drive_configured(self) -> bool:
        return bool(self.bridge_url and self.bridge_token and self.has_master_key)

    @property
    def storage_mode(self) -> str:
        return "google_drive_encrypted" if self.drive_configured else "local_ephemeral_encrypted"

    def _get_master_key(self) -> bytes:
        raw = os.getenv("MERIDIAN_MASTER_KEY", "").strip()
        if raw:
            return hashlib.sha256(raw.encode("utf-8")).digest()
        # Local dev / pre-setup fallback: persist an auto-generated key ONLY in /tmp
        # (never inside the repository) so restarts during local dev keep working.
        if self._ephemeral_key is None:
            key_path = self._local_dir() / ".dev_local.key"
            if key_path.exists():
                self._ephemeral_key = bytes.fromhex(key_path.read_text(encoding="utf-8").strip())
            else:
                self._ephemeral_key = secrets.token_bytes(32)
                key_path.write_text(self._ephemeral_key.hex(), encoding="utf-8")
                try:
                    os.chmod(key_path, 0o600)
                except OSError:
                    pass
        return self._ephemeral_key

    def get_jwt_secret(self) -> bytes:
        raw = os.getenv("MERIDIAN_JWT_SECRET", "").strip()
        if raw:
            return hashlib.sha256(raw.encode("utf-8")).digest()
        return _derive_key(self._get_master_key(), "meridian:jwt-signing-key")

    def _local_dir(self) -> Path:
        base = Path(os.getenv("MERIDIAN_LOCAL_VAULT_DIR", "/tmp/meridian_vault"))
        base.mkdir(parents=True, exist_ok=True)
        return base

    async def _bridge_call(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        req_body = {"token": self.bridge_token, **payload}
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
                resp = await client.post(
                    self.bridge_url,
                    json=req_body,
                    headers={"Content-Type": "application/json"},
                )
            if resp.status_code != 200:
                raise VaultError(f"Google Drive bridge returned HTTP {resp.status_code}.")
            data = resp.json()
        except VaultError:
            raise
        except Exception as exc:
            raise VaultError(f"Google Drive bridge request failed: {exc}") from exc

        if not data.get("ok"):
            raise VaultError(data.get("error") or "Google Drive bridge rejected the request.")
        return data

    async def ping_drive(self) -> Dict[str, Any]:
        if not self.drive_configured:
            return {
                "storage_mode": self.storage_mode,
                "drive_connected": False,
                "master_key_set": self.has_master_key,
                "bridge_url_set": bool(self.bridge_url),
                "bridge_token_set": bool(self.bridge_token),
                "message": "Using encrypted local fallback (/tmp). Set MERIDIAN_MASTER_KEY, GDRIVE_BRIDGE_URL, and GDRIVE_BRIDGE_TOKEN in Render Environment Variables to enable persistent Google Drive encryption.",
            }
        try:
            res = await self._bridge_call({"action": "ping"})
            return {
                "storage_mode": "google_drive_encrypted",
                "drive_connected": True,
                "master_key_set": True,
                "bridge_url_set": True,
                "bridge_token_set": True,
                "folder_name": res.get("folder", "MeridianVault"),
                "message": "Connected to private Google Drive vault (AES-256-GCM encrypted).",
            }
        except VaultError as exc:
            return {
                "storage_mode": "google_drive_encrypted",
                "drive_connected": False,
                "master_key_set": self.has_master_key,
                "bridge_url_set": bool(self.bridge_url),
                "bridge_token_set": bool(self.bridge_token),
                "message": str(exc),
            }

    async def _read_raw(self, filename: str) -> Optional[str]:
        if self.drive_configured:
            res = await self._bridge_call({"action": "get", "filename": filename})
            if not res.get("found"):
                return None
            return str(res.get("content", ""))

        path = self._local_dir() / filename
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    async def _write_raw(self, filename: str, content: str) -> None:
        if self.drive_configured:
            await self._bridge_call({"action": "put", "filename": filename, "content": content})
            return

        path = self._local_dir() / filename
        path.write_text(content, encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    async def read_encrypted(self, filename: str, scope: str, default: Any) -> Any:
        if filename in self._cache:
            return json.loads(json.dumps(self._cache[filename]))
        raw = await self._read_raw(filename)
        if not raw:
            return json.loads(json.dumps(default))
        decrypted = decrypt_json_envelope(raw, self._get_master_key(), expected_scope=scope)
        self._cache[filename] = decrypted
        return json.loads(json.dumps(decrypted))

    async def write_encrypted(self, filename: str, scope: str, data: Any) -> None:
        envelope = encrypt_json_envelope(data, self._get_master_key(), scope=scope)
        await self._write_raw(filename, envelope)
        self._cache[filename] = json.loads(json.dumps(data))

    # -----------------------------------------------------------------------
    # High-level User Account, Customization, and Equity Buy/Sell Operations
    # -----------------------------------------------------------------------

    def is_master_developer(self, username: str, email: str) -> bool:
        """Authorize master developer strictly via Render environment variables (never hardcoded)."""
        admin_emails = {
            e.strip().lower()
            for e in os.getenv("MERIDIAN_ADMIN_EMAILS", "").split(",")
            if e.strip()
        }
        admin_usernames = {
            u.strip().lower()
            for u in os.getenv("MERIDIAN_ADMIN_USERNAMES", "").split(",")
            if u.strip()
        }
        if not admin_emails and not admin_usernames:
            return False
        return (email.strip().lower() in admin_emails) or (username.strip().lower() in admin_usernames)

    async def list_all_users_with_trades(self) -> List[Dict[str, Any]]:
        """Master-developer-only method returning every user's non-secret metadata + trade records."""
        index_data = await self._load_users_index()
        users: Dict[str, Any] = index_data.get("users", {})
        results: List[Dict[str, Any]] = []
        for uid, meta in users.items():
            trades = await self.get_trades(uid)
            results.append(
                {
                    "user_id": uid,
                    "username": meta.get("username", ""),
                    "email": meta.get("email", ""),
                    "created_at": meta.get("created_at", ""),
                    "is_admin": self.is_master_developer(meta.get("username", ""), meta.get("email", "")),
                    "trades": trades,
                }
            )
        results.sort(key=lambda u: u.get("created_at", ""), reverse=True)
        return results

    def _default_customizations(self) -> Dict[str, Any]:
        return {
            "theme": "dark",
            "default_market": "ALL",
            "default_cap_tier": "LARGE_MID",
            "default_setup_filter": "ALL",
            "risk_pct": 1.0,
            "capital_jp": 3000000.0,
            "capital_us": 25000.0,
            "capital_in": 1000000.0,
            "watchlist": [],
            "custom_tickers": [],
            "stock_notes": {},
        }

    async def _load_users_index(self) -> Dict[str, Any]:
        return await self.read_encrypted(
            USERS_INDEX_FILE,
            scope="meridian:users_index",
            default={"users": {}},
        )

    async def _save_users_index(self, index_data: Dict[str, Any]) -> None:
        await self.write_encrypted(USERS_INDEX_FILE, scope="meridian:users_index", data=index_data)

    async def register_user(self, username: str, email: str, password: str) -> Dict[str, Any]:
        clean_user = username.strip()
        clean_email = email.strip().lower()

        if not USERNAME_RE.match(clean_user):
            raise AuthError("Username must be 3-24 characters (letters, numbers, '.', '_', '-').")
        if not EMAIL_RE.match(clean_email):
            raise AuthError("Please enter a valid email address.")
        if len(password) < 8:
            raise AuthError("Password must be at least 8 characters long.")

        async with self._lock:
            index_data = await self._load_users_index()
            users: Dict[str, Any] = index_data.setdefault("users", {})

            user_lower = clean_user.lower()
            for existing in users.values():
                if existing.get("username_lower") == user_lower:
                    raise AuthError("That username is already registered.")
                if existing.get("email_lower") == clean_email:
                    raise AuthError("That email address is already registered.")

            user_id = f"u_{secrets.token_hex(6)}"
            now = _utc_now_iso()
            users[user_id] = {
                "user_id": user_id,
                "username": clean_user,
                "username_lower": user_lower,
                "email": clean_email,
                "email_lower": clean_email,
                "password_hash": hash_password(password),
                "created_at": now,
            }

            prefs_doc = {
                "user_id": user_id,
                "username": clean_user,
                "email": clean_email,
                "created_at": now,
                "customizations": self._default_customizations(),
            }
            trades_doc = {"user_id": user_id, "records": []}

            await self._save_users_index(index_data)
            await self.write_encrypted(f"user_{user_id}_prefs.enc", f"user:{user_id}:prefs", prefs_doc)
            await self.write_encrypted(f"user_{user_id}_trades.enc", f"user:{user_id}:trades", trades_doc)

            return prefs_doc

    async def authenticate_user(self, identifier: str, password: str) -> Dict[str, Any]:
        needle = identifier.strip().lower()
        if not needle or not password:
            raise AuthError("Enter your username/email and password.")

        index_data = await self._load_users_index()
        users: Dict[str, Any] = index_data.get("users", {})

        matched = None
        for entry in users.values():
            if entry.get("username_lower") == needle or entry.get("email_lower") == needle:
                matched = entry
                break

        if not matched or not verify_password(password, matched.get("password_hash", "")):
            raise AuthError("Invalid username/email or password.")

        return await self.get_user_profile(matched["user_id"])

    async def get_user_profile(self, user_id: str) -> Dict[str, Any]:
        prefs_doc = await self.read_encrypted(
            f"user_{user_id}_prefs.enc",
            scope=f"user:{user_id}:prefs",
            default=None,
        )
        if not prefs_doc:
            raise AuthError("User account not found.")
        defaults = self._default_customizations()
        merged = {**defaults, **(prefs_doc.get("customizations") or {})}
        prefs_doc["customizations"] = merged
        return prefs_doc

    async def update_customizations(self, user_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            profile = await self.get_user_profile(user_id)
            custom = profile["customizations"]
            for key, value in patch.items():
                if value is not None and key in custom:
                    custom[key] = value
            profile["customizations"] = custom
            await self.write_encrypted(f"user_{user_id}_prefs.enc", f"user:{user_id}:prefs", profile)
            return profile

    async def update_user_watchlist_item(
        self,
        user_id: str,
        symbol: str,
        in_watchlist: bool,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self._lock:
            profile = await self.get_user_profile(user_id)
            custom = profile["customizations"]
            wl = list(custom.get("watchlist") or [])
            if in_watchlist and symbol not in wl:
                wl.append(symbol)
            elif not in_watchlist and symbol in wl:
                wl = [s for s in wl if s != symbol]
            custom["watchlist"] = wl
            if notes is not None:
                stock_notes = dict(custom.get("stock_notes") or {})
                if notes.strip():
                    stock_notes[symbol] = notes.strip()
                else:
                    stock_notes.pop(symbol, None)
                custom["stock_notes"] = stock_notes
            profile["customizations"] = custom
            await self.write_encrypted(f"user_{user_id}_prefs.enc", f"user:{user_id}:prefs", profile)
            return profile

    async def add_user_custom_ticker(self, user_id: str, symbol: str) -> Dict[str, Any]:
        async with self._lock:
            profile = await self.get_user_profile(user_id)
            custom = profile["customizations"]
            tickers = list(custom.get("custom_tickers") or [])
            if symbol not in tickers:
                tickers.append(symbol)
                custom["custom_tickers"] = tickers
                profile["customizations"] = custom
                await self.write_encrypted(f"user_{user_id}_prefs.enc", f"user:{user_id}:prefs", profile)
            return profile

    # -----------------------------------------------------------------------
    # Individual Equity Buy & Sell Records (Encrypted Per User)
    # -----------------------------------------------------------------------

    async def get_trades(self, user_id: str) -> List[Dict[str, Any]]:
        doc = await self.read_encrypted(
            f"user_{user_id}_trades.enc",
            scope=f"user:{user_id}:trades",
            default={"user_id": user_id, "records": []},
        )
        records = list(doc.get("records") or [])
        records.sort(key=lambda r: r.get("executed_at", ""), reverse=True)
        return records

    async def create_trade(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            doc = await self.read_encrypted(
                f"user_{user_id}_trades.enc",
                scope=f"user:{user_id}:trades",
                default={"user_id": user_id, "records": []},
            )
            records: List[Dict[str, Any]] = list(doc.get("records") or [])

            side = str(payload["side"]).upper()
            qty = int(payload["quantity"])
            price = float(payload["price"])
            fees = float(payload.get("fees") or 0.0)
            linked_buy_id = payload.get("linked_buy_id") or None
            realized_pnl: Optional[float] = payload.get("realized_pnl")

            # If this SELL is linked to an existing BUY record, update BUY remaining status and compute realized P&L
            if side == "SELL" and linked_buy_id:
                parent = next((r for r in records if r.get("trade_id") == linked_buy_id and r.get("side") == "BUY"), None)
                if parent:
                    already_sold = sum(
                        int(r.get("quantity", 0))
                        for r in records
                        if r.get("side") == "SELL" and r.get("linked_buy_id") == linked_buy_id
                    )
                    buy_qty = int(parent.get("quantity", 0))
                    new_total_sold = already_sold + qty
                    if new_total_sold >= buy_qty:
                        parent["status"] = "CLOSED"
                    elif new_total_sold > 0:
                        parent["status"] = "PARTIAL"
                    if realized_pnl is None:
                        buy_price = float(parent.get("price", 0.0))
                        realized_pnl = round((price - buy_price) * qty - fees, 2)

            trade = {
                "trade_id": f"trd_{secrets.token_hex(5).upper()}",
                "side": side,
                "symbol": str(payload["symbol"]).strip().upper(),
                "name": str(payload.get("name") or "").strip(),
                "market": str(payload["market"]).upper(),
                "broker": str(payload.get("broker") or ("Zerodha Kite" if payload["market"] == "IN" else "moomoo")),
                "currency": str(payload["currency"]).upper(),
                "currency_symbol": str(payload["currency_symbol"]),
                "quantity": qty,
                "price": round(price, 4),
                "stop_loss": round(float(payload["stop_loss"]), 4) if payload.get("stop_loss") is not None else None,
                "target_price": round(float(payload["target_price"]), 4) if payload.get("target_price") is not None else None,
                "fees": round(fees, 2),
                "executed_at": payload.get("executed_at") or _utc_now_iso(),
                "linked_buy_id": linked_buy_id,
                "status": "CLOSED" if side == "SELL" else (payload.get("status") or "OPEN"),
                "setup_tag": str(payload.get("setup_tag") or "").strip(),
                "notes": str(payload.get("notes") or "").strip(),
                "realized_pnl": round(float(realized_pnl), 2) if realized_pnl is not None else None,
            }

            records.append(trade)
            doc["records"] = records
            await self.write_encrypted(f"user_{user_id}_trades.enc", f"user:{user_id}:trades", doc)
            return trade

    async def update_trade(self, user_id: str, trade_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            doc = await self.read_encrypted(
                f"user_{user_id}_trades.enc",
                scope=f"user:{user_id}:trades",
                default={"user_id": user_id, "records": []},
            )
            records: List[Dict[str, Any]] = list(doc.get("records") or [])
            target = next((r for r in records if r.get("trade_id") == trade_id), None)
            if not target:
                raise VaultError(f"Trade '{trade_id}' not found.")

            allowed = {
                "quantity",
                "price",
                "stop_loss",
                "target_price",
                "fees",
                "executed_at",
                "status",
                "setup_tag",
                "notes",
                "realized_pnl",
                "broker",
            }
            for k, v in patch.items():
                if k in allowed and v is not None:
                    target[k] = v

            doc["records"] = records
            await self.write_encrypted(f"user_{user_id}_trades.enc", f"user:{user_id}:trades", doc)
            return target

    async def delete_trade(self, user_id: str, trade_id: str) -> bool:
        async with self._lock:
            doc = await self.read_encrypted(
                f"user_{user_id}_trades.enc",
                scope=f"user:{user_id}:trades",
                default={"user_id": user_id, "records": []},
            )
            records: List[Dict[str, Any]] = list(doc.get("records") or [])
            removed = next((r for r in records if r.get("trade_id") == trade_id), None)
            if not removed:
                return False
            records = [r for r in records if r.get("trade_id") != trade_id]

            # Recalculate parent BUY status if a linked SELL was deleted
            parent_id = removed.get("linked_buy_id")
            if removed.get("side") == "SELL" and parent_id:
                parent = next((r for r in records if r.get("trade_id") == parent_id), None)
                if parent:
                    still_sold = sum(
                        int(r.get("quantity", 0))
                        for r in records
                        if r.get("side") == "SELL" and r.get("linked_buy_id") == parent_id
                    )
                    if still_sold <= 0:
                        parent["status"] = "OPEN"
                    elif still_sold < int(parent.get("quantity", 0)):
                        parent["status"] = "PARTIAL"

            doc["records"] = records
            await self.write_encrypted(f"user_{user_id}_trades.enc", f"user:{user_id}:trades", doc)
            return True


vault_store = EncryptedVaultStore()
