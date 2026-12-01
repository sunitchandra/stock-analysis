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


def test_price_review_flags_observations_without_assigning_causes():
    candles = historical.validate_candles([
        ["2024-01-02T00:00:00+0530", 100, 105, 95, 100, 100],
        ["2024-01-05T00:00:00+0530", 80, 90, 75, 85, 0],
        ["2024-01-08T00:00:00+0530", 86, 90, 85, 88, 100],
    ], date(2024, 1, 1), date(2024, 1, 8))
    review = historical.review_price_discontinuities(candles)
    assert review["large_open_changes"] == [{"date": date(2024, 1, 5), "previous_date": date(2024, 1, 2), "change": -.2}]
    assert review["zero_volume_dates"] == [date(2024, 1, 5)]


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
    review = client.get(f"/api/v1/history/daily/{result['id']}/review").json()
    assert review['identity_comparison'] == 'reference_unavailable' and review['analysis_ready'] is False
    assert review['calendar_review'] is None
    assert review['reference_imports']['corporate_actions'] is None
    assert review['stored_candle_count'] == review['recorded_candle_count'] == 1
    securities = 'SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nABC,Example,EQ,INE000000001\n'
    actions = 'SYMBOL,COMPANY NAME,SERIES,PURPOSE,EX-DATE,RECORD DATE\nABC,Example,EQ,Bonus 1:1,02-Jan-2024,-\nABC,Example,EQ,Dividend,05-Jan-2024,-\nOLD,Example,BE,Dividend,01-Jan-2024,-\nOLD,Example,EQ,Dividend,03-Jan-2024,-\n'
    changes = 'NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nExample,OLD,ABC,02-Jan-2024\n'
    for kind, content in [('securities', securities), ('corporate_actions', actions), ('symbol_changes', changes)]:
        assert client.post(f'/api/v1/reference/{kind}/import', headers=headers, json={'csv_text': content}).status_code == 200
    assert client.post('/api/v1/reference/corporate_actions/import', headers=headers, json={'csv_text': actions}).status_code == 200
    review = client.get(f"/api/v1/history/daily/{result['id']}/review").json()
    assert review['identity_comparison'] == 'matched' and review['analysis_ready'] is False
    assert review['corporate_action_count'] == 1 and review['corporate_actions'][0]['possible_category'] == 'possible_bonus'
    assert len(review['corporate_actions'][0]['sources']) == 2
    assert review['corporate_action_scope']['earliest_event'] == '2024-01-01'
    assert review['corporate_action_scope']['latest_event'] == '2024-01-05'
    assert review['corporate_action_scope']['coverage'] == 'unknown'
    assert review['prior_symbol_review']['candidate_count'] == 1
    assert review['prior_symbol_review']['candidates'][0]['symbol'] == 'OLD'
    assert review['prior_symbol_review']['candidates'][0]['series'] == 'BE'
    assert review['prior_symbol_review']['identity_verified'] is False
    assert review['symbol_change_count'] == 1 and review['symbol_changes'][0]['old_symbol'] == 'OLD'
    calendar_csv = 'DATE,SESSION_TYPE\n2024-01-01,CLOSED\n2024-01-02,TRADING\n2024-01-03,SPECIAL\n'
    assert client.post('/api/v1/calendar/nse/import', headers=headers, json={'source_reference':'Test source', 'csv_text':calendar_csv}).status_code == 200
    calendar = client.get(f"/api/v1/history/daily/{result['id']}/review").json()['calendar_review']
    assert calendar['missing_session_candidates'] == ['2024-01-03'] and calendar['source_verified'] is False
    assessment = client.get('/api/v1/research/data-assessment', params={'index_code':'nifty50'}).json()
    assert assessment['analysis_ready'] is False
    assert assessment['items'][0]['missing_candidates'] == 1
    assert assessment['items'][0]['assessment'] == 'REVIEW REQUIRED'
    assert assessment['items'][0]['backtest_readiness'] == 'blocked_unverified_history'
    assert assessment['items'][0]['reported_actions'] == 1
    assert client.get('/api/v1/history/daily/99999/review').status_code == 404
    monkeypatch.setattr(historical, 'fetch_daily', lambda *args: (_ for _ in ()).throw(HTTPException(502, 'unavailable')))
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json=payload).status_code == 502
    assert client.get('/api/v1/history/daily/coverage').json()['coverage'][0]['latest_run']['status'] == 'failed'
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(main.historical_prices)) == 1
    engine.dispose()


def test_multiple_indices_reuse_only_matching_covered_history(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'indices.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as conn:
        snap = conn.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        instrument = conn.execute(main.instruments.insert().values(snapshot_id=snap, exchange='NSE', symbol='ABC', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1)).inserted_primary_key[0]
        for code in ('nifty50', 'nifty100', 'niftynext50', 'niftymidcap150', 'niftysmallcap250'):
            snapshot = conn.execute(main.universe_snapshots.insert().values(index_code=code, source_url='https://example.com', content_sha256='a' * 64)).inserted_primary_key[0]
            conn.execute(main.universe_members.insert().values(snapshot_id=snapshot, symbol='ABC', isin='INE000000001', name='Example', industry='Industry', series='EQ', instrument_id=instrument))
    calls = []
    def fetch(token, start, end):
        calls.append((token, start, end))
        return historical.validate_candles([["2024-01-02T00:00:00+0530", 100, 110, 90, 105, 1000]], start, end)
    monkeypatch.setattr(historical, 'fetch_daily', fetch)
    client = TestClient(main.app)
    headers = {'origin': 'http://localhost:5173'}
    payload = {'symbol': 'ABC', 'index_code': 'nifty50', 'start_date': '2024-01-01', 'end_date': '2024-01-03', 'reuse_existing': True}
    first = client.post('/api/v1/history/daily/ingest', headers=headers, json=payload).json()
    assert first['reused'] is False
    for code in ('nifty100', 'niftynext50', 'niftymidcap150', 'niftysmallcap250'):
        response = client.post('/api/v1/history/daily/ingest', headers=headers, json={**payload, 'index_code': code}).json()
        assert response['reused'] is True and response['run_id'] == first['run_id']
        coverage = client.get('/api/v1/history/daily/coverage', params={'index_code': code}).json()
        assert coverage['coverage'][0]['latest_run']['id'] == first['run_id']
    assert len(calls) == 1
    assert client.get('/api/v1/history/daily/summary').json()['completed_stock_count'] == 1
    response = client.post('/api/v1/history/daily/ingest', headers=headers, json={**payload, 'index_code': 'nifty100', 'end_date': '2024-01-04'}).json()
    assert response['reused'] is False and len(calls) == 2
    response = client.post('/api/v1/history/daily/ingest', headers=headers, json={**payload, 'reuse_existing': False}).json()
    assert response['reused'] is False and len(calls) == 3
    assert client.get('/api/v1/history/daily/coverage', params={'index_code': 'unknown'}).status_code == 422
    assert client.post('/api/v1/history/daily/ingest', headers=headers, json={**payload, 'index_code': 'unknown'}).status_code == 422
    engine.dispose()
