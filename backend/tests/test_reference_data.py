import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import main, reference_data


def test_reference_csv_validation():
    securities = 'SYMBOL,NAME OF COMPANY, SERIES, ISIN NUMBER\nABC,Example,EQ,INE000000001\n'
    rows, digest = reference_data.parse_csv('securities', securities)
    assert rows[0]['isin'] == 'INE000000001' and len(digest) == 64
    changes = 'NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nExample,OLD,ABC,01-JAN-2024\n'
    assert reference_data.parse_csv('symbol_changes', changes)[0][0]['old_symbol'] == 'OLD'
    short_year = 'NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nExample,OLD,ABC,30-Oct-19\n'
    assert reference_data.parse_csv('symbol_changes', short_year)[0][0]['effective_date'].isoformat() == '2019-10-30'
    missing_name = 'NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\n,OLD,ABC,19-Feb-25\n'
    assert reference_data.parse_csv('symbol_changes', missing_name)[0][0]['name'] == ''
    actions = 'SYMBOL,COMPANY NAME,SERIES,PURPOSE,EX-DATE,RECORD DATE\nABC,Example,EQ,Bonus 1:1,01-Jan-2024,-\n'
    assert reference_data.parse_csv('corporate_actions', actions)[0][0]['record_date'] is None
    with pytest.raises(HTTPException):
        reference_data.parse_csv('corporate_actions', '<html>not a csv</html>')
    with pytest.raises(HTTPException):
        reference_data.parse_csv('securities', securities + 'ABC,Duplicate,EQ,INE000000001\n')


