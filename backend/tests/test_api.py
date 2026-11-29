import os
import sys
from pathlib import Path

os.environ.setdefault("APP_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-secret")
os.environ.setdefault("DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app


def test_authentication_and_origin():
    client = TestClient(app)
    assert client.get("/api/v1/status").status_code == 401
    assert client.post("/api/v1/auth/login", json={"password": "test-password"}).status_code == 403
    headers = {"origin": "http://localhost:5173"}
    assert client.post("/api/v1/auth/login", headers=headers, json={"password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", headers=headers, json={"password": "test-password"}).status_code == 200
    assert client.get("/api/v1/status").json()["market_data"] == "not connected"
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/status").status_code == 401


def test_loopback_origin_is_allowed():
    client = TestClient(app)
    response = client.post("/api/v1/auth/login", headers={"origin": "http://127.0.0.1:5173"}, json={"password": "test-password"})
    assert response.status_code == 200
