"""Deterministic, long-only trade sizing. Not connected to live data or orders.

All monetary amounts must be in the same currency. Assumed costs are supplied by
the caller and are estimates; gaps, slippage and liquidity can increase losses.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR


@dataclass(frozen=True)
class RiskInputs:
    capital: Decimal
    available_cash: Decimal
    current_exposure: Decimal
    open_positions: int
    entry: Decimal
    stop: Decimal
    target: Decimal
    estimated_round_trip_cost_per_share: Decimal
    risk_fraction: Decimal = Decimal("0.0075")
    max_risk_fraction: Decimal = Decimal("0.01")
    max_exposure_fraction: Decimal = Decimal("0.80")
    min_cash_fraction: Decimal = Decimal("0.20")
    minimum_reward_risk: Decimal = Decimal("2")
    max_positions: int = 4


@dataclass(frozen=True)
class RiskResult:
    eligible: bool
    reasons: tuple[str, ...]
    quantity: int
    required_capital: Decimal
    planned_risk: Decimal
    reward_risk: Decimal | None


def evaluate_trade(values: RiskInputs) -> RiskResult:
    """Size a hypothetical long trade, or give reasons for no trade.

    `capital` is the user's risk-sizing base; available cash and current exposure
    must already reflect the portfolio and outstanding commitments; cash is
    supplied before subtracting the minimum reserve.
    This function cannot assess data provenance, market liquidity, correlation,
    portfolio drawdown, actual costs or order execution.
    """
    decimals = (values.capital, values.available_cash, values.current_exposure, values.entry,
                values.stop, values.target, values.estimated_round_trip_cost_per_share,
                values.risk_fraction, values.max_risk_fraction, values.max_exposure_fraction,
                values.min_cash_fraction, values.minimum_reward_risk)
    if any(not isinstance(n, Decimal) or not n.is_finite() for n in decimals):
        raise ValueError("All financial inputs must be finite Decimal values")
    if values.capital <= 0 or values.available_cash < 0 or values.current_exposure < 0:
        raise ValueError("Capital must be positive; cash and exposure cannot be negative")
    if not isinstance(values.open_positions, int) or isinstance(values.open_positions, bool) or values.open_positions < 0 or not isinstance(values.max_positions, int) or isinstance(values.max_positions, bool) or values.max_positions < 1:
        raise ValueError("Position counts must be nonnegative integers and maximum positions positive")
    if not (Decimal(0) < values.risk_fraction <= values.max_risk_fraction <= Decimal(1)):
        raise ValueError("Risk fractions must be positive, ordered and at most one")
    if not (Decimal(0) <= values.max_exposure_fraction <= Decimal(1) and Decimal(0) <= values.min_cash_fraction <= Decimal(1)) or values.minimum_reward_risk <= 0:
        raise ValueError("Invalid exposure, reserve or reward/risk limit")
    if values.entry <= 0 or values.stop <= 0 or values.target <= 0 or values.estimated_round_trip_cost_per_share < 0:
        raise ValueError("Prices must be positive and estimated costs nonnegative")
    if not values.stop < values.entry < values.target:
        return RiskResult(False, ("Entry, stop and target are not valid for a long trade",), 0, Decimal(0), Decimal(0), None)

    risk_per_share = values.entry - values.stop + values.estimated_round_trip_cost_per_share
    reward_per_share = values.target - values.entry - values.estimated_round_trip_cost_per_share
    ratio = reward_per_share / risk_per_share
    reasons = []
    if ratio < values.minimum_reward_risk:
        reasons.append("Reward/risk is below the configured minimum after estimated costs")
    if values.open_positions >= values.max_positions:
        reasons.append("Maximum concurrent positions reached")
    # Reserve is measured against the same capital base as exposure. The caller
    # supplies remaining cash; subtracting the reserve here avoids double spending.
    spendable = max(Decimal(0), values.available_cash - values.capital * values.min_cash_fraction)
    exposure_room = max(Decimal(0), values.capital * values.max_exposure_fraction - values.current_exposure)
    risk_budget = values.capital * values.risk_fraction
    quantity = int(min(risk_budget / risk_per_share, spendable / (values.entry + values.estimated_round_trip_cost_per_share), exposure_room / values.entry).to_integral_value(rounding=ROUND_FLOOR))
    if quantity < 1:
        reasons.append("Capital, exposure or risk budget is insufficient for one share")
    if reasons:
        return RiskResult(False, tuple(reasons), 0, Decimal(0), Decimal(0), ratio)
    return RiskResult(True, (), quantity, quantity * (values.entry + values.estimated_round_trip_cost_per_share), quantity * risk_per_share, ratio)
