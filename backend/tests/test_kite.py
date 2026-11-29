from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import kite
from app.main import app


@pytest.fixture(autouse=True)
def isolated_session(monkeypatch, tmp_path):
    monkeypatch.setenv("KITE_SESSION_FILE", str(tmp_path / "kite-session.enc"))
    monkeypatch.setenv("KITE_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(kite, "_access_token", None)
    kite._pending.clear()


def test_kite_session_exchange_and_replay(monkeypatch):
    monkeypatch.setenv("KITE_API_KEY", "key")
    monkeypatch.setenv("KITE_API_SECRET", "secret")
    monkeypatch.setattr(kite, "_access_token", None)
    kite._pending.clear()
    client = TestClient(app)
    headers = {"origin": "http://localhost:5173"}
    assert client.post("/api/v1/integrations/kite/connect").status_code == 403
    login = client.post("/api/v1/integrations/kite/connect", headers=headers).json()["login_url"]
    params = parse_qs(urlparse(login).query)
    state = parse_qs(params["redirect_params"][0])["state"][0]
    monkeypatch.setattr(kite.httpx, "post", lambda *args, **kwargs: httpx.Response(200, json={"status": "success", "data": {"access_token": "private"}}, request=httpx.Request("POST", "https://api.kite.trade/session/token")))
    response = client.post("/api/v1/integrations/kite/callback", headers=headers, json={"state": state, "request_token": "request"})
    assert response.status_code == 200
    assert "private" not in response.text
    assert client.post("/api/v1/integrations/kite/callback", headers=headers, json={"state": state, "request_token": "request"}).status_code == 400
    assert client.get("/api/v1/integrations/kite/status").json()["session"] == "connected_unverified"
    assert b"private" not in kite._session_path().read_bytes()
    monkeypatch.setattr(kite, "_access_token", None)
    assert client.get("/api/v1/integrations/kite/status").json()["session"] == "connected_unverified"
    assert client.post("/api/v1/integrations/kite/disconnect", headers=headers).status_code == 200
    assert client.get("/api/v1/integrations/kite/status").json()["session"] == "disconnected"
    assert not kite._session_path().exists()


def test_portfolio_keeps_holdings_and_cash_positions_separate(monkeypatch):
    monkeypatch.setattr(kite, "_access_token", "private")
    def get(url, **kwargs):
        data = ([{"tradingsymbol": "ABC", "exchange": "NSE", "quantity": 2}] if url.endswith("holdings") else {"net": [{"tradingsymbol": "ABC", "exchange": "NSE", "product": "CNC", "quantity": 1}, {"tradingsymbol": "FUT", "exchange": "NFO", "product": "NRML"}]})
        return httpx.Response(200, json={"status": "success", "data": data}, request=httpx.Request("GET", url))
    monkeypatch.setattr(kite.httpx, "get", get)
    result = TestClient(app).get("/api/v1/integrations/kite/portfolio")
    assert result.status_code == 200
    assert len(result.json()["holdings"]) == 1
    assert len(result.json()["positions"]) == 1
    assert "private" not in result.text


def test_expired_broker_session_is_cleared(monkeypatch):
    monkeypatch.setattr(kite, "_access_token", "private")
    monkeypatch.setattr(kite.httpx, "get", lambda url, **kwargs: httpx.Response(403, request=httpx.Request("GET", url)))
    assert TestClient(app).get("/api/v1/integrations/kite/portfolio").status_code == 401
    assert kite._access_token is None
