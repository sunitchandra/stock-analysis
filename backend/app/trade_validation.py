"""Explicit trade-plan checks; caller must independently verify all evidence."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class TradePlan:
    entry: Decimal
    stop: Decimal
    target: Decimal
    cost_per_share: Decimal
    minimum_reward_risk: Decimal = Decimal('2')


def validate_plan(plan: TradePlan, *, data_verified: bool, quote_fresh: bool, liquidity_verified: bool, benchmark_verified: bool) -> dict:
    numbers = (plan.entry, plan.stop, plan.target, plan.cost_per_share, plan.minimum_reward_risk)
    if any(not isinstance(x, Decimal) or not x.is_finite() for x in numbers):
        raise ValueError('Trade plan requires finite decimal values')
    if min(plan.entry, plan.stop, plan.target, plan.minimum_reward_risk) <= 0 or plan.cost_per_share < 0:
        raise ValueError('Prices and minimum ratio must be positive; costs cannot be negative')
    reasons = []
    for value, name in ((data_verified, 'Historical data'), (quote_fresh, 'Quote freshness'), (liquidity_verified, 'Liquidity'), (benchmark_verified, 'Benchmark alignment')):
        if value is not True:
            reasons.append(f'{name} is unverified')
    if not plan.stop < plan.entry < plan.target:
        reasons.append('Invalid long entry, stop or target')
        return {'status': 'NO TRADE', 'reward_risk': None, 'reasons': reasons}
    ratio = (plan.target - plan.entry - plan.cost_per_share) / (plan.entry - plan.stop + plan.cost_per_share)
    if ratio < plan.minimum_reward_risk:
        reasons.append('Reward/risk after estimated costs is below the minimum')
    return {'status': 'NO TRADE' if reasons else 'RISK CHECK PASSED', 'reward_risk': ratio, 'reasons': reasons}
