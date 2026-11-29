"""Retrieve current NIFTY 50 constituents; no historical membership is implied."""
import csv
import hashlib
import io
import re

from fastapi import HTTPException

SOURCE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
INDICES = {
    "nifty50": ("NIFTY 50", SOURCE_URL, 50),
    "niftynext50": ("NIFTY Next 50", "https://nsearchives.nseindia.com/content/indices/ind_niftynext50list.csv", 50),
    "nifty100": ("NIFTY 100", "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv", 100),
    "niftymidcap150": ("NIFTY Midcap 150", "https://nsearchives.nseindia.com/content/indices/ind_niftymidcap150list.csv", 150),
    "niftysmallcap250": ("NIFTY Smallcap 250", "https://nsearchives.nseindia.com/content/indices/ind_niftysmallcap250list.csv", 250),
}


def fetch_constituents(index_code="nifty50"):
    if index_code not in INDICES:
        raise HTTPException(404, "Unknown index")
    raise HTTPException(503, "Automatic NSE downloads are disabled; import a constituent CSV instead")


def parse_constituents(index_code: str, content: str):
    if index_code not in INDICES:
        raise HTTPException(404, "Unknown index")
    _, _, expected_count = INDICES[index_code]
    try:
        if len(content.encode("utf-8")) > 100_000:
            raise ValueError("Unexpected response size")
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
        if not {"Company Name", "Industry", "Symbol", "Series", "ISIN Code"}.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected CSV columns")
        rows, symbols, isins = [], set(), set()
        for row in reader:
            symbol, isin = row["Symbol"].strip(), row["ISIN Code"].strip()
            name, industry, series = row["Company Name"].strip(), row["Industry"].strip(), row["Series"].strip()
            if not symbol or not name or not industry or not series or not re.fullmatch(r"[A-Z0-9]{12}", isin) or symbol in symbols or isin in isins:
                raise ValueError("Invalid or duplicate constituent")
            symbols.add(symbol); isins.add(isin)
            rows.append({"symbol": symbol, "isin": isin, "name": name, "industry": industry, "series": series})
        if not expected_count - 5 <= len(rows) <= expected_count + 5:
            raise ValueError("Unexpected constituent count")
        return rows, hashlib.sha256(content.encode("utf-8")).hexdigest()
    except (UnicodeError, ValueError, KeyError, csv.Error) as exc:
        raise HTTPException(422, "Constituent CSV invalid; nothing saved") from exc
