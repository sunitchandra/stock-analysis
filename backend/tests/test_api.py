import os
import sys
from pathlib import Path

os.environ.setdefault("APP_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-secret")
os.environ.setdefault("DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app import main
from sqlalchemy import create_engine, func, select


def test_authentication_and_origin():
    client = TestClient(app)
    assert client.get("/api/v1/status").status_code == 200
    assert client.post("/api/v1/auth/login", json={"password": "test-password"}).status_code == 403
    headers = {"origin": "http://localhost:5173"}
    assert client.post("/api/v1/auth/login", headers=headers, json={"password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", headers=headers, json={"password": "test-password"}).status_code == 200
    assert client.get("/api/v1/status").json()["market_data"] == "not connected"
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/status").status_code == 200


def test_loopback_origin_is_allowed():
    client = TestClient(app)
    response = client.post("/api/v1/auth/login", headers={"origin": "http://127.0.0.1:5173"}, json={"password": "test-password"})
    assert response.status_code == 200


def test_capital_requires_auth_and_records_versions(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'settings.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    client = TestClient(app)
    headers = {"origin": "http://localhost:5173"}
    assert client.get("/api/v1/settings/capital").status_code == 200
    assert client.post("/api/v1/auth/login", headers=headers, json={"password": "test-password"}).status_code == 200
    assert client.get("/api/v1/settings/capital").json()["trading_capital"] is None
    assert client.put("/api/v1/settings/capital", headers=headers, json={"trading_capital": "-1"}).status_code == 422
    assert client.put("/api/v1/settings/capital", json={"trading_capital": "1000"}).status_code == 403
    assert client.put("/api/v1/settings/capital", headers=headers, json={"trading_capital": "1000.00"}).status_code == 200
    assert client.put("/api/v1/settings/capital", headers=headers, json={"trading_capital": "1200.50"}).status_code == 200
    assert client.get("/api/v1/settings/capital").json()["trading_capital"] == "1200.50"
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(main.settings_versions)) == 2
    engine.dispose()


def test_listings_use_latest_snapshot_and_filter_sort(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'instruments.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    with engine.begin() as connection:
        old = connection.execute(main.instrument_snapshots.insert().values(source="kite", record_count=1)).inserted_primary_key[0]
        current = connection.execute(main.instrument_snapshots.insert().values(source="kite", record_count=2)).inserted_primary_key[0]
        base = {"name": "Alpha", "exchange_token": "1", "instrument_token": 1, "tick_size": "0.05", "lot_size": 1}
        connection.execute(main.instruments.insert(), [{**base, "snapshot_id": old, "symbol": "OLD", "exchange": "NSE"}, {**base, "snapshot_id": current, "symbol": "ABC", "exchange": "NSE"}, {**base, "snapshot_id": current, "symbol": "XYZ", "exchange": "BSE"}])
    client = TestClient(app)
    result = client.get("/api/v1/instruments", params={"exchange": "NSE", "search": "alp", "limit": 1}).json()
    assert result["total"] == 1 and result["items"][0]["symbol"] == "ABC"
    assert client.get("/api/v1/instruments", params={"sort": "symbol", "direction": "desc", "limit": 1}).json()["items"][0]["symbol"] == "XYZ"
    assert client.get("/api/v1/instruments", params={"sort": "invalid"}).status_code == 422
    engine.dispose()
