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
            trades.append({'entry_time': position['entry_time'], 'exit_time': frame.index[i], 'entry': position['entry'], 'exit': exit_price, 'net_pnl': net, 'holding_bars': i - position['entry_index'] + 1, 'reason': reason})
            position = None
    if position is not None:
        trades.append({'entry_time': position['entry_time'], 'exit_time': None, 'entry': position['entry'], 'exit': None, 'net_pnl': None, 'reason': 'open'})
    return trades


def summarize_trades(trades: list[dict]) -> dict:
    """Per-share closed-trade statistics; not portfolio return or profitability proof."""
    closed = [float(trade['net_pnl']) for trade in trades if trade.get('net_pnl') is not None]
    if any(not math.isfinite(value) for value in closed):
        raise ValueError('Non-finite trade result')
    gains = [value for value in closed if value > 0]
    losses = [value for value in closed if value < 0]
    total_gains, total_losses = sum(gains), -sum(losses)
    count = len(closed)
    holding = [trade.get('holding_bars') for trade in trades if trade.get('net_pnl') is not None]
    if any(value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 1) for value in holding):
        raise ValueError('Invalid holding period')
    known_holding = [value for value in holding if value is not None]
    return {
        'closed_trades': count,
        'open_trades': sum(trade.get('net_pnl') is None for trade in trades),
        'win_rate': len(gains) / count if count else None,
        'average_win_per_share': total_gains / len(gains) if gains else None,
        'average_loss_per_share': -total_losses / len(losses) if losses else None,
        'expectancy_per_share': sum(closed) / count if count else None,
        'profit_factor': total_gains / total_losses if total_losses else None,
        'average_holding_bars': sum(known_holding) / len(known_holding) if known_holding else None,
    }


def chronological_segments(candles: pd.DataFrame, signals: pd.Series, *, train_end: pd.Timestamp, validation_end: pd.Timestamp, as_of: pd.Timestamp, config: SimulationConfig) -> dict:
    """Run independent chronological segments; open positions do not cross boundaries.

    Signals must themselves be causal, and parameter selection must not use test
    results. These properties cannot be proven from a supplied boolean series.
    """
    validate_candles(candles, as_of=as_of)
    if not signals.index.equals(candles.index):
        raise ValueError('Signals must align with candles')
    train_end, validation_end = pd.Timestamp(train_end), pd.Timestamp(validation_end)
    if train_end.tz is None or validation_end.tz is None or not candles.index[0] <= train_end < validation_end < candles.index[-1]:
        raise ValueError('Chronological boundaries must be timezone-aware and within the data')
    masks = {'train': candles.index <= train_end, 'validation': (candles.index > train_end) & (candles.index <= validation_end), 'test': candles.index > validation_end}
    result = {}
    for label, mask in masks.items():
        subset = candles.loc[mask]
        if subset.empty:
            raise ValueError('Each chronological segment requires at least one bar')
        trades = simulate(subset, signals.loc[mask], as_of=as_of, config=config)
        result[label] = {'trades': trades, 'summary': summarize_trades(trades)}
    return result


def evaluate_breakout(candles: pd.DataFrame, *, train_end: pd.Timestamp, validation_end: pd.Timestamp, as_of: pd.Timestamp, config: SimulationConfig) -> dict:
    """Evaluate the fixed technical preview in chronological, isolated segments.

    This helper does not validate provenance, input adjustments, costs, benchmark
    alignment, point-in-time membership or strategy selection. It is not wired to
    real stored history. Thresholds are the unoptimized preview defaults.
    """
    from app.research_preview import breakout_signals
    signals = breakout_signals(candles, as_of=as_of)
    segments = chronological_segments(candles, signals, train_end=train_end, validation_end=validation_end, as_of=as_of, config=config)
    return {
        'strategy_version': 'swing-breakout-preview-1',
        'research_only': True,
        'signals': int(signals.sum()),
        'segments': segments,
        'limitations': [
            'Per-share simulation; not portfolio returns or a profitability claim',
            'Source, historical membership, sessions and corporate actions require independent verification',
            'Caller-supplied costs and slippage are assumptions, not verified Indian fee schedules',
            'No benchmark, liquidity, market-regime or portfolio risk filters are applied',
            'Open positions do not carry between segments; test results must not be used for tuning',
        ],
    }
