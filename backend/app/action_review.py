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