def test_import_and_cross_reference(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'reference.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as conn:
        snap = conn.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        conn.execute(main.instruments.insert().values(snapshot_id=snap, exchange='NSE', symbol='NEW', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1))
        old_id = conn.execute(main.instruments.insert().values(snapshot_id=snap, exchange='NSE', symbol='OLD', name='Example', instrument_token=124, exchange_token='2', tick_size='0.05', lot_size=1)).inserted_primary_key[0]
        universe = conn.execute(main.universe_snapshots.insert().values(index_code='nifty50', source_url='https://example.com', content_sha256='a'*64)).inserted_primary_key[0]
        conn.execute(main.universe_members.insert().values(snapshot_id=universe, symbol='OLD', isin='INE000000001', name='Example', industry='Industry', series='EQ', instrument_id=old_id))
    client = TestClient(main.app)
    csv_text = 'SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nNEW,Example,EQ,INE000000001\n'
    assert client.post('/api/v1/reference/securities/import', json={'csv_text':csv_text}).status_code == 403
    response = client.post('/api/v1/reference/securities/import', headers={'origin':'http://localhost:5173'}, json={'csv_text':csv_text})
    assert response.status_code == 200 and response.json()['source_verified'] is False
    item = client.get('/api/v1/reference/identity').json()['items'][0]
    assert item['status'] == 'symbol_changed' and item['nse_symbol'] == 'NEW' and item['kite_token'] == 123
    history = client.post('/api/v1/history/daily/ingest', headers={'origin':'http://localhost:5173'}, json={'symbol':'OLD','start_date':'2024-01-01','end_date':'2024-01-03'})
    assert history.status_code == 409
    assert client.post('/api/v1/reference/securities/import', headers={'origin':'http://localhost:5173'}, json={'csv_text':'invalid'}).status_code == 422
    assert client.get('/api/v1/reference/identity').json()['items'][0]['status'] == 'symbol_changed'
    changes = 'NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nExample,OLD,NEW,01-JAN-2024\n'
    assert client.post('/api/v1/reference/symbol_changes/import', headers={'origin':'http://localhost:5173'}, json={'csv_text':changes}).status_code == 200
    assert client.get('/api/v1/reference/symbol_changes/records', params={'search':'OLD'}).json()['total'] == 1
    engine.dispose()


def test_non_eq_series_requires_review(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'series.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as conn:
        snap = conn.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        instrument = conn.execute(main.instruments.insert().values(snapshot_id=snap, exchange='NSE', symbol='ABC', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1)).inserted_primary_key[0]
        universe = conn.execute(main.universe_snapshots.insert().values(index_code='nifty50', source_url='https://example.com', content_sha256='a'*64)).inserted_primary_key[0]
        conn.execute(main.universe_members.insert().values(snapshot_id=universe, symbol='ABC', isin='INE000000001', name='Example', industry='Industry', series='EQ', instrument_id=instrument))
    client = TestClient(main.app)
    headers = {'origin':'http://localhost:5173'}
    csv_text = 'SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nABC,Example,BE,INE000000001\n'
    assert client.post('/api/v1/reference/securities/import', headers=headers, json={'csv_text':csv_text}).status_code == 200
    item = client.get('/api/v1/reference/identity').json()['items'][0]
    assert item['status'] == 'series_changed' and item['nse_series'] == 'BE' and item['index_series'] == 'EQ'
    member = client.get('/api/v1/universe/nifty50').json()['members'][0]
    assert member['identity_status'] == 'review_required' and member['instrument_token'] is None
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json={'symbol':'ABC','start_date':'2024-01-01','end_date':'2024-01-03'}).status_code == 409
    actions = 'SYMBOL,COMPANY NAME,SERIES,PURPOSE,EX-DATE,RECORD DATE\nABC,Example,BE,Dividend,01-Jun-2024,-\n'
    assert client.post('/api/v1/reference/corporate_actions/import', headers=headers, json={'csv_text':actions}).status_code == 200
    action = client.get('/api/v1/reference/corporate_actions/records').json()['items'][0]
    assert action['identity_match'] == 'current_symbol_candidate' and action['review_status'] == 'unverified'
    engine.dispose()


def test_manual_import_preserves_provided_source_and_does_not_invent_one(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'source.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    client = TestClient(main.app)
    headers = {'origin':'http://localhost:5173'}
    csv_text = 'SYMBOL,COMPANY NAME,SERIES,PURPOSE,EX-DATE\nABC,Example,EQ,Dividend,01-Jun-2024\n'
    response = client.post('/api/v1/reference/corporate_actions/import', headers=headers, json={'csv_text':csv_text, 'source_reference':'Example vendor dataset v1'})
    assert response.status_code == 200 and response.json()['source_verified'] is False
    assert client.get('/api/v1/reference/status').json()['corporate_actions']['source_url'] == 'Example vendor dataset v1'
    assert client.post('/api/v1/reference/corporate_actions/import', headers=headers, json={'csv_text':csv_text}).status_code == 200
    assert client.get('/api/v1/reference/status').json()['corporate_actions']['source_url'] == 'User-supplied file; source not specified'
    engine.dispose()


def test_be_series_kite_suffix_is_provisional_and_flagged(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'be.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as conn:
        snap = conn.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        conn.execute(main.instruments.insert().values(snapshot_id=snap, exchange='NSE', symbol='ABC-BE', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1))
        universe = conn.execute(main.universe_snapshots.insert().values(index_code='nifty50', source_url='https://example.com', content_sha256='a'*64)).inserted_primary_key[0]
        conn.execute(main.universe_members.insert().values(snapshot_id=universe, symbol='ABC', isin='INE000000001', name='Example', industry='Industry', series='BE'))
    client = TestClient(main.app)
    headers = {'origin':'http://localhost:5173'}
    csv_text = 'SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nABC,Example,BE,INE000000001\n'
    assert client.post('/api/v1/reference/securities/import', headers=headers, json={'csv_text':csv_text}).status_code == 200
    item = client.get('/api/v1/reference/identity').json()['items'][0]
    assert item['status'] == 'trade_for_trade_review' and item['kite_symbol'] == 'ABC-BE' and item['kite_token'] == 123
    member = client.get('/api/v1/universe/nifty50').json()['members'][0]
    assert member['identity_status'] == 'trade_for_trade_review' and member['kite_symbol'] == 'ABC-BE' and member['instrument_token'] == 123
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json={'symbol':'ABC','start_date':'2024-01-01','end_date':'2024-01-03'}).status_code == 404
    engine.dispose()
