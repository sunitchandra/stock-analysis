from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from app import kite, main


def test_quote_freshness_requires_explicit_offset():
    now = datetime(2024, 1, 2, 10, tzinfo=timezone.utc)
    assert kite.quote_freshness('2024-01-02 15:29:00', now) == 'timezone_unverified'
    assert kite.quote_freshness('2024-01-02T15:29:00+05:30', now) == 'recent'
    assert kite.quote_freshness('2024-01-02T09:00:00Z', now) == 'stale'
    assert kite.quote_freshness('2024-01-02T10:01:00Z', now) == 'future'
    assert kite.quote_freshness(None, now) == 'unverified'


def test_detailed_quotes_preserve_missing_and_unqualified_data(monkeypatch):
    monkeypatch.setattr(kite, '_current_token', lambda: 'private')
    monkeypatch.setattr(kite, '_last_quote_request', 0.0)
    def get(url, **kwargs):
        return httpx.Response(200, json={'status': 'success', 'data': {'NSE:ABC': {'last_price': 100, 'timestamp': '2024-01-01 10:00:00', 'last_trade_time': '2024-01-01 09:59:00'}}}, request=httpx.Request('GET', url))
    monkeypatch.setattr(kite.httpx, 'get', get)
    result = TestClient(main.app).post('/api/v1/integrations/kite/quotes/detailed', headers={'origin': 'http://localhost:5173'}, json={'instruments': ['NSE:ABC', 'NSE:DEF']}).json()
    assert result['quotes']['NSE:ABC']['freshness'] == 'timezone_unverified'
    assert result['quotes']['NSE:ABC']['last_trade_time'] == '2024-01-01 09:59:00'
    assert result['quotes']['NSE:DEF']['freshness'] == 'unavailable'
    assert 'private' not in str(result)


def test_orders_keep_unknown_and_interim_statuses_without_cash_assumption(monkeypatch):
    monkeypatch.setattr(kite, '_get_broker_data', lambda path: [
        {'status': 'COMPLETE', 'tradingsymbol': 'DONE', 'pending_quantity': 0},
        {'status': 'CANCEL PENDING', 'tradingsymbol': 'ABC', 'pending_quantity': 1},
        {'status': 'NEW STATE', 'tradingsymbol': 'DEF'},
        {'status': None, 'tradingsymbol': 'GHI'},
    ])
    result = TestClient(main.app).get('/api/v1/integrations/kite/orders/review').json()
    assert [row['tradingsymbol'] for row in result['orders']] == ['ABC', 'DEF', 'GHI']
    assert result['cash_commitment'] is None


def test_gtt_review_includes_active_triggered_and_unknown_without_creating_orders(monkeypatch):
    calls = []
    def fetch(path):
        calls.append(path)
        return [
            {'status': 'active', 'type': 'single', 'condition': {'exchange': 'NSE', 'tradingsymbol': 'ABC'}, 'orders': [{'transaction_type': 'BUY', 'quantity': 2, 'product': 'CNC'}]},
            {'status': 'triggered', 'condition': {}, 'orders': []},
            {'status': None},
            {'status': 'expired'},
        ]
    monkeypatch.setattr(kite, '_get_broker_data', fetch)
    result = TestClient(main.app).get('/api/v1/integrations/kite/gtt/review').json()
    assert calls == ['/gtt/triggers']
    assert len(result['triggers']) == 3 and result['cash_commitment'] is None
    assert result['triggers'][0]['legs'][0]['quantity'] == 2
    assert result['triggers'][1]['details_complete'] is False
    assert result['triggers'][2]['status'] is None
