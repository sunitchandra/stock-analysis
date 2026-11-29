from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from app import main


def test_saved_portfolio_never_calls_kite_until_refresh(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'portfolio.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    calls = []
    def fetch():
        calls.append(1)
        return {"retrieved_at": "2026-01-01T10:00:00+00:00", "holdings": [{"tradingsymbol": "ABC", "quantity": 1}], "positions": []}
    monkeypatch.setattr(main.kite, "fetch_portfolio", fetch)
    client = TestClient(main.app)
    assert client.get("/api/v1/portfolio/latest").json()["snapshot"] is None
    assert calls == []
    assert client.post("/api/v1/portfolio/refresh").status_code == 403
    headers = {"origin": "http://localhost:5173"}
    assert client.post("/api/v1/portfolio/refresh", headers=headers).status_code == 200
    assert client.get("/api/v1/portfolio/latest").json()["snapshot"]["holdings"][0]["tradingsymbol"] == "ABC"
    assert client.get("/api/v1/portfolio/latest").status_code == 200
    assert len(calls) == 1
    monkeypatch.setattr(main.kite, "fetch_portfolio", lambda: (_ for _ in ()).throw(HTTPException(502)))
    assert client.post("/api/v1/portfolio/refresh", headers=headers).status_code == 502
    assert client.get("/api/v1/portfolio/latest").json()["snapshot"] is not None
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(main.portfolio_snapshots)) == 1
    engine.dispose()
