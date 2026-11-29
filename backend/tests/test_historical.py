from datetime import date
from decimal import Decimal

import pytest
import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from app import historical, main


def test_daily_validation_and_candidate_gaps():
    candles = [["2024-01-02T00:00:00+0530", 100, 110, 90, 105, 1000]]
    result = historical.validate_candles(candles, date(2024, 1, 1), date(2024, 1, 3))
    assert result[0]["close"] == Decimal("105")
    assert historical.candidate_weekday_gaps(date(2024, 1, 1), date(2024, 1, 3), {date(2024, 1, 2)}) == [date(2024, 1, 1), date(2024, 1, 3)]
    with pytest.raises(ValueError):
        historical.validate_candles(candles * 2, date(2024, 1, 1), date(2024, 1, 3))
    with pytest.raises(ValueError):
        historical.validate_candles([["2024-01-02T00:00:00+0530", 100, 99, 90, 105, 10]], date(2024, 1, 1), date(2024, 1, 3))
    with pytest.raises(ValueError):
        historical.validate_candles([["2024-01-02T00:00:00", 100, 110, 90, 105, 10]], date(2024, 1, 1), date(2024, 1, 3))
    assert len(list(historical.chunks(date(2020, 1, 1), date(2026, 1, 1)))) == 2


def test_historical_retries_transient_broker_failure(monkeypatch):
    monkeypatch.setattr(historical.kite, '_current_token', lambda: 'test-token')
    monkeypatch.setattr(historical.time, 'sleep', lambda _: None)
    calls = []
    def get(url, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, request=httpx.Request('GET', url))
        return httpx.Response(200, json={'status': 'success', 'data': {'candles': [['2024-01-02T00:00:00+0530', 100, 110, 90, 105, 1000]]}}, request=httpx.Request('GET', url))
    monkeypatch.setattr(historical.httpx, 'get', get)
    assert len(historical.fetch_daily(1, date(2024, 1, 1), date(2024, 1, 3))) == 1
    assert len(calls) == 2


def test_ingest_audit_and_coverage(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'history.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    with engine.begin() as conn:
        sid = conn.execute(main.instrument_snapshots.insert().values(source="kite", record_count=1)).inserted_primary_key[0]
        iid = conn.execute(main.instruments.insert().values(snapshot_id=sid, exchange="NSE", symbol="ABC", name="Example", instrument_token=1, exchange_token="1", tick_size="0.05", lot_size=1)).inserted_primary_key[0]
        uid = conn.execute(main.universe_snapshots.insert().values(source_url="https://example.com", content_sha256="a" * 64, index_code="nifty50")).inserted_primary_key[0]
        conn.execute(main.universe_members.insert().values(snapshot_id=uid, symbol="ABC", isin="INE000000001", name="Example", industry="Industry", series="EQ", instrument_id=iid))
    values = historical.validate_candles([["2024-01-02T00:00:00+0530", 100, 110, 90, 105, 1000]], date(2024, 1, 1), date(2024, 1, 3))
    monkeypatch.setattr(historical, "fetch_daily", lambda *args: values)
    client = TestClient(main.app)
    headers = {"origin": "http://localhost:5173"}
    payload = {"symbol": "ABC", "start_date": "2024-01-01", "end_date": "2024-01-03"}
    assert client.post('/api/v1/history/daily/ingest', json=payload).status_code == 403
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json=payload).json()["candle_count"] == 1
    result = client.get('/api/v1/history/daily/coverage').json()['coverage'][0]['latest_run']
    assert result['candidate_weekday_count'] == 2 and result['analysis_ready'] is False
    assert result['adjustment_basis'] == 'provider_adjusted_unverified'
    monkeypatch.setattr(historical, 'fetch_daily', lambda *args: (_ for _ in ()).throw(HTTPException(502, 'unavailable')))
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json=payload).status_code == 502
    assert client.get('/api/v1/history/daily/coverage').json()['coverage'][0]['latest_run']['status'] == 'failed'
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(main.historical_prices)) == 1
    engine.dispose()
