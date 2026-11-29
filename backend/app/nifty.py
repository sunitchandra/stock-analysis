"""Retrieve current NIFTY 50 constituents; no historical membership is implied."""
import csv
import hashlib
import io
import re

import httpx
from fastapi import HTTPException

SOURCE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"


def fetch_constituents():
    try:
        response = httpx.get(SOURCE_URL, timeout=20, follow_redirects=False, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv"})
        response.raise_for_status()
        content = response.content
        if len(content) > 100_000:
            raise ValueError("Unexpected response size")
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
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
        if not 45 <= len(rows) <= 55:
            raise ValueError("Unexpected constituent count")
        return rows, hashlib.sha256(content).hexdigest()
    except (httpx.HTTPError, UnicodeError, ValueError, KeyError) as exc:
        raise HTTPException(502, "NSE constituent list unavailable or invalid; nothing saved") from exc
