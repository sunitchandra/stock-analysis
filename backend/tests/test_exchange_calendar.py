from datetime import date
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from app import exchange_calendar, listing_evidence, main


def test_listing_evidence_separates_prelisting_candidates_and_detects_conflicts():
    candidates = [date(2023, 8, 18), date(2023, 8, 21), date(2023, 8, 22)]
    result = listing_evidence.classify_missing('NSE', 'INE758E01017', candidates, {date(2023, 8, 21)})
    assert result['pre_listing_candidates'] == [date(2023, 8, 18)]
    assert result['missing_session_candidates'] == candidates[1:]
    assert result['listing_evidence']['source'].startswith('https://nsearchives.nseindia.com/')
    conflict = listing_evidence.classify_missing('NSE', 'INE758E01017', candidates, {date(2023, 8, 18)})
    assert conflict['listing_conflict'] and conflict['missing_session_candidates'] == candidates
    unknown = listing_evidence.classify_missing('BSE', 'INE758E01017', candidates, set())
    assert unknown['listing_evidence'] is None and unknown['missing_session_candidates'] == candidates


def test_calendar_requires_explicit_every_day_and_distinguishes_special():
    text = 'DATE,SESSION_TYPE\n2024-01-05,TRADING\n2024-01-06,SPECIAL\n2024-01-07,CLOSED\n'
    days, digest = exchange_calendar.parse_calendar(text)
    result = exchange_calendar.compare_sessions(days, {date(2024,1,5), date(2024,1,7)}, date(2024,1,5), date(2024,1,7))
    assert len(digest) == 64
    assert result['missing_session_candidates'] == [date(2024,1,6)]
    assert result['closed_dates_with_candles'] == [date(2024,1,7)]
    assert result['source_verified'] is False
    with pytest.raises(HTTPException):
        exchange_calendar.parse_calendar('DATE,SESSION_TYPE\n2024-01-05,TRADING\n2024-01-07,CLOSED\n')
    with pytest.raises(HTTPException):
        exchange_calendar.parse_calendar('DATE,SESSION_TYPE\n2024-01-05,MOCK\n')


def test_calendar_import_requires_origin_and_preserves_source(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'calendar.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    client = TestClient(main.app)
    payload = {'source_reference':'Example circular', 'csv_text':'DATE,SESSION_TYPE\n2024-01-05,TRADING\n2024-01-06,CLOSED\n'}
    assert client.post('/api/v1/calendar/nse/import', json=payload).status_code == 403
    response = client.post('/api/v1/calendar/nse/import', headers={'origin':'http://localhost:5173'}, json=payload)
    assert response.status_code == 200 and response.json()['source_verified'] is False
    latest = client.get('/api/v1/calendar/nse').json()
    assert latest['latest_import']['source_reference'] == 'Example circular' and not latest['source_verified']
    engine.dispose()


def test_generated_calendar_keeps_weekend_sessions_unknown():
    content, source = exchange_calendar.provisional_nse_csv(date(2023,11,10), date(2023,11,13))
    days, _ = exchange_calendar.parse_calendar(content)
    by_date = {row['session_date']:row['session_type'] for row in days}
    assert by_date[date(2023,11,12)] == 'UNKNOWN'
    assert '5.7.0' in source and 'provisional' in source
    result = exchange_calendar.compare_sessions(days, set(), date(2023,11,10), date(2023,11,13))
    assert result['calendar_days_unknown'] == 2 and result['calendar_days_covered'] == 2


def test_generation_stays_within_documented_package_coverage():
    with pytest.raises(ValueError):
        exchange_calendar.provisional_nse_csv(date(2027,1,1), date(2027,1,2))
