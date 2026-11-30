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
from datetime import datetime, timedelta, timezone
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


def fetch_equity_funds():
    """Retrieve broker-reported figures; none are assumed to be cash-only buying power."""
    from decimal import Decimal, InvalidOperation
    data = _get_broker_data('/user/margins/equity')
    if not isinstance(data, dict) or not isinstance(data.get('enabled'), bool) or not isinstance(data.get('available'), dict):
        raise HTTPException(502, 'Kite returned invalid equity funds')
    fields = {'net': data.get('net'), 'cash': data['available'].get('cash'), 'live_balance': data['available'].get('live_balance'), 'collateral': data['available'].get('collateral')}
    parsed = {}
    try:
        for key, value in fields.items():
            if value is None or isinstance(value, bool):
                raise ValueError('Missing funds value')
            number = Decimal(str(value))
            if not number.is_finite() or abs(number) >= Decimal('10000000000000000'):
                raise ValueError('Invalid funds value')
            parsed[key] = str(number)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise HTTPException(502, 'Kite returned invalid equity funds') from exc
    return {'enabled': data['enabled'], **parsed, 'retrieved_at': datetime.now(timezone.utc).isoformat()}


class QuoteRequest(BaseModel):
    instruments: list[str] = Field(min_length=1, max_length=100)


