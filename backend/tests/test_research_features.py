import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from app.research_features import benchmark_observation, confirmed_structure, relative_returns


def bars(closes, highs=None, lows=None):
    closes = np.asarray(closes, dtype=float)
    index = pd.date_range("2024-01-01", periods=len(closes), tz="Asia/Kolkata")
    return pd.DataFrame({
        "open": closes, "close": closes,
        "high": highs if highs is not None else closes + 1,
        "low": lows if lows is not None else closes - 1,
        "volume": 100, "is_complete": True,
    }, index=index)


def test_relative_returns_use_matching_windows_and_difference():
    stock = bars([10, 11, 12, 13])
    benchmark = bars([20, 21, 22, 23])
    result = relative_returns(stock, benchmark, as_of=stock.index[-1], lookback=2)
    assert result.iloc[:2].isna().all().all()
    assert result.iloc[2]["stock_return"] == pytest.approx(.2)
    assert result.iloc[2]["benchmark_return"] == pytest.approx(.1)
    assert result.iloc[2]["relative_return"] == pytest.approx(.1)
    assert benchmark_observation(stock, None, as_of=stock.index[-1], lookback=2)['status'] == 'unavailable'
    observation = benchmark_observation(stock, benchmark, as_of=stock.index[-1], lookback=2)
    assert observation['status'] == 'calculated_unverified'


def test_missing_benchmark_bar_invalidates_whole_comparison_window():
    stock = bars([10, 11, 12, 13, 14, 15])
    benchmark = bars([20, 21, 22, 23, 24, 25]).drop(stock.index[1])
    result = relative_returns(stock, benchmark, as_of=stock.index[-1], lookback=2)
    assert result.iloc[2:4].isna().all().all()
    assert result.iloc[4:].notna().all().all()


def test_swing_is_known_only_at_confirmation_and_ties_do_not_qualify():
    frame = bars([10, 10, 10, 10, 10, 10], highs=[11, 12, 16, 12, 11, 11], lows=[9, 8, 4, 8, 9, 9])
    result = confirmed_structure(frame, as_of=frame.index[-1])
    assert result["confirmed_swing_high"].iloc[:4].isna().all()
    assert result["confirmed_swing_high"].iloc[4] == 16
    assert result["confirmed_swing_low"].iloc[4] == 4
    assert result["swing_high_bar_end"].iloc[4] == frame.index[2]
    assert result["last_confirmed_resistance"].iloc[5] == 16
    tied = frame.copy()
    tied.iloc[3, tied.columns.get_loc("high")] = 16
    assert confirmed_structure(tied, as_of=tied.index[-1])["confirmed_swing_high"].isna().all()


def test_features_are_prefix_causal():
    frame = bars([10, 11, 12, 11, 10, 11, 12, 13, 12, 11])
    benchmark = bars([20, 21, 20, 19, 20, 21, 22, 23, 22, 21])
    full_structure = confirmed_structure(frame, as_of=frame.index[-1])
    full_relative = relative_returns(frame, benchmark, as_of=frame.index[-1], lookback=2)
    for end in range(1, len(frame) + 1):
        prefix = frame.iloc[:end]
        assert_frame_equal(confirmed_structure(prefix, as_of=prefix.index[-1]), full_structure.iloc[:end])
        assert_frame_equal(relative_returns(prefix, benchmark.iloc[:end], as_of=prefix.index[-1], lookback=2), full_relative.iloc[:end])


def test_invalid_inputs_are_rejected():
    frame = bars([10, 11, 12])
    with pytest.raises(ValueError):
        relative_returns(frame, frame, as_of=frame.index[-1], lookback=True)
    with pytest.raises(ValueError):
        confirmed_structure(frame, as_of=frame.index[-1], right_bars=0)
    with pytest.raises(ValueError):
        confirmed_structure(frame, as_of=frame.index[-2])
    frame.loc[frame.index[-1], "is_complete"] = False
    with pytest.raises(ValueError):
        relative_returns(frame, frame, as_of=frame.index[-1])
