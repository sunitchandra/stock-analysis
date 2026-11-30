from dataclasses import replace

import pandas as pd
import pytest

from app.swing_breakout import BreakoutConfig, ScreeningContext, screen_breakout


@pytest.fixture
def candles():
    index = pd.date_range('2024-01-01', periods=60, tz='Asia/Kolkata')
    closes = [100 + i * .2 for i in range(60)]
    closes[-1] = 112.2
    return pd.DataFrame({'open': closes, 'high': [x + .2 for x in closes], 'low': [x - .2 for x in closes], 'close': closes, 'volume': [1000] * 59 + [2000], 'is_complete': True}, index=index)


@pytest.fixture
def context():
    return ScreeningContext(data_eligible=True, data_fresh=True, liquidity_adequate=True, market_favorable=True, sector_favorable=True, relative_strength_positive=True)


def test_setup_requires_multiple_confirmations(candles, context):
    result = screen_breakout(candles, as_of=candles.index[-1], context=context)
    assert result.classification == 'RESEARCH SETUP' and not result.reasons
    assert result.resistance == pytest.approx(candles['high'].iloc[-21:-1].max())
    for field in context.__dataclass_fields__:
        result = screen_breakout(candles, as_of=candles.index[-1], context=replace(context, **{field: None}))
        assert result.classification == 'NO TRADE' and result.reasons


def test_no_trade_on_low_volume_and_extended_breakout(candles, context):
    low_volume = candles.copy()
    low_volume.iloc[-1, low_volume.columns.get_loc('volume')] = 1000
    assert 'Volume confirmation not met' in screen_breakout(low_volume, as_of=low_volume.index[-1], context=context).reasons
    extended = candles.copy()
    extended.loc[extended.index[-1], ['open', 'high', 'low', 'close']] = [120, 121, 119, 120]
    assert 'Breakout is too extended' in screen_breakout(extended, as_of=extended.index[-1], context=context).reasons


def test_no_trade_on_short_history_and_future_bar(candles, context):
    short = candles.iloc[:10]
    assert screen_breakout(short, as_of=short.index[-1], context=context).classification == 'NO TRADE'
    with pytest.raises(ValueError):
        screen_breakout(candles, as_of=candles.index[-2], context=context)
    with pytest.raises(ValueError):
        BreakoutConfig(max_extension=float('nan'))


def test_future_bar_does_not_change_previous_result(candles, context):
    original = screen_breakout(candles.iloc[:-1], as_of=candles.index[-2], context=context)
    changed = candles.copy()
    changed.iloc[-1, changed.columns.get_loc('high')] = 500
    assert screen_breakout(changed.iloc[:-1], as_of=changed.index[-2], context=context) == original
