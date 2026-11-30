"""Conservative readiness checks; no trading decisions or assumed data quality."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (ValueError, InvalidOperation):
        return None


def inspect_portfolio(snapshot: dict | None, *, as_of: datetime, max_age: timedelta = timedelta(minutes=30)) -> dict:
    """Inspect snapshot completeness without merging positions or estimating cash.

    A recent retrieval is not proof that its underlying prices are current.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None or max_age <= timedelta(0):
        raise ValueError("A timezone-aware as_of and positive maximum age are required")
    reasons = []
    if snapshot is None:
        return {"snapshot_status": "missing", "portfolio_ready": False, "reasons": ["Portfolio snapshot is missing", "Available cash is unavailable", "Holding price freshness is unverified"]}
    retrieved = snapshot.get("retrieved_at")
    if not isinstance(retrieved, datetime) or retrieved.tzinfo is None or retrieved.utcoffset() is None:
        status = "timestamp_unverified"
    else:
        age = as_of.astimezone(timezone.utc) - retrieved.astimezone(timezone.utc)
        status = "future" if age < timedelta(0) else "stale" if age > max_age else "recent"
    if status != "recent":
        reasons.append(f"Portfolio snapshot is {status.replace('_', ' ')}")
    holdings, positions = snapshot.get("holdings"), snapshot.get("positions")
    comparisons = []
    if not isinstance(holdings, list) or not isinstance(positions, list):
        reasons.append("Holdings or positions are unavailable")
    else:
        seen = set()
        for row in holdings:
            if not isinstance(row, dict):
                reasons.append("A holding record is invalid")
                continue
            isin = row.get("isin")
            if not isinstance(isin, str) or not isin.strip() or isin in seen:
                reasons.append("Holding security identity is missing or duplicated")
            else:
                seen.add(isin)
            qty, t1, price = (_number(row.get(key)) for key in ("quantity", "t1_quantity", "last_price"))
            if qty is None or t1 is None or qty < 0 or t1 < 0 or qty != qty.to_integral_value() or t1 != t1.to_integral_value():
                reasons.append("Holding quantity is missing or invalid")
            elif qty + t1 > 0 and (price is None or price <= 0):
                reasons.append("A held security has no valid price")
            mtf = row.get("mtf")
            mtf_qty = _number(mtf.get("quantity")) if isinstance(mtf, dict) else None
            if mtf_qty is None or mtf_qty < 0 or mtf_qty != 0:
                reasons.append("Margin-funded holdings need reconciliation")
        for row in positions:
            quantity = _number(row.get("quantity")) if isinstance(row, dict) else None
            if quantity is None or quantity != 0:
                reasons.append("Open positions need reconciliation with holdings")
                if isinstance(row, dict):
                    symbol, exchange = row.get('tradingsymbol'), row.get('exchange')
                    matches = [holding for holding in holdings if isinstance(holding, dict) and symbol and exchange and holding.get('tradingsymbol') == symbol and holding.get('exchange') == exchange]
                    comparisons.append({'symbol': symbol, 'exchange': exchange, 'match': 'possible_overlap' if len(matches) == 1 else 'ambiguous' if len(matches) > 1 else 'unmatched'})
    # The present broker snapshot doesn't include available funds or last trade
    # timestamps. An apparently recent snapshot cannot establish either fact.
    reasons.extend(["Available cash is unavailable", "Holding price freshness is unverified"])
    return {"snapshot_status": status, "portfolio_ready": False, "reasons": list(dict.fromkeys(reasons)), "position_comparisons": comparisons}


def overall_readiness(snapshot: dict | None, *, as_of: datetime, funds: dict | None = None) -> dict:
    portfolio = inspect_portfolio(snapshot, as_of=as_of)
    if funds:
        portfolio['reasons'] = [reason for reason in portfolio['reasons'] if reason != 'Available cash is unavailable']
        portfolio['reasons'].append('Cash-only buying power has not been verified from broker funds figures')
    return {
        "as_of": as_of,
        "recommendations_ready": False,
        "checks": {
            "historical_identity": "unverified",
            "corporate_action_adjustments": "unverified",
            "historical_sessions": "unverified",
            "price_freshness": "unverified",
            "liquidity": "unavailable",
            "market_and_sector": "unavailable",
            "portfolio": portfolio,
            "funds_snapshot": "available_unverified" if funds else "missing",
            "backtesting": "not_completed",
            "paper_trading": "not_completed",
        },
    }
