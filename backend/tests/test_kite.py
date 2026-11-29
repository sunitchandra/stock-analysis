from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient

from app import kite
from app.main import app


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
    assert client.post("/api/v1/integrations/kite/disconnect", headers=headers).status_code == 200
    assert client.get("/api/v1/integrations/kite/status").json()["session"] == "disconnected"
