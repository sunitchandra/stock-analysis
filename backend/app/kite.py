"""Local Kite session: short-lived login state and access token stay in memory."""
import hashlib
import os
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/integrations/kite")
_pending: dict[str, float] = {}
_access_token: str | None = None


class Callback(BaseModel):
    state: str = Field(min_length=1, max_length=128)
    request_token: str = Field(min_length=1, max_length=512)


@router.get("/status")
def status():
    configured = bool(os.getenv("KITE_API_KEY") and os.getenv("KITE_API_SECRET"))
    return {"configured": configured, "session": "connected_unverified" if _access_token else "disconnected"}


@router.post("/connect")
def connect():
    key = os.getenv("KITE_API_KEY", "")
    if not key or not os.getenv("KITE_API_SECRET"):
        raise HTTPException(503, "Kite credentials are not configured")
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
    _access_token = token
    return {"session": "connected_unverified"}


@router.post("/disconnect")
def disconnect():
    global _access_token
    _access_token = None
    _pending.clear()
    return {"session": "disconnected"}
