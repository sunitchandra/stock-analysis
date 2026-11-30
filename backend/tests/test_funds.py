import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import kite, main


def test_kite_funds_are_validated_without_assuming_cash_buying_power(monkeypatch):
    monkeypatch.setattr(kite, '_current_token', lambda: 'private')
    data = {'enabled': True, 'net': 2000, 'available': {'cash': 1500, 'live_balance': 2000, 'collateral': 500}}
    monkeypatch.setattr(kite.httpx, 'get', lambda url, **kwargs: httpx.Response(200, json={'status': 'success', 'data': data}, request=httpx.Request('GET', url)))
    result = kite.fetch_equity_funds()
    assert result['net'] == '2000' and result['cash'] == '1500' and result['collateral'] == '500'
    data['available']['live_balance'] = None
    with pytest.raises(HTTPException) as exc:
        kite.fetch_equity_funds()
    assert exc.value.status_code == 502


def test_funds_are_only_refreshed_on_request_and_failures_preserve_snapshot(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'funds.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    calls = []
    def fetch():
        calls.append(1)
        return {'enabled': True, 'net': '2000', 'cash': '1500', 'live_balance': '2000', 'collateral': '500', 'retrieved_at': '2024-01-01T00:00:00+00:00'}
    monkeypatch.setattr(kite, 'fetch_equity_funds', fetch)
    client = TestClient(main.app)
    assert client.get('/api/v1/funds/latest').json()['snapshot'] is None and not calls
    assert client.post('/api/v1/funds/refresh').status_code == 403
    assert client.post('/api/v1/funds/refresh', headers={'origin': 'http://localhost:5173'}).status_code == 200
    assert client.get('/api/v1/funds/latest').json()['snapshot']['cash'] == '1500' and len(calls) == 1
    assert client.get('/api/v1/research/readiness').json()['checks']['funds_snapshot'] == 'available_unverified'
    monkeypatch.setattr(kite, 'fetch_equity_funds', lambda: (_ for _ in ()).throw(HTTPException(502, 'unavailable')))
    assert client.post('/api/v1/funds/refresh', headers={'origin': 'http://localhost:5173'}).status_code == 502
    assert client.get('/api/v1/funds/latest').json()['snapshot']['cash'] == '1500'
    engine.dispose()
