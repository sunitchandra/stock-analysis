from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
import pandas as pd

from app import main, research_preview


def test_validation_blockers_distinguish_unmet_technical_setup():
    passing = research_preview.validation_blockers('TECHNICAL CHECKS MET')
    failing = research_preview.validation_blockers('CHECKS NOT MET')
    assert len(failing) == len(passing) + 1
    assert 'Technical setup' in failing[0]
    assert any('backtesting' in reason for reason in passing)


def test_breakout_signal_matches_preview_and_is_causal():
    index = pd.date_range('2024-01-01', periods=70, tz='UTC')
    closes = [100 + i * .2 for i in range(70)]
    closes[-1] += .5
    frame = pd.DataFrame({'open': closes, 'high': [v+.2 for v in closes], 'low': [v-.2 for v in closes], 'close': closes, 'volume': [1000]*69 + [2000], 'is_complete': True}, index=index)
    signals = research_preview.breakout_signals(frame, as_of=index[-1])
    assert bool(signals.iloc[-1]) == (research_preview.preview(frame, as_of=index[-1])['status'] == 'TECHNICAL CHECKS MET')
    for end in (20, 50, 69):
        prefix = research_preview.breakout_signals(frame.iloc[:end], as_of=index[end-1])
        pd.testing.assert_series_equal(prefix, signals.iloc[:end])


