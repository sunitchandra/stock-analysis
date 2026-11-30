"""Descriptive, unverified historical technical checks; never a trade signal."""
import math
import pandas as pd
from app.indicators import calculate_indicators


def preview(candles: pd.DataFrame, *, as_of: pd.Timestamp) -> dict:
    metrics = calculate_indicators(candles, as_of=as_of)
    close = float(candles['close'].iloc[-1])
    latest = metrics.iloc[-1]
    resistance = candles['high'].astype(float).shift(1).rolling(20, min_periods=20).max().iloc[-1]
    values = [latest['ema_fast'], latest['ema_slow'], latest['rsi'], latest['relative_volume'], resistance]
    if any(not math.isfinite(float(value)) for value in values):
        return {'status': 'INSUFFICIENT DATA', 'score': None, 'checks': [], 'resistance': None}
    trend = close > latest['ema_fast'] > latest['ema_slow']
    momentum = latest['rsi'] >= 50
    volume = latest['relative_volume'] >= 1.5
    breakout = close > resistance and close / resistance - 1 <= 0.03
    checks = [
        {'name': 'Trend: close > EMA 20 > EMA 50', 'passed': bool(trend)},
        {'name': 'Momentum: RSI 14 ≥ 50', 'passed': bool(momentum)},
        {'name': 'Volume: at least 1.5× prior average', 'passed': bool(volume)},
        {'name': 'Close above prior 20-bar high, extension ≤ 3%', 'passed': bool(breakout)},
    ]
    return {'status': 'TECHNICAL CHECKS MET' if all(item['passed'] for item in checks) else 'CHECKS NOT MET', 'score': sum(item['passed'] for item in checks), 'checks': checks, 'resistance': float(resistance), 'rsi': float(latest['rsi']), 'relative_volume': float(latest['relative_volume'])}
