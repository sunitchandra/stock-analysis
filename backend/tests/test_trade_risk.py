from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.trade_risk import RiskInputs, evaluate_trade


@pytest.fixture
def trade():
    return RiskInputs(capital=D('100000'), available_cash=D('100000'), current_exposure=D('0'), open_positions=0, entry=D('100'), stop=D('96'), target=D('112'), estimated_round_trip_cost_per_share=D('1'))


def test_position_size_includes_costs_in_risk_and_reward(trade):
    result = evaluate_trade(trade)
    assert result.eligible and result.quantity == 150
    assert result.required_capital == D('15150') and result.planned_risk == D('750')
    assert result.reward_risk == D('2.2')


def test_reward_risk_and_position_limit_block_trade(trade):
    result = evaluate_trade(replace(trade, target=D('109')))
    assert not result.eligible and result.quantity == 0
    assert 'Reward/risk' in result.reasons[0]
    result = evaluate_trade(replace(trade, open_positions=4, target=D('112')))
    assert not result.eligible and 'positions' in result.reasons[0]


def test_cash_reserve_and_exposure_limit_quantity(trade):
    trade = replace(trade, target=D('112'), available_cash=D('21010'), current_exposure=D('79000'))
    result = evaluate_trade(trade)
    assert result.eligible and result.quantity == 10
    assert result.required_capital == D('1010')
    assert not evaluate_trade(replace(trade, available_cash=D('20000'))).eligible


def test_invalid_inputs_fail_closed(trade):
    assert not evaluate_trade(replace(trade, stop=D('101'))).eligible
    with pytest.raises(ValueError):
        evaluate_trade(replace(trade, capital=D('NaN')))
    with pytest.raises(ValueError):
        evaluate_trade(replace(trade, risk_fraction=D('0.02')))
