from datetime import date
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from app import historical, kite, main


def test_manual_benchmark_retrieval_and_failed_run_are_audited(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'benchmark.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(kite, 'resolve_nifty50_token', lambda: 123)
    candles = historical.validate_candles([['2024-01-02T00:00:00+0530', 100, 110, 90, 105, 0]], date(2024,1,1), date(2024,1,3))
    calls = []
    monkeypatch.setattr(historical, 'fetch_daily', lambda token, start, end: calls.append(token) or candles)
    client = TestClient(main.app)
    assert client.get('/api/v1/research/benchmark').json()['latest_run'] is None and not calls
    payload = {'start_date':'2024-01-01','end_date':'2024-01-03'}
    assert client.post('/api/v1/research/benchmark/refresh', json=payload).status_code == 403
    headers = {'origin':'http://localhost:5173'}
    result = client.post('/api/v1/research/benchmark/refresh', headers=headers, json=payload).json()
    assert result['candle_count'] == 1 and result['verified'] is False and calls == [123]
    assert client.get('/api/v1/research/benchmark').json()['latest_run']['status'] == 'complete'
    monkeypatch.setattr(historical, 'fetch_daily', lambda *args: (_ for _ in ()).throw(HTTPException(502, 'unavailable')))
    assert client.post('/api/v1/research/benchmark/refresh', headers=headers, json=payload).status_code == 502
    assert client.get('/api/v1/research/benchmark').json()['latest_run']['status'] == 'failed'
    engine.dispose()
