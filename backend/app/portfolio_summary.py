"""Conservative summary of a saved Kite holdings snapshot."""
from decimal import Decimal, InvalidOperation


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def summarize(holdings: list, positions: list) -> dict:
    warnings = []
    invested = Decimal(0)
    current = Decimal(0)
    day_change = Decimal(0)
    value_ok = cost_ok = day_ok = True
    seen_isins = set()
    if not holdings:
        return {"invested": None, "current_value": None, "profit_loss": None, "profit_loss_percent": None, "day_change": None, "warnings": ["No holdings in this snapshot."], "scope": "holdings_only"}
    for row in holdings:
        isin = row.get("isin")
        if not isin:
            warnings.append("Some holdings have no ISIN; duplicate security checks are incomplete.")
        elif isin in seen_isins:
            value_ok = cost_ok = day_ok = False
            warnings.append("Duplicate ISINs need reconciliation before totals can be calculated.")
        else:
            seen_isins.add(isin)
        qty, t1 = _number(row.get("quantity")), _number(row.get("t1_quantity"))
        if qty is None or t1 is None or qty < 0 or t1 < 0:
            value_ok = cost_ok = day_ok = False
            warnings.append("Some holding quantities are unavailable or invalid.")
            continue
        total_qty = qty + t1
        if total_qty == 0:
            continue
        mtf = row.get("mtf")
        mtf_qty = _number(mtf.get("quantity")) if isinstance(mtf, dict) else None
        if not isinstance(mtf, dict):
            warnings.append("Margin-funded holding details are unavailable in this snapshot.")
        if mtf_qty is not None and mtf_qty > 0:
            value_ok = cost_ok = day_ok = False
            warnings.append("Margin-funded holdings need reconciliation before totals can be calculated.")
        price, average, close = _number(row.get("last_price")), _number(row.get("average_price")), _number(row.get("close_price"))
        if price is None or price <= 0:
            value_ok = day_ok = False
            warnings.append("Some holdings have no valid last price.")
        else:
            current += total_qty * price
        if average is None or average <= 0 or row.get("discrepancy") is True:
            cost_ok = False
            warnings.append("Some holdings have a missing or discrepant purchase price.")
        else:
            invested += total_qty * average
        if price is None or price <= 0 or close is None or close <= 0:
            day_ok = False
            warnings.append("Previous close is unavailable for some holdings; refresh the portfolio.")
        else:
            day_change += total_qty * (price - close)
    if positions:
        warnings.append("Positions are excluded because they may overlap with holdings.")
    def money(value):
        return str(value.quantize(Decimal('0.01')))
    profit = current - invested if value_ok and cost_ok else None
    percent = (profit / invested * 100) if profit is not None and invested > 0 else None
    return {"invested": money(invested) if cost_ok else None, "current_value": money(current) if value_ok else None, "profit_loss": money(profit) if profit is not None else None, "profit_loss_percent": money(percent) if percent is not None else None, "day_change": money(day_change) if day_ok else None, "warnings": list(dict.fromkeys(warnings)), "scope": "holdings_only"}
