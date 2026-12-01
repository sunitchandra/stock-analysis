"""Source-referenced listing evidence; absence of a record means unknown."""
from datetime import date

# NSE's 18 August 2023 listing announcement identifies both this ISIN and date.
# The initial BE trading series differs from the current EQ series.
LISTINGS = {
    ('NSE', 'INE758E01017'): {
        'listing_date': date(2023, 8, 21),
        'source': 'https://nsearchives.nseindia.com/web/sites/default/files/2023-08/PR_list_18082023.pdf',
        'description': 'NSE announcement: Jio Financial Services, initially BE series',
    },
}


def classify_missing(exchange: str, isin: str, candidates: list[date], observed: set[date]) -> dict:
    evidence = LISTINGS.get((exchange, isin))
    if evidence is None:
        return {'listing_evidence': None, 'pre_listing_candidates': [], 'missing_session_candidates': candidates, 'listing_conflict': False}
    listing_date = evidence['listing_date']
    conflict = any(day < listing_date for day in observed)
    # Contradictory candles need investigation; never silently discard candidates.
    before = [] if conflict else [day for day in candidates if day < listing_date]
    remaining = candidates if conflict else [day for day in candidates if day >= listing_date]
    return {'listing_evidence': evidence, 'pre_listing_candidates': before, 'missing_session_candidates': remaining, 'listing_conflict': conflict}
