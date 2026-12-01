"""Explicit user-supplied daily exchange-calendar records; no weekday inference."""
import csv
import hashlib
import io
from datetime import date, timedelta
from fastapi import HTTPException


def parse_calendar(content: str) -> tuple[list[dict], str]:
    if not content or len(content.encode('utf-8')) > 2_000_000:
        raise HTTPException(422, 'Calendar file is empty or exceeds 2 MB')
    try:
        reader = csv.DictReader(io.StringIO(content.lstrip('\ufeff')))
        if not reader.fieldnames:
            raise ValueError('Missing headers')
        reader.fieldnames = [name.strip().upper() for name in reader.fieldnames]
        if set(reader.fieldnames) != {'DATE', 'SESSION_TYPE'} or len(reader.fieldnames) != 2:
            raise ValueError('Expected DATE,SESSION_TYPE columns')
        days = {}
        for row in reader:
            day = date.fromisoformat((row['DATE'] or '').strip())
            kind = (row['SESSION_TYPE'] or '').strip().upper()
            if kind not in {'TRADING', 'CLOSED', 'SPECIAL', 'UNKNOWN'} or day in days:
                raise ValueError('Invalid session type or duplicate date')
            days[day] = kind
        if not days:
            raise ValueError('No calendar dates')
        first, last = min(days), max(days)
        if (last-first).days > 3660:
            raise ValueError('Calendar range exceeds ten years')
        if len(days) != (last-first).days + 1:
            raise ValueError('Include every calendar date in the covered period')
        return [{'session_date':day, 'session_type':days[day]} for day in sorted(days)], hashlib.sha256(content.encode('utf-8')).hexdigest()
    except (ValueError, TypeError, KeyError, csv.Error) as exc:
        raise HTTPException(422, f'Invalid calendar CSV: {exc}') from exc


def compare_sessions(calendar: list[dict], observed: set[date], start: date, end: date) -> dict:
    selected = {row['session_date']: row['session_type'] for row in calendar if start <= row['session_date'] <= end}
    expected = {day for day, kind in selected.items() if kind in {'TRADING', 'SPECIAL'}}
    closed_with_data = sorted(day for day in observed if start <= day <= end and selected.get(day) == 'CLOSED')
    unknown = [day for day, kind in selected.items() if kind == 'UNKNOWN']
    return {'calendar_days_covered': len(selected)-len(unknown), 'calendar_days_unknown': len(unknown), 'calendar_days_requested': (end-start).days+1, 'missing_session_candidates': sorted(expected-observed), 'closed_dates_with_candles': closed_with_data, 'source_verified': False}


def provisional_nse_csv(start: date, end: date) -> tuple[str, str]:
    """Generate review candidates; weekends remain unknown due to package limits."""
    if start > end or start < date(1996, 1, 1) or end > date(2026, 12, 31) or (end-start).days > 3660:
        raise ValueError('Provisional NSE calendar supports at most 10 years within 1996–2026')
    import pandas_market_calendars as mcal
    if mcal.__version__ != '5.7.0':
        raise ValueError('Unexpected calendar package version')
    schedule = mcal.get_calendar('NSE').schedule(start_date=start.isoformat(), end_date=end.isoformat())
    sessions = {value.date() for value in schedule.index}
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['DATE', 'SESSION_TYPE'])
    current = start
    while current <= end:
        kind = 'UNKNOWN' if current.weekday() >= 5 else 'TRADING' if current in sessions else 'CLOSED'
        writer.writerow([current.isoformat(), kind])
        current += timedelta(days=1)
    return buffer.getvalue(), f'pandas-market-calendars {mcal.__version__} NSE; provisional weekdays, weekends unknown'
