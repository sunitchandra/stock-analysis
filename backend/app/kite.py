"""Local Kite session with encrypted token persistence."""
import hashlib
import json
import csv
import gzip
import io
import os
import secrets
import time
import math
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/integrations/kite")
_pending: dict[str, float] = {}
_access_token: str | None = None
_quote_lock = threading.Lock()
_last_quote_request = 0.0


def nse_listing_symbol(symbol: str, series: str) -> str | None:
    """Known Kite conventions only; other series need explicit reconciliation."""
    if series == "EQ":
        return symbol
    if series == "BE":
        return f"{symbol}-BE"
    return None


def _session_path() -> Path:
    return Path(os.getenv("KITE_SESSION_FILE", str(Path(__file__).resolve().parents[1] / "data" / "kite-session.enc")))


def _cipher() -> Fernet:
    try:
        return Fernet(os.getenv("KITE_TOKEN_ENCRYPTION_KEY", "").encode())
    except (ValueError, TypeError) as exc:
        raise HTTPException(503, "Configure a valid KITE_TOKEN_ENCRYPTION_KEY") from exc


def _save_token(token: str) -> None:
    cipher = _cipher()
    path = _session_path()
    data = json.dumps({"token": token, "api_key_hash": hashlib.sha256(os.getenv("KITE_API_KEY", "").encode()).hexdigest()}).encode()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(cipher.encrypt(data))
        os.replace(temporary, path)
    except OSError as exc:
        raise HTTPException(500, "Could not securely save the Kite session") from exc


