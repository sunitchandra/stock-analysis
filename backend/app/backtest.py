"""Small deterministic long-only execution simulator for verified research data.

Not connected to saved history: caller must independently validate data rights,
corporate actions, historical membership, expected sessions and realistic costs.
"""
from dataclasses import dataclass
import math
import pandas as pd

from app.indicators import validate_candles


@dataclass(frozen=True)
class SimulationConfig:
    stop_fraction: float
    target_fraction: float
    one_way_cost_fraction: float
    slippage_fraction: float
    max_holding_bars: int

    def __post_init__(self):
        for value in (self.stop_fraction, self.target_fraction, self.one_way_cost_fraction, self.slippage_fraction):
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                raise ValueError('Fractions must be finite numbers')
        if not (0 < self.stop_fraction < 1 and self.target_fraction > 0 and 0 <= self.one_way_cost_fraction < 1 and 0 <= self.slippage_fraction < 1):
            raise ValueError('Invalid simulation fractions')
        if not isinstance(self.max_holding_bars, int) or isinstance(self.max_holding_bars, bool) or self.max_holding_bars < 1:
            raise ValueError('Holding period must be a positive integer')


def simulate(candles: pd.DataFrame, signals: pd.Series, *, as_of: pd.Timestamp, config: SimulationConfig) -> list[dict]:
    """Buy next open after a close signal; conservative same-bar stop/target tie.

    Each trade is one share; cost fractions must include all applicable fees.
    Never infer intrabar price order. Open trades at dataset end are marked open,
    not counted as closed. Returned timestamps are the candle bar-end timestamps.
    """
    frame = validate_candles(candles, as_of=as_of)
    if not signals.index.equals(frame.index) or signals.isna().any() or not signals.map(lambda v: isinstance(v, (bool,)) or type(v).__name__ == 'bool_').all():
        raise ValueError('Signals must be explicit booleans aligned to candles')
    trades = []
    position = None
    for i in range(len(frame)):
        bar = frame.iloc[i]
        if position is None and i > 0 and bool(signals.iloc[i - 1]):
            entry = float(bar['open']) * (1 + config.slippage_fraction)
            position = {'entry_time': frame.index[i], 'entry': entry, 'stop': entry * (1 - config.stop_fraction), 'target': entry * (1 + config.target_fraction), 'entry_index': i}
        if position is None:
            continue
        stop_hit, target_hit = float(bar['low']) <= position['stop'], float(bar['high']) >= position['target']
        exit_price, reason = None, None
        if stop_hit:
            exit_price, reason = min(float(bar['open']), position['stop']), 'stop'
        elif target_hit:
            exit_price, reason = position['target'], 'target'
        elif i - position['entry_index'] + 1 >= config.max_holding_bars:
            exit_price, reason = float(bar['close']), 'time'
        if exit_price is not None:
            exit_price *= 1 - config.slippage_fraction
            net = exit_price * (1 - config.one_way_cost_fraction) - position['entry'] * (1 + config.one_way_cost_fraction)
            trades.append({'entry_time': position['entry_time'], 'exit_time': frame.index[i], 'entry': position['entry'], 'exit': exit_price, 'net_pnl': net, 'reason': reason})
            position = None
    if position is not None:
        trades.append({'entry_time': position['entry_time'], 'exit_time': None, 'entry': position['entry'], 'exit': None, 'net_pnl': None, 'reason': 'open'})
    return trades
