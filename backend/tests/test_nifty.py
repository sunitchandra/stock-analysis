import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from app import main, nifty


def test_source_validation(monkeypatch):
    header = 'Company Name,Industry,Symbol,Series,ISIN Code\n'
    csv_text = header + ''.join(f'Company {i},Industry,SYM{i},EQ,INE{i:09d}\n' for i in range(50))
    monkeypatch.setattr(nifty.httpx, 'get', lambda url, **kwargs: httpx.Response(200, text=csv_text, request=httpx.Request('GET', url)))
    rows, digest = nifty.fetch_constituents()
    assert len(rows) == 50 and len(digest) == 64
    monkeypatch.setattr(nifty.httpx, 'get', lambda url, **kwargs: httpx.Response(200, text='<html>blocked</html>', request=httpx.Request('GET', url)))
    with pytest.raises(HTTPException) as exc:
        nifty.fetch_constituents()
    assert exc.value.status_code == 502


def test_snapshot_mapping_and_failed_sync_keeps_previous(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'universe.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as connection:
        sid = connection.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        connection.execute(main.instruments.insert().values(snapshot_id=sid, exchange='NSE', symbol='ABC', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1))
    rows = [{'symbol': 'ABC', 'isin': 'INE000000001', 'name': 'Example', 'industry': 'Industry', 'series': 'EQ'}, {'symbol': 'MISSING', 'isin': 'INE000000002', 'name': 'Other', 'industry': 'Industry', 'series': 'EQ'}]
    monkeypatch.setattr(nifty, 'fetch_constituents', lambda: (rows, 'a' * 64))
    client = TestClient(main.app)
    response = client.post('/api/v1/universe/nifty50/sync', headers={'origin': 'http://localhost:5173'})
    assert response.json()['symbol_matches'] == 1
    result = client.get('/api/v1/universe/nifty50').json()
    assert result['members'][0]['instrument_token'] == 123
    assert result['members'][1]['instrument_token'] is None
    monkeypatch.setattr(nifty, 'fetch_constituents', lambda: (_ for _ in ()).throw(HTTPException(502)))
    assert client.post('/api/v1/universe/nifty50/sync', headers={'origin': 'http://localhost:5173'}).status_code == 502
    assert len(client.get('/api/v1/universe/nifty50').json()['members']) == 2
    engine.dispose()


def test_indices_are_isolated_and_unknown_index_rejected(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'indices.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    def fetch(code):
        return ([{'symbol': code.upper(), 'isin': 'INE000000001', 'name': code, 'industry': 'Industry', 'series': 'EQ'}], 'a' * 64)
    monkeypatch.setattr(nifty, 'fetch_constituents', fetch)
    client = TestClient(main.app)
    headers = {'origin': 'http://localhost:5173'}
    assert client.post('/api/v1/universe/indices/nifty50/sync', headers=headers).status_code == 200
    assert client.post('/api/v1/universe/indices/nifty100/sync', headers=headers).status_code == 200
    assert client.get('/api/v1/universe/indices/nifty50').json()['members'][0]['symbol'] == 'NIFTY50'
    assert client.get('/api/v1/universe/indices/nifty100').json()['members'][0]['symbol'] == 'NIFTY100'
    assert client.get('/api/v1/universe/indices').json()['indices'][0]['count'] == 1
    assert client.post('/api/v1/universe/indices/unknown/sync', headers=headers).status_code == 404
    engine.dispose()
