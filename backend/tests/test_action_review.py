from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import action_review, main


def test_category_labels_are_conservative():
    assert action_review.possible_category('Bonus 1:1') == 'possible_bonus'
    assert action_review.possible_category('Face Value Split (Sub-Division)') == 'possible_split_or_consolidation'
    assert action_review.possible_category('Interim Dividend') == 'possible_dividend'
    assert action_review.possible_category('Bonus and dividend') == 'multiple_possible_events'
    assert action_review.possible_category('Board meeting') == 'unclassified'


def test_observed_closes_do_not_claim_adjustments():
    rows = [{'candle_date':date(2024,1,2), 'close':Decimal('100')}, {'candle_date':date(2024,1,4), 'close':Decimal('50')}]
    result = action_review.surrounding_closes(date(2024,1,3), rows)
    assert result['before_date'] == date(2024,1,2) and result['after_date'] == date(2024,1,4)
    assert result['change_percent'] == -50
    assert action_review.surrounding_closes(date(2024,1,1), rows)['change_percent'] is None


def test_duplicate_action_imports_preserve_provenance_without_double_counting():
    common = {'symbol':'ABC', 'series':'EQ', 'purpose':'Bonus 1:1', 'ex_date':date(2024,1,3), 'record_date':None, 'imported_at':'2024-01-05', 'source_url':'https://example.com'}
    rows = [{**common, 'import_id':1, 'sha256':'a'*64}, {**common, 'import_id':2, 'sha256':'b'*64}]
    result = action_review.merge_candidates(rows, [])
    assert len(result) == 1 and [source['import_id'] for source in result[0]['sources']] == [1, 2]
    assert result[0]['observed_closes']['change_percent'] is None


def test_prior_symbol_windows_are_bounded_and_ambiguous_links_are_not_followed():
    changes = [{'old_symbol':'OLD', 'new_symbol':'MID', 'effective_date':date(2022,1,1)}, {'old_symbol':'MID', 'new_symbol':'NEW', 'effective_date':date(2024,1,1)}]
    result = action_review.prior_symbol_windows('NEW', changes, date(2021,1,1), date(2025,1,1))
    assert [(w['symbol'], w['from'], w['before']) for w in result['windows']] == [('MID', date(2022,1,1), date(2024,1,1)), ('OLD', date(2021,1,1), date(2022,1,1))]
    ambiguous = action_review.prior_symbol_windows('NEW', changes + [{'old_symbol':'OTHER', 'new_symbol':'NEW', 'effective_date':date(2023,1,1)}], date(2021,1,1), date(2025,1,1))
    assert not ambiguous['windows'] and ambiguous['warning']


def test_review_only_matches_current_symbols_and_history_window(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'actions.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as connection:
        instruments_id = connection.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        instrument_id = connection.execute(main.instruments.insert().values(snapshot_id=instruments_id, exchange='NSE', symbol='ABC', name='Example', instrument_token=123, exchange_token='1', tick_size='0.05', lot_size=1)).inserted_primary_key[0]
        universe_id = connection.execute(main.universe_snapshots.insert().values(index_code='nifty50', source_url='https://example.com', content_sha256='a'*64)).inserted_primary_key[0]
        member_id = connection.execute(main.universe_members.insert().values(snapshot_id=universe_id, symbol='ABC', isin='INE000000001', name='Example', industry='Industry', series='EQ', instrument_id=instrument_id)).inserted_primary_key[0]
        connection.execute(main.history_runs.insert().values(universe_member_id=member_id, symbol='ABC', isin='INE000000001', instrument_token=123, interval='day', requested_from=date(2024, 1, 1), requested_to=date(2024, 12, 31), source='kite', adjustment_basis='provider_adjusted_unverified', status='complete'))
    client = TestClient(main.app)
    headers = {'origin':'http://localhost:5173'}
    security_csv = 'SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nABC,Example,EQ,INE000000001\n'
    action_csv = 'SYMBOL,COMPANY NAME,SERIES,PURPOSE,EX-DATE,RECORD DATE\nABC,Example,EQ,Bonus 1:1,01-Jun-2024,-\nOLD,Other,EQ,Dividend,01-Jun-2024,-\n'
    assert client.post('/api/v1/reference/securities/import', headers=headers, json={'csv_text':security_csv}).status_code == 200
    assert client.post('/api/v1/reference/corporate_actions/import', headers=headers, json={'csv_text':action_csv}).status_code == 200
    items = client.get('/api/v1/reference/corporate_actions/records').json()['items']
    matched = next(item for item in items if item['symbol'] == 'ABC')
    unmatched = next(item for item in items if item['symbol'] == 'OLD')
    assert matched['possible_category'] == 'possible_bonus'
    assert matched['identity_match'] == 'current_symbol_candidate' and matched['history_overlap'] is True
    assert matched['review_status'] == 'unverified'
    assert unmatched['candidate_isin'] is None and unmatched['history_overlap'] is None
    engine.dispose()