def test_index_preview_is_unverified_and_never_produces_buy(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'preview.db').as_posix()}")
    main.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    with engine.begin() as conn:
        ins = conn.execute(main.instrument_snapshots.insert().values(source='kite', record_count=1)).inserted_primary_key[0]
        iid = conn.execute(main.instruments.insert().values(snapshot_id=ins, exchange='NSE', symbol='ABC', name='Example', instrument_token=1, exchange_token='1', tick_size='0.05', lot_size=1)).inserted_primary_key[0]
        uid = conn.execute(main.universe_snapshots.insert().values(source_url='https://example.com', content_sha256='a'*64, index_code='nifty50')).inserted_primary_key[0]
        member = conn.execute(main.universe_members.insert().values(snapshot_id=uid, symbol='ABC', isin='INE000000001', name='Example', industry='Industry', series='EQ', instrument_id=iid)).inserted_primary_key[0]
        run = conn.execute(main.history_runs.insert().values(universe_member_id=member, symbol='ABC', isin='INE000000001', instrument_token=1, interval='day', requested_from=date(2024,1,1), requested_to=date(2024,3,1), source='kite', adjustment_basis='unverified', status='complete', candle_count=60)).inserted_primary_key[0]
        for n in range(60):
            day = date(2024,1,1) + timedelta(days=n)
            close = 100 + n * .2 if n < 59 else 112.2
            conn.execute(main.historical_prices.insert().values(run_id=run, candle_date=day, source_timestamp=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc), open=close, high=close+.2, low=close-.2, close=close, volume=2000 if n == 59 else 1000))
    client = TestClient(main.app)
    data = client.get('/api/v1/research/index-preview?index_code=nifty50').json()
    assert data['research_only'] and data['items'][0]['status'] == 'TECHNICAL CHECKS MET'
    assert data['items'][0]['score'] == 4 and data['items'][0]['recommendation'] == 'NO TRADE'
    assert client.post('/api/v1/research/runs', json={'index_code':'nifty50'}).status_code == 403
    saved = client.post('/api/v1/research/runs', headers={'origin':'http://localhost:5173'}, json={'index_code':'nifty50'})
    assert saved.status_code == 200 and saved.json()['stock_count'] == 1
    saved_id = saved.json()['id']
    saved_result = client.get(f'/api/v1/research/runs/{saved_id}').json()
    assert saved_result['snapshot_id'] == uid and saved_result['result']['items'][0]['run_id'] == run
    assert saved_result['result']['items'][0]['recommendation'] == 'NO TRADE'
    assert client.get('/api/v1/research/runs?index_code=nifty50').json()['items'][0]['id'] == saved_id
    stock_history = client.get('/api/v1/research/stock-history', params={'index_code':'nifty50', 'symbol':'ABC'}).json()
    assert stock_history['total'] == 1 and stock_history['items'][0]['item']['recommendation'] == 'NO TRADE'
    assert stock_history['items'][0]['id'] == saved_id and stock_history['isin'] == 'INE000000001'
    page = client.get('/api/v1/research/stock-history', params={'index_code':'nifty50', 'symbol':'ABC', 'offset':1, 'limit':1}).json()
    assert page['total'] == 1 and page['items'] == []
    assert client.get('/api/v1/research/stock-history', params={'index_code':'nifty50', 'symbol':'UNKNOWN'}).status_code == 404
    assert client.get('/api/v1/research/runs/99999').status_code == 404
    single = client.get('/api/v1/research/index-preview', params={'index_code': 'nifty50', 'symbol': 'ABC'}).json()
    assert len(single['items']) == 1 and single['items'][0]['name'] == 'Example'
    assert single['items'][0]['industry'] == 'Industry'
    assert client.get('/api/v1/research/index-preview', params={'index_code': 'nifty50', 'symbol': 'UNKNOWN'}).json()['items'] == []
    assert len(data['items'][0]['validation_blockers']) == 5
    assert any('Entry, stop, target' in reason for reason in data['items'][0]['validation_blockers'])
    assert data['items'][0]['price_date'] == '2024-02-29'
    assert data['items'][0]['observations']['average_volume_20'] == 1050
    assert data['items'][0]['observations']['atr_14'] > 0
    checks = data['items'][0]['checks']
    assert checks[0]['values']['close'] == 112.2 and checks[0]['values']['ema_20'] > checks[0]['values']['ema_50']
    assert checks[1]['values']['rsi'] >= 50 and checks[2]['values']['relative_volume'] == 2
    assert checks[3]['values']['prior_high'] < checks[3]['values']['close']
    history = client.get('/api/v1/research/price-history', params={'index_code': 'nifty50', 'symbol': 'ABC'}).json()
    assert history['status'] == 'available' and history['research_only'] is True
    assert len(history['candles']) == 60 and history['candles'][-1]['close'] == 112.2
    assert history['candles'][18]['ema_20'] is None and history['candles'][19]['ema_20'] is not None
    assert history['candles'][-1]['sma_200'] is None
    assert client.get('/api/v1/research/price-history', params={'index_code': 'nifty50', 'symbol': 'UNKNOWN'}).status_code == 404
    with engine.begin() as conn:
        benchmark = conn.execute(main.benchmark_runs.insert().values(symbol='NSE:NIFTY 50', instrument_token=999, requested_from=date(2024,1,1), requested_to=date(2024,3,1), source='kite', status='complete', candle_count=60)).inserted_primary_key[0]
        for n in range(60):
            day = date(2024,1,1) + timedelta(days=n)
            close = 200 + n * .1
            conn.execute(main.benchmark_prices.insert().values(run_id=benchmark, candle_date=day, source_timestamp=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc), open=close, high=close+.2, low=close-.2, close=close, volume=0))
    compared = client.get('/api/v1/research/index-preview', params={'index_code':'nifty50', 'symbol':'ABC'}).json()['items'][0]
    assert compared['benchmark_status'] == 'calculated_unverified' and compared['relative_return'] > 0
    assert compared['benchmark_run_id'] == benchmark and compared['recommendation'] == 'NO TRADE'
    assert compared['benchmark_evidence']['period_to'] == '2024-02-29' and compared['benchmark_evidence']['stock_bars_in_window'] == 21
    assert compared['benchmark_evidence']['missing_benchmark_bars'] == 0
    with engine.begin() as conn:
        conn.execute(main.benchmark_prices.delete().where(main.benchmark_prices.c.run_id == benchmark, main.benchmark_prices.c.candle_date == date(2024,2,20)))
    compared = client.get('/api/v1/research/index-preview', params={'index_code':'nifty50', 'symbol':'ABC'}).json()['items'][0]
    assert compared['benchmark_status'] == 'insufficient_aligned_data' and compared['relative_return'] is None
    assert compared['benchmark_evidence']['missing_benchmark_bars'] == 1
    assert client.get(f'/api/v1/research/runs/{saved_id}').json()['result']['items'][0]['benchmark_status'] == 'unavailable'
    assert client.get('/api/v1/research/index-preview?index_code=other').status_code == 422
    engine.dispose()
