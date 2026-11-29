import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from app.indicators import IndicatorConfig, calculate_indicators


def candles(prices, volume=100):
    close = np.asarray(prices, dtype=float)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": volume, "is_complete": True}, index=pd.date_range('2024-01-01', periods=len(close), freq='D', tz='Asia/Kolkata'))


def test_warmup_wilder_rsi_atr_and_flat_market():
    frame = candles([10, 11, 12, 11, 12, 13])
    config = IndicatorConfig(rsi_period=3, atr_period=3)
    result = calculate_indicators(frame, as_of=frame.index[-1], config=config)
    assert result['rsi'].iloc[:3].isna().all()
    assert result['rsi'].iloc[3] == pytest.approx(66.6666666667)
    assert result['rsi'].iloc[4] == pytest.approx(77.7777777778)
    assert result['atr'].iloc[1] != result['atr'].iloc[1]
    assert result['atr'].iloc[2] == pytest.approx(2.0)
    flat = candles([10] * 20)
    values = calculate_indicators(flat, as_of=flat.index[-1])
    assert values['rsi'].iloc[-1] == 50.0
    assert values['accumulation_distribution'].iloc[-1] == 0.0


def test_moving_average_volume_bollinger_and_no_future_leakage():
    frame = candles(np.arange(10, 260, dtype=float))
    frame.iloc[-1, frame.columns.get_loc('volume')] = 200
    result = calculate_indicators(frame, as_of=frame.index[-1])
    assert result['sma_long'].iloc[:199].isna().all()
    assert result['sma_long'].iloc[-1] == pytest.approx(np.mean(np.arange(60, 260)))
    assert result['relative_volume'].iloc[-1] == pytest.approx(2.0)
    assert result['bollinger_middle'].iloc[-1] == pytest.approx(np.mean(np.arange(240, 260)))
    assert result['bollinger_upper'].iloc[-1] == pytest.approx(np.mean(np.arange(240, 260)) + 2 * np.std(np.arange(240, 260), ddof=0))
    prefix = frame.iloc[:210]
    assert_frame_equal(result.iloc[:210], calculate_indicators(prefix, as_of=prefix.index[-1]))


def test_bad_candles_and_incomplete_or_future_bars_are_rejected():
    frame = candles([10, 11, 12])
    for modified in (frame.assign(is_complete=[True, True, False]), frame.assign(volume=[100, -1, 100]), frame.assign(high=[11, 1, 13]), frame.iloc[::-1], frame.assign(close=[10, np.nan, 12])):
        with pytest.raises(ValueError):
            calculate_indicators(modified, as_of=frame.index[-1])
    with pytest.raises(ValueError):
        calculate_indicators(frame, as_of=frame.index[-2])
    with pytest.raises(ValueError):
        calculate_indicators(frame, as_of=pd.Timestamp('2024-01-04'))
    with pytest.raises(ValueError):
        IndicatorConfig(macd_fast=26, macd_slow=12)


def test_zero_volume_and_zero_range_are_defined_safely():
    frame = candles([10] * 25, volume=0)
    frame['high'] = 10
    frame['low'] = 10
    result = calculate_indicators(frame, as_of=frame.index[-1])
    assert result['relative_volume'].isna().all()
    assert result['atr'].iloc[-1] == 0
    assert result['accumulation_distribution'].iloc[-1] == 0


def test_macd_seed_and_true_range_across_price_gap():
    frame = candles([10, 11, 12, 13])
    config = IndicatorConfig(macd_fast=2, macd_slow=3, macd_signal=2, atr_period=3)
    values = calculate_indicators(frame, as_of=frame.index[-1], config=config)
    assert values['macd'].iloc[2] == pytest.approx(11.5555555556 - 11.25)
    assert values['macd_signal'].iloc[2] != values['macd_signal'].iloc[2]
    assert values['macd_signal'].iloc[3] == pytest.approx((11.5555555556 - 11.25) / 3 + (12.5185185185 - 12.125) * 2 / 3)
    gap = candles([10, 15, 14, 14])
    assert calculate_indicators(gap, as_of=gap.index[-1], config=config)['atr'].iloc[2] == pytest.approx(10 / 3)


def test_accumulation_distribution_uses_closing_location():
    frame = candles([10, 10, 10])
    frame['close'] = [11, 9, 10]
    result = calculate_indicators(frame, as_of=frame.index[-1])
    assert result['accumulation_distribution'].tolist() == pytest.approx([100, 0, 0])
