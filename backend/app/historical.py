"""Validated, completed daily candles from Kite; not a point-in-time price series."""
from datetime import date, datetime, time as clock_time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from threading import Lock
import time
import re
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException

from app import kite

IST = ZoneInfo("Asia/Kolkata")
_lock = Lock()
_last_request = 0.0
MAX_CHUNK_DAYS = 1500  # below Kite's published 2000-day request maximum


def chunks(start: date, end: date):
    current = start
    while current <= end:
        finish = min(end, current + timedelta(days=MAX_CHUNK_DAYS - 1))
        yield current, finish
        current = finish + timedelta(days=1)


def validate_candles(candles: object, start: date, end: date) -> list[dict]:
    if not isinstance(candles, list):
        raise ValueError("Invalid candle response")
    result, seen = [], set()
    for candle in candles:
        if not isinstance(candle, list) or len(candle) != 6:
            raise ValueError("Invalid candle structure")
        timestamp_text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", str(candle[0]))
        timestamp = datetime.fromisoformat(timestamp_text)
        if timestamp.tzinfo is None:
            raise ValueError("Candle timestamp has no timezone")
        day = timestamp.astimezone(IST).date()
        if day < start or day > end or day in seen:
            raise ValueError("Duplicate or out-of-range candle")
        values = [Decimal(str(v)) for v in candle[1:5]]
        if any(not n.is_finite() or n <= 0 or n >= Decimal('10000000000000000') or n.as_tuple().exponent < -8 for n in values):
            raise ValueError("Invalid price")
        op, high, low, close = values
        if high < max(op, close, low) or low > min(op, close, high):
            raise ValueError("Inconsistent OHLC values")
        volume = Decimal(str(candle[5]))
        if not volume.is_finite() or volume < 0 or volume != volume.to_integral_value() or volume > 9223372036854775807:
            raise ValueError("Invalid volume")
        seen.add(day)
        result.append({"candle_date": day, "source_timestamp": timestamp.astimezone(timezone.utc), "open": op, "high": high, "low": low, "close": close, "volume": int(volume)})
    return sorted(result, key=lambda row: row["candle_date"])


def fetch_daily(token_id: int, start: date, end: date) -> list[dict]:
    global _last_request
    token = kite._current_token()
    if not token:
        raise HTTPException(401, "Connect Kite before retrieving history")
    import os
    records = []
    for first, last in chunks(start, end):
        response = None
        for attempt in range(3):
            try:
                with _lock:
                    delay = 0.4 - (time.monotonic() - _last_request)
                    if delay > 0:
                        time.sleep(delay)
                    _last_request = time.monotonic()
                    response = httpx.get(f"https://api.kite.trade/instruments/historical/{token_id}/day", params={"from": datetime.combine(first, clock_time.min).strftime('%Y-%m-%d %H:%M:%S'), "to": datetime.combine(last, clock_time.max).strftime('%Y-%m-%d %H:%M:%S')}, headers={"X-Kite-Version": "3", "Authorization": f"token {os.getenv('KITE_API_KEY', '')}:{token}"}, timeout=30.0)
                if response.status_code == 403:
                    kite._clear_token()
                    raise HTTPException(401, "Kite session expired; reconnect")
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < 2:
                        time.sleep(0.5 * (2 ** attempt)); continue
                response.raise_for_status()
                body = response.json()
                if body.get("status") != "success" or not isinstance(body.get("data"), dict):
                    raise ValueError("Invalid source response")
                records.extend(validate_candles(body["data"].get("candles"), first, last))
                break
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == 2:
                    raise HTTPException(502, "Kite history request failed after retries")
                time.sleep(0.5 * (2 ** attempt))
            except (httpx.HTTPError, ValueError, InvalidOperation, TypeError, KeyError) as exc:
                raise HTTPException(502, "Kite history unavailable or invalid; no candles saved") from exc
    return records


def candidate_weekday_gaps(start: date, end: date, observed: set[date]) -> list[date]:
    """Unverified candidates only: holidays, IPOs and special sessions need a calendar."""
    gaps = []
    current = start
    while current <= end:
        if current.weekday() < 5 and current not in observed:
            gaps.append(current)
        current += timedelta(days=1)
    return gaps


def review_price_discontinuities(candles: list[dict], threshold: Decimal = Decimal("0.20")) -> dict:
    """Flag large open-to-previous-close changes and zero volume, without inferring causes.

    Adjacent observations need not represent consecutive exchange sessions.
    """
    changes, zero_volume = [], []
    previous = None
    for candle in candles:
        if candle["volume"] == 0:
            zero_volume.append(candle["candle_date"])
        if previous is not None and previous["close"] > 0:
            change = candle["open"] / previous["close"] - 1
            if abs(change) >= threshold:
                changes.append({"date": candle["candle_date"], "previous_date": previous["candle_date"], "change": float(change)})
        previous = candle
    return {"large_open_changes": changes, "zero_volume_dates": zero_volume}
