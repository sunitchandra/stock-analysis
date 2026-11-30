import pandas as pd
import pytest
from app.backtest import SimulationConfig, simulate


def frame():
    index = pd.date_range('2024-01-01', periods=3, tz='UTC')
    return pd.DataFrame({'open':[100,100,100], 'high':[101,112,101], 'low':[99,94,99], 'close':[100,100,100], 'volume':[10,10,10], 'is_complete':[True]*3}, index=index)


def test_next_open_entry_and_conservative_intrabar_collision():
    candles = frame()
    signals = pd.Series([True, False, False], index=candles.index)
    config = SimulationConfig(.05,.10,.001,.001,5)
    trades = simulate(candles, signals, as_of=candles.index[-1], config=config)
    assert len(trades) == 1 and trades[0]['entry_time'] == candles.index[1]
    assert trades[0]['reason'] == 'stop' and trades[0]['net_pnl'] < 0


def test_no_future_signal_execution_and_reject_unaligned_signals():
    candles = frame()
    config = SimulationConfig(.05,.10,.001,.001,5)
    assert simulate(candles, pd.Series([False, False, True], index=candles.index), as_of=candles.index[-1], config=config) == []
    with pytest.raises(ValueError):
        simulate(candles, pd.Series([True]), as_of=candles.index[-1], config=config)
