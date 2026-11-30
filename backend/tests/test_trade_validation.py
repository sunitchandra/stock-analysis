from decimal import Decimal as D
import pytest
from app.trade_validation import TradePlan, validate_plan


def test_trade_plan_fails_closed_for_unknown_evidence():
    plan = TradePlan(D('100'), D('96'), D('110'), D('1'))
    result = validate_plan(plan, data_verified=False, quote_fresh=False, liquidity_verified=False, benchmark_verified=False)
    assert result['status'] == 'NO TRADE' and len(result['reasons']) == 5
    assert result['reward_risk'] == D('1.8')


def test_valid_plan_does_not_itself_generate_buy():
    result = validate_plan(TradePlan(D('100'), D('96'), D('112'), D('1')), data_verified=True, quote_fresh=True, liquidity_verified=True, benchmark_verified=True)
    assert result['status'] == 'RISK CHECK PASSED' and result['reward_risk'] == D('2.2')
    with pytest.raises(ValueError):
        validate_plan(TradePlan(D('NaN'), D('96'), D('112'), D('1')), data_verified=True, quote_fresh=True, liquidity_verified=True, benchmark_verified=True)
