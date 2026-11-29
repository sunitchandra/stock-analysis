"""Validate user-provided reference files; downloaded content is untrusted."""
import csv
import hashlib
import io
import re
from datetime import datetime

from fastapi import HTTPException

SOURCES = {
    "securities": "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "symbol_changes": "https://nsearchives.nseindia.com/content/equities/symbolchange.csv",
    "corporate_actions": "https://www.nseindia.com/companies-listing/corporate-filings-actions?tabIndex=equity",
}


def parse_csv(kind: str, content: str):
    if kind not in SOURCES:
        raise HTTPException(404, "Unsupported reference file")
    if not content or len(content.encode("utf-8")) > 2_000_000:
        raise HTTPException(422, "File is empty or exceeds 2 MB")
    try:
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
        if not reader.fieldnames:
            raise ValueError("Missing headers")
        reader.fieldnames = [name.strip().upper() for name in reader.fieldnames]
        required = {
            "securities": {"SYMBOL", "NAME OF COMPANY", "SERIES", "ISIN NUMBER"},
            "symbol_changes": {"NAME OF THE COMPANY", "OLD SYMBOL", "NEW SYMBOL", "EFFECTIVE DATE"},
            "corporate_actions": {"SYMBOL", "COMPANY NAME", "SERIES", "PURPOSE", "EX-DATE"},
        }[kind]
        if not required.issubset(set(reader.fieldnames)):
            raise ValueError("Unexpected CSV columns")
        rows, seen = [], set()
        for raw in reader:
            row = {k: (v or "").strip() for k, v in raw.items() if k is not None}
            if not any(row.values()):
                continue
            if kind == "securities":
                symbol, isin, series, name = row["SYMBOL"], row["ISIN NUMBER"], row["SERIES"], row["NAME OF COMPANY"]
                if not symbol or not name or not series or not re.fullmatch(r"[A-Z0-9]{12}", isin):
                    raise ValueError("Invalid security row")
                key = (symbol, series)
                record = {"symbol": symbol, "isin": isin, "series": series, "name": name}
            elif kind == "symbol_changes":
                old, new, name = row["OLD SYMBOL"], row["NEW SYMBOL"], row["NAME OF THE COMPANY"]
                if not old or not new:
                    raise ValueError("Invalid symbol change")
                effective = _date(row["EFFECTIVE DATE"], required=True)
                key = (old, new, effective)
                record = {"old_symbol": old, "new_symbol": new, "name": name, "effective_date": effective}
            else:
                symbol, name, series, purpose = row["SYMBOL"], row["COMPANY NAME"], row["SERIES"], row["PURPOSE"]
                if not symbol or not name or not series or not purpose:
                    raise ValueError("Invalid corporate action")
                ex_date = _date(row["EX-DATE"], required=True)
                record_date = _date(row.get("RECORD DATE", ""), required=False)
                key = (symbol, series, purpose, ex_date, record_date)
                record = {"symbol": symbol, "name": name, "series": series, "purpose": purpose, "ex_date": ex_date, "record_date": record_date}
            if key in seen:
                raise ValueError("Duplicate rows")
            seen.add(key); rows.append(record)
        if not rows:
            raise ValueError("No records")
        return rows, hashlib.sha256(content.encode("utf-8")).hexdigest()
    except (ValueError, TypeError, csv.Error, KeyError) as exc:
        raise HTTPException(422, f"Invalid {kind} CSV: {exc}") from exc


def _date(value: str, required: bool):
    if value.strip().upper() in {"", "-", "NA", "N/A"}:
        if required:
            raise ValueError("Missing date")
        return None
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d-%b-%y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError("Invalid date")
