"""Experimental, closed-bar breakout screening; no execution or live integration."""
from dataclasses import dataclass
import math

import pandas as pd

from app.indicators import calculate_indicators, validate_candles


@dataclass(frozen=True)
class BreakoutConfig:
    resistance_bars: int = 20
    min_relative_volume: float = 1.5
    min_rsi: float = 50.0
    max_extension: float = 0.03

    def __post_init__(self):
        if not isinstance(self.resistance_bars, int) or isinstance(self.resistance_bars, bool) or self.resistance_bars < 2:
            raise ValueError("Resistance window must be an integer of at least two bars")
        for value in (self.min_relative_volume, self.min_rsi, self.max_extension):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Thresholds must be finite numbers")
        if self.min_relative_volume <= 0 or not 0 <= self.min_rsi <= 100 or self.max_extension < 0:
            raise ValueError("Invalid breakout thresholds")


@dataclass(frozen=True)
class ScreeningContext:
    data_eligible: bool | None = None
    data_fresh: bool | None = None
    liquidity_adequate: bool | None = None
    market_favorable: bool | None = None
    sector_favorable: bool | None = None
    relative_strength_positive: bool | None = None


@dataclass(frozen=True)
class BreakoutResult:
    classification: str
    reasons: tuple[str, ...]
    resistance: float | None
    latest_bar_end: pd.Timestamp


def screen_breakout(candles: pd.DataFrame, *, as_of: pd.Timestamp, context: ScreeningContext, config: BreakoutConfig = BreakoutConfig()) -> BreakoutResult:
    """Return a research setup only when every input and technical check passes.

    Context checks are supplied by other systems, which must establish their
    provenance and freshness. They are not proof of data quality by themselves.
    A setup is not a trade, risk approval, entry instruction or backtest result.
    """
    frame = validate_candles(candles, as_of=as_of)
    metrics = calculate_indicators(candles, as_of=as_of)
    latest = metrics.iloc[-1]
    resistance_series = frame['high'].shift(1).rolling(config.resistance_bars, min_periods=config.resistance_bars).max()
    resistance = resistance_series.iloc[-1]
    reasons = []
    for field, label in (("data_eligible", "Data eligibility"), ("data_fresh", "Data freshness"), ("liquidity_adequate", "Liquidity"), ("market_favorable", "Market condition"), ("sector_favorable", "Sector condition"), ("relative_strength_positive", "Relative strength")):
        if getattr(context, field) is not True:
            reasons.append(f"{label} is unavailable or does not pass")
    needed = [latest['ema_fast'], latest['ema_slow'], latest['rsi'], latest['relative_volume'], resistance]
    if any(not math.isfinite(float(value)) for value in needed):
        reasons.append("Insufficient indicator or resistance history")
        return BreakoutResult("NO TRADE", tuple(reasons), None if pd.isna(resistance) else float(resistance), frame.index[-1])
    close = frame['close'].iloc[-1]
    if not (close > latest['ema_fast'] > latest['ema_slow']):
        reasons.append("Uptrend condition not met")
    if latest['rsi'] < config.min_rsi:
        reasons.append("Momentum condition not met")
    if latest['relative_volume'] < config.min_relative_volume:
        reasons.append("Volume confirmation not met")
    if close <= resistance:
        reasons.append("Close has not exceeded prior resistance")
    elif close / resistance - 1 > config.max_extension:
        reasons.append("Breakout is too extended")
    return BreakoutResult("NO TRADE" if reasons else "RESEARCH SETUP", tuple(reasons), float(resistance), frame.index[-1])