def resolve_nifty50_token() -> int:
    """Resolve the index token from Kite's documented exchange:symbol quote."""
    global _last_quote_request
    token = _current_token()
    if not token:
        raise HTTPException(401, 'Connect Kite before retrieving benchmark history')
    try:
        with _quote_lock:
            delay = 1.05 - (time.monotonic() - _last_quote_request)
            if delay > 0:
                time.sleep(delay)
            _last_quote_request = time.monotonic()
            response = httpx.get('https://api.kite.trade/quote/ltp', params={'i':'NSE:NIFTY 50'}, headers={'X-Kite-Version':'3', 'Authorization':f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=10.0)
        if response.status_code == 403:
            _clear_token()
            raise HTTPException(401, 'Kite session expired; reconnect')
        response.raise_for_status()
        body = response.json()
        quote = body.get('data', {}).get('NSE:NIFTY 50') if body.get('status') == 'success' and isinstance(body.get('data'), dict) else None
        value = quote.get('instrument_token') if isinstance(quote, dict) else None
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError('Missing benchmark token')
        return value
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise HTTPException(502, 'NIFTY 50 token unavailable from Kite') from exc


def quote_freshness(value, as_of: datetime, max_age: timedelta = timedelta(minutes=30)) -> str:
    """Only offset-qualified timestamps can establish age; local time is not guessed."""
    if not isinstance(value, str):
        return 'unverified'
    try:
        timestamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            return 'timezone_unverified'
        age = as_of - timestamp.astimezone(timezone.utc)
        return 'future' if age < timedelta(0) else 'stale' if age > max_age else 'recent'
    except (ValueError, OverflowError):
        return 'unverified'


@router.post('/quotes/detailed')
def detailed_quotes(payload: QuoteRequest):
    global _last_quote_request
    keys = list(dict.fromkeys(payload.instruments))
    if any(not re.fullmatch(r'(?:NSE|BSE):[^\s:]{1,80}', key) for key in keys):
        raise HTTPException(422, 'Invalid exchange or symbol')
    token = _current_token()
    if not token:
        raise HTTPException(401, 'Connect Kite to load prices')
    try:
        with _quote_lock:
            delay = 1.05 - (time.monotonic() - _last_quote_request)
            if delay > 0:
                time.sleep(delay)
            _last_quote_request = time.monotonic()
            response = httpx.get('https://api.kite.trade/quote', params=[('i', key) for key in keys], headers={'X-Kite-Version': '3', 'Authorization': f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=10.0)
        if response.status_code == 403:
            _clear_token()
            raise HTTPException(401, 'Kite session expired; reconnect')
        response.raise_for_status()
        body = response.json()
        if body.get('status') != 'success' or not isinstance(body.get('data'), dict):
            raise ValueError('Invalid quote response')
        as_of = datetime.now(timezone.utc)
        quotes = {}
        for key in keys:
            row = body['data'].get(key)
            row = row if isinstance(row, dict) else {}
            price = row.get('last_price')
            price = price if isinstance(price, (int, float)) and not isinstance(price, bool) and math.isfinite(price) and price > 0 else None
            last_trade = row.get('last_trade_time') if isinstance(row.get('last_trade_time'), str) else None
            exchange_time = row.get('timestamp') if isinstance(row.get('timestamp'), str) else None
            quotes[key] = {'last_price': price, 'last_trade_time': last_trade, 'exchange_timestamp': exchange_time, 'freshness': quote_freshness(last_trade, as_of) if price is not None else 'unavailable'}
        return {'quotes': quotes, 'retrieved_at': as_of.isoformat(), 'freshness_threshold_minutes': 30}
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise HTTPException(502, 'Detailed quotes unavailable; retry later') from exc


@router.get('/orders/review')
def review_orders():
    """Return nonterminal or unrecognized orders for manual review, never place orders."""
    orders = _get_broker_data('/orders')
    if not isinstance(orders, list) or any(not isinstance(row, dict) for row in orders):
        raise HTTPException(502, 'Kite returned an invalid order book')
    terminal = {'COMPLETE', 'CANCELLED', 'REJECTED'}
    pending = []
    for row in orders:
        status = row.get('status')
        remaining = row.get('pending_quantity')
        if isinstance(status, str) and status.upper() in terminal and isinstance(remaining, int) and not isinstance(remaining, bool) and remaining == 0:
            continue
        pending.append({name: row.get(name) for name in ('exchange', 'tradingsymbol', 'transaction_type', 'product', 'order_type', 'status', 'pending_quantity', 'price', 'trigger_price')})
    return {'orders': pending, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'cash_commitment': None, 'note': 'Order status and broker margin overlap require reconciliation; no cash commitment is calculated.'}


@router.get('/gtt/review')
def review_gtt():
    """Review active, triggered, disabled and unknown triggers without changing them."""
    triggers = _get_broker_data('/gtt/triggers')
    if not isinstance(triggers, list) or any(not isinstance(row, dict) for row in triggers):
        raise HTTPException(502, 'Kite returned an invalid GTT list')
    terminal = {'expired', 'cancelled', 'rejected', 'deleted'}
    items = []
    for row in triggers:
        status = row.get('status')
        if isinstance(status, str) and status.lower() in terminal:
            continue
        condition = row.get('condition') if isinstance(row.get('condition'), dict) else {}
        legs = row.get('orders')
        valid_legs = isinstance(legs, list) and bool(legs) and all(isinstance(leg, dict) for leg in legs)
        items.append({
            'status': status if isinstance(status, str) else None,
            'type': row.get('type') if isinstance(row.get('type'), str) else None,
            'exchange': condition.get('exchange') if isinstance(condition.get('exchange'), str) else None,
            'tradingsymbol': condition.get('tradingsymbol') if isinstance(condition.get('tradingsymbol'), str) else None,
            'legs': [{**{key: leg.get(key) if isinstance(leg.get(key), str) else None for key in ('transaction_type', 'product', 'order_type')}, 'quantity': leg.get('quantity') if isinstance(leg.get('quantity'), int) and not isinstance(leg.get('quantity'), bool) else None} for leg in legs] if valid_legs else [],
            'details_complete': valid_legs and isinstance(condition.get('exchange'), str) and bool(condition['exchange']) and isinstance(condition.get('tradingsymbol'), str) and bool(condition['tradingsymbol']) and all(isinstance(leg.get('transaction_type'), str) and bool(leg['transaction_type']) and isinstance(leg.get('product'), str) and bool(leg['product']) and isinstance(leg.get('quantity'), int) and not isinstance(leg['quantity'], bool) and leg['quantity'] > 0 for leg in legs),
        })
    return {'triggers': items, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'cash_commitment': None, 'note': 'Trigger and order-book states can overlap; amounts are not calculated.'}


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
