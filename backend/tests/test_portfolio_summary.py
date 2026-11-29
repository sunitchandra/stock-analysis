from app.portfolio_summary import summarize


def holding(**overrides):
    return {"isin": "INE000000001", "quantity": 2, "t1_quantity": 1, "average_price": 100, "last_price": 120, "close_price": 110, "mtf": {"quantity": 0}, **overrides}


def test_holdings_summary_includes_t1_without_double_counting_positions():
    result = summarize([holding()], [{"quantity": 1}])
    assert result["invested"] == "300.00"
    assert result["current_value"] == "360.00"
    assert result["profit_loss"] == "60.00"
    assert result["profit_loss_percent"] == "20.00"
    assert result["day_change"] == "30.00"
    assert result["scope"] == "holdings_only"
    assert any('excluded' in warning for warning in result['warnings'])


def test_missing_cost_and_close_do_not_fabricate_returns():
    result = summarize([holding(average_price=0, close_price=None)], [])
    assert result["current_value"] == "360.00"
    assert result["invested"] is None and result["profit_loss_percent"] is None
    assert result["day_change"] is None


def test_duplicate_or_margin_holdings_block_totals():
    assert summarize([holding(), holding()], [])["current_value"] is None
    assert summarize([holding(mtf={"quantity": 3})], [])["current_value"] is None


def test_missing_prices_and_quantities_are_not_treated_as_zero():
    assert summarize([holding(last_price=None)], [])["current_value"] is None
    assert summarize([holding(t1_quantity=None)], [])["invested"] is None