def _load_token() -> str | None:
    path = _session_path()
    if not path.exists():
        return None
    try:
        data = json.loads(_cipher().decrypt(path.read_bytes()))
        if data.get("api_key_hash") != hashlib.sha256(os.getenv("KITE_API_KEY", "").encode()).hexdigest():
            return None
        token = data.get("token")
        return token if isinstance(token, str) and token else None
    except (InvalidToken, ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
        raise HTTPException(503, "Could not decrypt the saved Kite session; check the encryption key") from exc


def _clear_token() -> None:
    global _access_token
    _access_token = None
    try:
        _session_path().unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(500, "Could not clear the saved Kite session") from exc


def _current_token() -> str | None:
    global _access_token
    if not _access_token:
        _access_token = _load_token()
    return _access_token


class Callback(BaseModel):
    state: str = Field(min_length=1, max_length=128)
    request_token: str = Field(min_length=1, max_length=512)


@router.get("/status")
def status():
    configured = bool(os.getenv("KITE_API_KEY") and os.getenv("KITE_API_SECRET"))
    return {"configured": configured, "session": "connected_unverified" if _current_token() else "disconnected"}


@router.post("/connect")
def connect():
    key = os.getenv("KITE_API_KEY", "")
    if not key or not os.getenv("KITE_API_SECRET"):
        raise HTTPException(503, "Kite credentials are not configured")
    _cipher()
    _pending.clear()
    state = secrets.token_urlsafe(32)
    _pending[state] = time.monotonic() + 300
    params = {"v": "3", "api_key": key, "redirect_params": urlencode({"state": state})}
    return {"login_url": "https://kite.zerodha.com/connect/login?" + urlencode(params)}


@router.post("/callback")
def callback(payload: Callback):
    global _access_token
    expiry = _pending.pop(payload.state, 0)
    if not expiry or time.monotonic() > expiry:
        raise HTTPException(400, "Login expired or invalid; start again")
    key, secret = os.getenv("KITE_API_KEY", ""), os.getenv("KITE_API_SECRET", "")
    checksum = hashlib.sha256((key + payload.request_token + secret).encode()).hexdigest()
    try:
        response = httpx.post("https://api.kite.trade/session/token", data={"api_key": key, "request_token": payload.request_token, "checksum": checksum}, headers={"X-Kite-Version": "3"}, timeout=10.0)
        response.raise_for_status()
        body = response.json()
        token = body.get("data", {}).get("access_token")
        if body.get("status") != "success" or not isinstance(token, str) or not token:
            raise ValueError("Invalid broker response")
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Kite session exchange failed; retry login") from exc
    _save_token(token)
    _access_token = token
    return {"session": "connected_unverified"}


@router.post("/disconnect")
def disconnect():
    global _access_token
    _clear_token()
    _pending.clear()
    return {"session": "disconnected"}


def _get_broker_data(path: str):
    global _access_token
    token = _current_token()
    if not token:
        raise HTTPException(401, "Connect Kite before loading portfolio data")
    try:
        response = httpx.get(f"https://api.kite.trade{path}", headers={"X-Kite-Version": "3", "Authorization": f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=10.0)
        if response.status_code == 403:
            _clear_token()
            raise HTTPException(401, "Kite session expired; reconnect")
        response.raise_for_status()
        body = response.json()
        if body.get("status") != "success" or "data" not in body:
            raise ValueError("Invalid broker response")
        return body["data"]
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Kite data unavailable; retry later") from exc


def fetch_portfolio():
    holdings = _get_broker_data("/portfolio/holdings")
    positions = _get_broker_data("/portfolio/positions")
    if not isinstance(holdings, list) or not isinstance(positions, dict) or not isinstance(positions.get("net"), list):
        raise HTTPException(502, "Kite returned an invalid portfolio response")
    # Return broker records separately; no exposure aggregation until reconciliation exists.
    fields = ("tradingsymbol", "exchange", "isin", "product", "quantity", "t1_quantity", "used_quantity", "average_price", "last_price", "close_price", "pnl", "discrepancy", "mtf")
    def clean(row):
        return {field: row.get(field) for field in fields}
    return {
        "holdings": [clean(row) for row in holdings if isinstance(row, dict) and row.get("exchange") in {"NSE", "BSE"}],
        "positions": [clean(row) for row in positions["net"] if isinstance(row, dict) and row.get("exchange") in {"NSE", "BSE"} and row.get("product") == "CNC"],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


class QuoteRequest(BaseModel):
    instruments: list[str] = Field(min_length=1, max_length=100)


@router.post("/quotes")
def quote_snapshot(payload: QuoteRequest):
    global _last_quote_request
    keys = list(dict.fromkeys(payload.instruments))
    if any(not re.fullmatch(r"(?:NSE|BSE):[^\s:]{1,80}", key) for key in keys):
        raise HTTPException(422, "Invalid exchange or symbol")
    token = _current_token()
    if not token:
        raise HTTPException(401, "Connect Kite to load prices")
    try:
        with _quote_lock:
            delay = 1.05 - (time.monotonic() - _last_quote_request)
            if delay > 0:
                time.sleep(delay)
            _last_quote_request = time.monotonic()
            response = httpx.get("https://api.kite.trade/quote/ltp", params=[("i", key) for key in keys], headers={"X-Kite-Version": "3", "Authorization": f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=10.0)
        if response.status_code == 403:
            _clear_token()
            raise HTTPException(401, "Kite session expired; reconnect")
        response.raise_for_status()
        body = response.json()
        data = body.get("data")
        if body.get("status") != "success" or not isinstance(data, dict):
            raise ValueError("Invalid quote response")
        prices = {}
        for key in keys:
            quote = data.get(key)
            value = quote.get("last_price") if isinstance(quote, dict) else None
            prices[key] = value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0 else None
        return {"prices": prices, "retrieved_at": datetime.now(timezone.utc).isoformat()}
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Kite prices unavailable; try again later") from exc


def fetch_equity_instruments():
    """Fetch and validate the daily instrument dump before any database write."""
    token = _current_token()
    if not token:
        raise HTTPException(401, "Connect Kite before syncing instruments")
    try:
        response = httpx.get("https://api.kite.trade/instruments", headers={"X-Kite-Version": "3", "Authorization": f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=45.0)
        if response.status_code == 403:
            _clear_token()
            raise HTTPException(401, "Kite session expired; reconnect")
        response.raise_for_status()
        raw = response.content
        if raw.startswith(b'\x1f\x8b'):
            raw = gzip.decompress(raw)
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        required = {"instrument_token", "exchange_token", "tradingsymbol", "name", "instrument_type", "segment", "exchange", "tick_size", "lot_size"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing columns")
        records = []
        seen = set()
        for row in reader:
            if row["exchange"] not in {"NSE", "BSE"} or row["segment"] != row["exchange"] or row["instrument_type"] != "EQ":
                continue
            symbol = row["tradingsymbol"].strip()
            key = (row["exchange"], symbol)
            token_value, lot_size = int(row["instrument_token"]), int(row["lot_size"])
            from decimal import Decimal
            tick = Decimal(row["tick_size"])
            if not symbol or token_value <= 0 or lot_size <= 0 or not tick.is_finite() or tick <= 0 or key in seen:
                raise ValueError("Invalid instrument")
            seen.add(key)
            records.append({"exchange": row["exchange"], "symbol": symbol, "name": row["name"].strip(), "instrument_token": token_value, "exchange_token": row["exchange_token"], "tick_size": tick, "lot_size": lot_size})
        if {r["exchange"] for r in records} != {"NSE", "BSE"}:
            raise ValueError("Incomplete exchanges")
        return records
    except (httpx.HTTPError, ValueError, ArithmeticError, UnicodeError, OSError, KeyError, EOFError) as exc:
        raise HTTPException(502, "Instrument data unavailable or invalid; no changes saved") from exc
