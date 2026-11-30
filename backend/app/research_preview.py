"""Descriptive, unverified historical technical checks; never a trade signal."""
import math
import pandas as pd
from app.indicators import calculate_indicators


def breakout_signals(candles: pd.DataFrame, *, as_of: pd.Timestamp) -> pd.Series:
    """Causal technical-only signals for synthetic research, not trade decisions."""
    metrics = calculate_indicators(candles, as_of=as_of)
    close = candles['close'].astype(float)
    resistance = candles['high'].astype(float).shift(1).rolling(20, min_periods=20).max()
    extension = close.div(resistance).sub(1)
    return ((close > metrics['ema_fast']) & (metrics['ema_fast'] > metrics['ema_slow']) & (metrics['rsi'] >= 50) & (metrics['relative_volume'] >= 1.5) & (close > resistance) & (extension <= .03)).fillna(False).astype(bool)


def validation_blockers(technical_status: str) -> list[str]:
    """Reasons a preview cannot be promoted to a trade candidate."""
    blockers = []
    if technical_status != 'TECHNICAL CHECKS MET':
        blockers.append('Technical setup is not confirmed by this preview')
    blockers.extend([
        'Historical security identity and corporate-action adjustments are unverified',
        'Current market price freshness and trading-session coverage are unverified',
        'Liquidity, relative strength, market and sector checks are unavailable',
        'Entry, stop, target and reward/risk have not been validated',
        'Strategy backtesting and paper-trading validation are incomplete',
    ])
    return blockers


def preview(candles: pd.DataFrame, *, as_of: pd.Timestamp) -> dict:
    metrics = calculate_indicators(candles, as_of=as_of)
    close = float(candles['close'].iloc[-1])
    latest = metrics.iloc[-1]
    average_volume = latest['average_volume']
    atr = latest['atr']
    observations = {
        'bars': len(candles),
        'average_volume_20': float(average_volume) if math.isfinite(float(average_volume)) else None,
        'atr_14': float(atr) if math.isfinite(float(atr)) else None,
    }
    resistance = candles['high'].astype(float).shift(1).rolling(20, min_periods=20).max().iloc[-1]
    values = [latest['ema_fast'], latest['ema_slow'], latest['rsi'], latest['relative_volume'], resistance]
    if any(not math.isfinite(float(value)) for value in values):
        return {'status': 'INSUFFICIENT DATA', 'score': None, 'checks': [], 'resistance': None, 'observations': observations}
    trend = close > latest['ema_fast'] > latest['ema_slow']
    momentum = latest['rsi'] >= 50
    volume = latest['relative_volume'] >= 1.5
    breakout = close > resistance and close / resistance - 1 <= 0.03
    checks = [
        {'name': 'Trend: close > EMA 20 > EMA 50', 'passed': bool(trend), 'values': {'close': close, 'ema_20': float(latest['ema_fast']), 'ema_50': float(latest['ema_slow'])}},
        {'name': 'Momentum: RSI 14 ≥ 50', 'passed': bool(momentum), 'values': {'rsi': float(latest['rsi'])}},
        {'name': 'Volume: at least 1.5× prior average', 'passed': bool(volume), 'values': {'relative_volume': float(latest['relative_volume'])}},
        {'name': 'Close above prior 20-bar high, extension ≤ 3%', 'passed': bool(breakout), 'values': {'close': close, 'prior_high': float(resistance), 'extension_percent': float((close / resistance - 1) * 100)}},
    ]
    return {'status': 'TECHNICAL CHECKS MET' if all(item['passed'] for item in checks) else 'CHECKS NOT MET', 'score': sum(item['passed'] for item in checks), 'checks': checks, 'resistance': float(resistance), 'rsi': float(latest['rsi']), 'relative_volume': float(latest['relative_volume']), 'observations': observations}
