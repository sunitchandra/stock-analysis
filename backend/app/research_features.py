"""Causal descriptive features for already-vetted, completed market data.

These functions neither establish data eligibility nor make trading decisions.
"""

import numpy as np
import pandas as pd

from app.indicators import validate_candles


def _positive_integer(value: int, name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def relative_returns(stock: pd.DataFrame, benchmark: pd.DataFrame, *, as_of: pd.Timestamp, lookback: int = 20) -> pd.DataFrame:
    """Compare returns over matching bar ends; missing benchmark bars invalidate a window.

    Returns are decimal fractions; relative_return is their arithmetic difference.
    The caller must establish comparable, correctly adjusted time series and calendars.
    """
    _positive_integer(lookback, "lookback")
    stock_frame = validate_candles(stock, as_of=as_of)
    benchmark_frame = validate_candles(benchmark, as_of=as_of)
    close = stock_frame["close"]
    aligned = benchmark_frame["close"].reindex(close.index)
    available = aligned.notna().rolling(lookback + 1, min_periods=lookback + 1).sum().eq(lookback + 1)
    result = pd.DataFrame(index=close.index)
    result["stock_return"] = close.div(close.shift(lookback)).sub(1).where(available)
    result["benchmark_return"] = aligned.div(aligned.shift(lookback)).sub(1).where(available)
    result["relative_return"] = result["stock_return"] - result["benchmark_return"]
    return result


def benchmark_observation(stock: pd.DataFrame, benchmark: pd.DataFrame | None, *, as_of: pd.Timestamp, lookback: int = 20) -> dict:
    """Summarize aligned returns, or report missing benchmark data without filling it."""
    _positive_integer(lookback, 'lookback')
    if benchmark is None or benchmark.empty:
        validate_candles(stock, as_of=as_of)
        return {'status': 'unavailable', 'relative_return': None, 'lookback': lookback}
    result = relative_returns(stock, benchmark, as_of=as_of, lookback=lookback)
    stock_window = stock.index[-(lookback + 1):]
    missing = stock_window.difference(benchmark.index)
    value = result['relative_return'].iloc[-1]
    if pd.isna(value):
        return {'status': 'insufficient_aligned_data', 'relative_return': None, 'lookback': lookback, 'stock_bars_in_window': len(stock_window), 'missing_benchmark_bars': len(missing)}
    return {'status': 'calculated_unverified', 'relative_return': float(value), 'stock_return': float(result['stock_return'].iloc[-1]), 'benchmark_return': float(result['benchmark_return'].iloc[-1]), 'lookback': lookback, 'stock_bars_in_window': len(stock_window), 'missing_benchmark_bars': len(missing), 'first_bar_end': stock_window[0], 'last_bar_end': stock_window[-1]}


def confirmed_structure(candles: pd.DataFrame, *, as_of: pd.Timestamp, left_bars: int = 2, right_bars: int = 2) -> pd.DataFrame:
    """Report strictly defined swing points only when their right-hand bars exist.

    The index is the confirmation bar, while pivot timestamps identify the earlier
    bar. Equal highs/lows do not qualify. Levels are descriptive, not signals.
    """
    _positive_integer(left_bars, "left_bars")
    _positive_integer(right_bars, "right_bars")
    frame = validate_candles(candles, as_of=as_of)
    high, low = frame["high"].to_numpy(), frame["low"].to_numpy()
    high_events = np.full(len(frame), np.nan)
    low_events = np.full(len(frame), np.nan)
    high_times = pd.Series(pd.NaT, index=frame.index, dtype=frame.index.dtype)
    low_times = pd.Series(pd.NaT, index=frame.index, dtype=frame.index.dtype)
    for confirmation in range(left_bars + right_bars, len(frame)):
        pivot = confirmation - right_bars
        high_neighbors = np.concatenate((high[pivot - left_bars:pivot], high[pivot + 1:confirmation + 1]))
        low_neighbors = np.concatenate((low[pivot - left_bars:pivot], low[pivot + 1:confirmation + 1]))
        if high[pivot] > high_neighbors.max():
            high_events[confirmation] = high[pivot]
            high_times.iloc[confirmation] = frame.index[pivot]
        if low[pivot] < low_neighbors.min():
            low_events[confirmation] = low[pivot]
            low_times.iloc[confirmation] = frame.index[pivot]
    result = pd.DataFrame(index=frame.index)
    result["confirmed_swing_high"] = high_events
    result["swing_high_bar_end"] = high_times
    result["confirmed_swing_low"] = low_events
    result["swing_low_bar_end"] = low_times
    result["last_confirmed_resistance"] = result["confirmed_swing_high"].ffill()
    result["last_confirmed_support"] = result["confirmed_swing_low"].ffill()
    return result
