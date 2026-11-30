from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import main, research_readiness


NOW = datetime(2024, 1, 10, 10, tzinfo=timezone.utc)


def test_missing_and_stale_portfolio_fail_closed():
    missing = research_readiness.inspect_portfolio(None, as_of=NOW)
    assert missing['snapshot_status'] == 'missing' and not missing['portfolio_ready']
    stale = research_readiness.inspect_portfolio({'retrieved_at': NOW - timedelta(minutes=31), 'holdings': [], 'positions': []}, as_of=NOW)
    assert stale['snapshot_status'] == 'stale' and not stale['portfolio_ready']
    assert 'Available cash is unavailable' in stale['reasons']
    assert 'Holding price freshness is unverified' in stale['reasons']
    future = research_readiness.inspect_portfolio({'retrieved_at': NOW + timedelta(seconds=1), 'holdings': [], 'positions': []}, as_of=NOW)
    assert future['snapshot_status'] == 'future'
    with pytest.raises(ValueError):
        research_readiness.inspect_portfolio(None, as_of=NOW.replace(tzinfo=None))


def test_holdings_duplicates_missing_details_and_positions_are_flagged():
    row = {'isin': 'INE000000001', 'quantity': 2, 't1_quantity': 0, 'last_price': 100, 'mtf': {'quantity': 0}}
    snapshot = {'retrieved_at': NOW, 'holdings': [row, row, {'isin': None, 'quantity': None, 't1_quantity': 0, 'last_price': None}], 'positions': [{'quantity': 1}]}
    result = research_readiness.inspect_portfolio(snapshot, as_of=NOW)
    assert result['snapshot_status'] == 'recent' and not result['portfolio_ready']
    assert 'Holding security identity is missing or duplicated' in result['reasons']
    assert 'Holding quantity is missing or invalid' in result['reasons']
    assert 'Margin-funded holdings need reconciliation' in result['reasons']
    assert 'Open positions need reconciliation with holdings' in result['reasons']


def test_position_matches_are_only_provisional_and_never_merged():
    row = {'isin': 'INE000000001', 'tradingsymbol': 'ABC', 'exchange': 'NSE', 'quantity': 2, 't1_quantity': 0, 'last_price': 100, 'mtf': {'quantity': 0}}
    snapshot = {'retrieved_at': NOW, 'holdings': [row], 'positions': [{'tradingsymbol': 'ABC', 'exchange': 'NSE', 'quantity': 1}, {'tradingsymbol': 'DEF', 'exchange': 'BSE', 'quantity': -1}]}
    result = research_readiness.inspect_portfolio(snapshot, as_of=NOW)
    assert [item['match'] for item in result['position_comparisons']] == ['possible_overlap', 'unmatched']
    assert not result['portfolio_ready']


def test_readiness_endpoint_does_not_generate_recommendations(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'readiness.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    response = TestClient(main.app).get('/api/v1/research/readiness')
    assert response.status_code == 200
    data = response.json()
    assert data['recommendations_ready'] is False
    assert data['checks']['portfolio']['snapshot_status'] == 'missing'
    assert data['checks']['corporate_action_adjustments'] == 'unverified'
    engine.dispose()
