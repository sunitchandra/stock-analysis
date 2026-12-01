"""Conservative labels for reviewing user-imported corporate-action descriptions."""
import re


def possible_category(purpose: str) -> str:
    text = purpose.casefold()
    checks = (
        (r"\b(bonus)\b", "possible_bonus"),
        (r"\b(split|sub[\s-]?division|subdivided|consolidation)\b", "possible_split_or_consolidation"),
        (r"\bdividend\b", "possible_dividend"),
        (r"\b(de[\s-]?merger|demerged)\b", "possible_demerger"),
        (r"\b(merger|amalgamation)\b", "possible_merger"),
        (r"\bbuy[\s-]?back\b", "possible_buyback"),
        (r"\brights?\b", "possible_rights_issue"),
    )
    matches = [category for pattern, category in checks if re.search(pattern, text)]
    if len(matches) > 1:
        return "multiple_possible_events"
    return matches[0] if matches else "unclassified"


def surrounding_closes(ex_date, candles: list) -> dict:
    """Show adjacent observed closes, not proof of the event or its adjustment."""
    before = next((row for row in reversed(candles) if row['candle_date'] < ex_date), None)
    after = next((row for row in candles if row['candle_date'] >= ex_date), None)
    if before is None or after is None or before['close'] <= 0:
        return {'before_date': None, 'after_date': None, 'change_percent': None}
    return {'before_date': before['candle_date'], 'after_date': after['candle_date'], 'change_percent': float((after['close'] / before['close'] - 1) * 100)}


def merge_candidates(rows: list, candles: list) -> list[dict]:
    """Deduplicate identical imported rows while retaining every import reference.

    A symbol/series match is a candidate, not historical identity verification.
    """
    grouped = {}
    for row in rows:
        key = (row['symbol'], row['series'], row['purpose'], row['ex_date'], row['record_date'])
        if key not in grouped:
            grouped[key] = {'symbol': row['symbol'], 'series': row['series'], 'purpose': row['purpose'], 'ex_date': row['ex_date'], 'record_date': row['record_date'], 'possible_category': possible_category(row['purpose']), 'observed_closes': surrounding_closes(row['ex_date'], candles), 'sources': []}
        grouped[key]['sources'].append({'import_id': row['import_id'], 'sha256': row['sha256'], 'imported_at': row['imported_at'], 'source_url': row['source_url']})
    return sorted(grouped.values(), key=lambda event: (event['ex_date'], event['purpose']), reverse=True)


def prior_symbol_windows(symbol: str, changes: list, start, end) -> dict:
    """Follow an unambiguous backward chain; these are candidates, not ISIN proof."""
    current, boundary = symbol, end
    seen = {symbol}
    windows = []
    warning = None
    while True:
        possible = [row for row in changes if row['new_symbol'] == current and row['effective_date'] <= boundary]
        if not possible:
            break
        latest = max(row['effective_date'] for row in possible)
        if len(possible) != 1:
            warning = 'Multiple earlier symbol links require manual identity review'
            break
        row = possible[0]
        if row['old_symbol'] in seen:
            warning = 'Cycle in symbol changes requires manual identity review'
            break
        if latest <= start:
            break
        windows.append({'symbol': row['old_symbol'], 'before': latest, 'from': start, 'to': boundary})
        current, boundary = row['old_symbol'], latest
        seen.add(current)
        if len(windows) >= 20:
            warning = 'Symbol chain exceeds review limit'
            break
    # A predecessor applies only until the subsequent link's effective date;
    # a prior window starts at its own predecessor transition if one exists.
    for index in range(len(windows) - 1):
        windows[index]['from'] = max(start, windows[index + 1]['before'])
    return {'windows': windows, 'warning': warning}
