import pandas as pd
import pytest
from app.backtest import SimulationConfig, simulate, summarize_trades, chronological_segments, evaluate_breakout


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


def test_trade_summary_excludes_open_positions_and_handles_no_losses():
    summary = summarize_trades([{'net_pnl': 10, 'holding_bars': 3}, {'net_pnl': -5, 'holding_bars': 1}, {'net_pnl': None}])
    assert summary['closed_trades'] == 2 and summary['open_trades'] == 1
    assert summary['win_rate'] == .5 and summary['expectancy_per_share'] == 2.5 and summary['profit_factor'] == 2
    assert summary['average_holding_bars'] == 2
    assert summarize_trades([{'net_pnl': 10}])['profit_factor'] is None


def test_chronological_splits_do_not_execute_prior_segment_signal():
    candles = frame()
    signals = pd.Series([True, True, False], index=candles.index)
    config = SimulationConfig(.05, .10, .001, .001, 5)
    parts = chronological_segments(candles, signals, train_end=candles.index[0], validation_end=candles.index[1], as_of=candles.index[-1], config=config)
    assert all(part['summary']['closed_trades'] == 0 for part in parts.values())
    with pytest.raises(ValueError):
        chronological_segments(candles, signals, train_end=candles.index[1], validation_end=candles.index[0], as_of=candles.index[-1], config=config)


def test_breakout_evaluation_has_separate_segments_and_explicit_limitations():
    index = pd.date_range('2024-01-01', periods=120, tz='UTC')
    close = [100 + i * .1 for i in range(120)]
    candles = pd.DataFrame({'open':close, 'high':[x+.1 for x in close], 'low':[x-.1 for x in close], 'close':close, 'volume':[1000]*119+[2000], 'is_complete':True}, index=index)
    config = SimulationConfig(.05, .10, .001, .001, 5)
    report = evaluate_breakout(candles, train_end=index[59], validation_end=index[89], as_of=index[-1], config=config)
    assert report['research_only'] is True and report['strategy_version'] == 'swing-breakout-preview-1'
    assert set(report['segments']) == {'train', 'validation', 'test'}
    assert report['segments']['test']['summary']['closed_trades'] == 0
    assert any('fee' in limitation for limitation in report['limitations'])
