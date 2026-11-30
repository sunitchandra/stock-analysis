from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import main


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
    assert data['items'][0]['price_date'] == '2024-02-29'
    assert client.get('/api/v1/research/index-preview?index_code=other').status_code == 422
    engine.dispose()
