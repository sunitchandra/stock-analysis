"""Pure indicator calculations. Not connected to historical data or signals.

Inputs must already have passed source, adjustment, identity and calendar checks.
Callers must supply completed bars and an as-of timestamp. No trading decisions
or historical-data eligibility are determined by this module.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class IndicatorConfig:
    ema_fast: int = 20
    ema_slow: int = 50
    sma_long: int = 200
    rsi_period: int = 14
    atr_period: int = 14
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    volume_period: int = 20
    bollinger_period: int = 20
    bollinger_deviations: float = 2.0
    volatility_period: int = 20
    annual_sessions: int = 252

    def __post_init__(self):
        periods = (self.ema_fast, self.ema_slow, self.sma_long, self.rsi_period, self.atr_period, self.macd_fast, self.macd_slow, self.macd_signal, self.volume_period, self.bollinger_period, self.volatility_period, self.annual_sessions)
        if any(not isinstance(value, int) or isinstance(value, bool) or value < 1 for value in periods):
            raise ValueError("Indicator periods must be positive integers")
        if self.macd_fast >= self.macd_slow:
            raise ValueError("MACD fast period must be less than slow period")
        if self.bollinger_period < 2 or self.volatility_period < 2:
            raise ValueError("Volatility and Bollinger windows must be at least two")
        if not np.isfinite(self.bollinger_deviations) or self.bollinger_deviations <= 0:
            raise ValueError("Bollinger multiplier must be positive and finite")


def _wilder(values: np.ndarray, period: int) -> np.ndarray:
    """Initial simple average followed by Wilder smoothing."""
    output = np.full(len(values), np.nan, dtype=float)
    if len(values) < period:
        return output
    output[period - 1] = np.mean(values[:period])
    for i in range(period, len(values)):
        output[i] = (output[i - 1] * (period - 1) + values[i]) / period
    return output


def validate_candles(candles: pd.DataFrame, *, as_of: pd.Timestamp) -> pd.DataFrame:
    """Validate bar shape and return a numeric copy; provenance remains the caller's responsibility."""
    required = {"open", "high", "low", "close", "volume", "is_complete"}
    if not required.issubset(candles.columns) or not isinstance(candles.index, pd.DatetimeIndex):
        raise ValueError("Expected OHLCV, completion flags and a DatetimeIndex")
    if candles.empty:
        raise ValueError("At least one candle is required")
    as_of = pd.Timestamp(as_of)
    if candles.index.tz is None or as_of.tz is None or candles.index.hasnans:
        raise ValueError("Candle timestamps and as_of must be timezone-aware")
    if not candles.index.is_monotonic_increasing or not candles.index.is_unique or candles.index[-1] > as_of:
        raise ValueError("Candles must be unique, ordered and at or before as_of")
    if candles["is_complete"].isna().any() or not candles["is_complete"].map(lambda value: isinstance(value, (bool, np.bool_)) and bool(value)).all():
        raise ValueError("All candles must be explicitly marked complete")
    if any(candles[column].map(lambda value: isinstance(value, (bool, np.bool_))).any() for column in ("open", "high", "low", "close", "volume")):
        raise ValueError("OHLCV values must not be booleans")
    try:
        frame = candles[["open", "high", "low", "close", "volume"]].astype(float).copy()
    except (TypeError, ValueError) as exc:
        raise ValueError("OHLCV values must be numeric") from exc
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError("OHLCV values must be finite")
    if (frame[["open", "high", "low", "close"]] <= 0).any().any() or (frame["volume"] < 0).any() or (frame["volume"] != np.floor(frame["volume"])).any():
        raise ValueError("Prices must be positive and volume a nonnegative integer")
    if (frame["high"] < frame[["open", "low", "close"]].max(axis=1)).any() or (frame["low"] > frame[["open", "high", "close"]].min(axis=1)).any():
        raise ValueError("Inconsistent OHLC values")
    return frame


def calculate_indicators(candles: pd.DataFrame, *, as_of: pd.Timestamp, config: IndicatorConfig = IndicatorConfig()) -> pd.DataFrame:
    """Calculate backward-looking indicators for already-vetted completed OHLCV bars.

    Index values represent actual bar ends. The caller must validate source,
    adjustments and calendar coverage. Undefined values remain NaN.
    """
    frame = validate_candles(candles, as_of=as_of)

    close, high, low, volume = frame["close"], frame["high"], frame["low"], frame["volume"]
    out = pd.DataFrame(index=frame.index)
    out["ema_fast"] = close.ewm(span=config.ema_fast, adjust=False, min_periods=config.ema_fast).mean()
    out["ema_slow"] = close.ewm(span=config.ema_slow, adjust=False, min_periods=config.ema_slow).mean()
    out["sma_long"] = close.rolling(config.sma_long, min_periods=config.sma_long).mean()
    delta = close.diff().iloc[1:].to_numpy()
    gain, loss = _wilder(np.maximum(delta, 0), config.rsi_period), _wilder(np.maximum(-delta, 0), config.rsi_period)
    rsi = np.full(len(delta), np.nan)
    ready = np.isfinite(gain) & np.isfinite(loss)
    both_zero = ready & (gain == 0) & (loss == 0)
    rsi[both_zero] = 50.0
    rsi[ready & (loss == 0) & (gain > 0)] = 100.0
    normal = ready & (loss > 0)
    rsi[normal] = 100.0 - 100.0 / (1.0 + gain[normal] / loss[normal])
    out["rsi"] = np.concatenate(([np.nan], rsi))

    previous_close = close.shift(1)
    true_range = pd.concat([high - low, (high - previous_close).abs(), (low - previous_close).abs()], axis=1).max(axis=1)
    out["atr"] = _wilder(true_range.to_numpy(), config.atr_period)
    fast = close.ewm(span=config.macd_fast, adjust=False, min_periods=config.macd_fast).mean()
    slow = close.ewm(span=config.macd_slow, adjust=False, min_periods=config.macd_slow).mean()
    out["macd"] = fast - slow
    out["macd_signal"] = out["macd"].ewm(span=config.macd_signal, adjust=False, min_periods=config.macd_signal).mean()
    out["macd_histogram"] = out["macd"] - out["macd_signal"]
    out["average_volume"] = volume.rolling(config.volume_period, min_periods=config.volume_period).mean()
    previous_avg = out["average_volume"].shift(1)
    out["relative_volume"] = volume.div(previous_avg.where(previous_avg > 0))
    out["bollinger_middle"] = close.rolling(config.bollinger_period, min_periods=config.bollinger_period).mean()
    deviation = close.rolling(config.bollinger_period, min_periods=config.bollinger_period).std(ddof=0)
    out["bollinger_upper"] = out["bollinger_middle"] + config.bollinger_deviations * deviation
    out["bollinger_lower"] = out["bollinger_middle"] - config.bollinger_deviations * deviation
    out["historical_volatility"] = np.log(close / previous_close).rolling(config.volatility_period, min_periods=config.volatility_period).std(ddof=1) * np.sqrt(config.annual_sessions)
    spread = high - low
    money_flow = ((2 * close - high - low).div(spread.where(spread != 0))).fillna(0) * volume
    out["accumulation_distribution"] = money_flow.cumsum()
    return out
