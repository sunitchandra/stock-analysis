"""Initial local-only API; market and broker integrations are not implemented."""
import hmac
import os
from decimal import Decimal
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import JSON, BigInteger, Column, Date, DateTime, ForeignKey, Integer, MetaData, Numeric, String, Table, UniqueConstraint, create_engine, func, select, text
from starlette.middleware.sessions import SessionMiddleware
from app import action_review, kite, nifty, historical, reference_data, portfolio_summary, research_readiness, exchange_calendar, listing_evidence

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

password = os.environ.get("APP_PASSWORD", "")
secret = os.environ.get("SESSION_SECRET", "")
database_url = os.environ.get("DATABASE_URL", "")
if not password or not secret or not database_url:
    raise RuntimeError("APP_PASSWORD, SESSION_SECRET and DATABASE_URL are required")

engine = create_engine(database_url, pool_pre_ping=True)
metadata = MetaData()
settings_versions = Table(
    "settings_versions", metadata,
    Column("id", Integer, primary_key=True),
    Column("trading_capital", Numeric(14, 2), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
instrument_snapshots = Table(
    "instrument_snapshots", metadata, Column("id", Integer, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("source", String(32), nullable=False), Column("record_count", Integer, nullable=False),
)
instruments = Table(
    "instruments", metadata, Column("id", Integer, primary_key=True),
    Column("snapshot_id", Integer, ForeignKey("instrument_snapshots.id"), nullable=False, index=True),
    Column("exchange", String(8), nullable=False), Column("symbol", String(80), nullable=False),
    Column("name", String(255), nullable=False), Column("instrument_token", BigInteger, nullable=False),
    Column("exchange_token", String(40), nullable=False), Column("tick_size", Numeric(16, 6), nullable=False),
    Column("lot_size", Integer, nullable=False), UniqueConstraint("snapshot_id", "exchange", "symbol"),
)
universe_snapshots = Table("universe_snapshots", metadata, Column("id", Integer, primary_key=True), Column("retrieved_at", DateTime(timezone=True), nullable=False, server_default=func.now()), Column("source_url", String(500), nullable=False), Column("content_sha256", String(64), nullable=False), Column("instrument_snapshot_id", Integer, ForeignKey("instrument_snapshots.id"), nullable=True), Column("index_code", String(40), nullable=False, server_default="nifty50"))
universe_members = Table("universe_members", metadata, Column("id", Integer, primary_key=True), Column("snapshot_id", Integer, ForeignKey("universe_snapshots.id"), nullable=False, index=True), Column("symbol", String(80), nullable=False), Column("isin", String(12), nullable=False), Column("name", String(255), nullable=False), Column("industry", String(255), nullable=False), Column("series", String(20), nullable=False), Column("instrument_id", Integer, ForeignKey("instruments.id"), nullable=True), UniqueConstraint("snapshot_id", "symbol"), UniqueConstraint("snapshot_id", "isin"))
portfolio_snapshots = Table("portfolio_snapshots", metadata, Column("id", Integer, primary_key=True), Column("retrieved_at", DateTime(timezone=True), nullable=False), Column("source", String(32), nullable=False), Column("holdings", JSON, nullable=False), Column("positions", JSON, nullable=False))
funds_snapshots = Table("funds_snapshots", metadata, Column("id", Integer, primary_key=True), Column("retrieved_at", DateTime(timezone=True), nullable=False), Column("source", String(32), nullable=False), Column("figures", JSON, nullable=False))
history_runs = Table("history_runs", metadata, Column("id", Integer, primary_key=True), Column("universe_member_id", Integer, ForeignKey("universe_members.id"), nullable=False), Column("symbol", String(80), nullable=False), Column("isin", String(12), nullable=False), Column("instrument_token", BigInteger, nullable=False), Column("interval", String(16), nullable=False), Column("requested_from", Date, nullable=False), Column("requested_to", Date, nullable=False), Column("source", String(32), nullable=False), Column("adjustment_basis", String(80), nullable=False), Column("status", String(24), nullable=False), Column("error", String(500), nullable=True), Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()), Column("completed_at", DateTime(timezone=True), nullable=True), Column("candle_count", Integer, nullable=False, server_default="0"))
historical_prices = Table("historical_prices", metadata, Column("id", Integer, primary_key=True), Column("run_id", Integer, ForeignKey("history_runs.id"), nullable=False, index=True), Column("candle_date", Date, nullable=False), Column("source_timestamp", DateTime(timezone=True), nullable=False), Column("open", Numeric(24, 8), nullable=False), Column("high", Numeric(24, 8), nullable=False), Column("low", Numeric(24, 8), nullable=False), Column("close", Numeric(24, 8), nullable=False), Column("volume", BigInteger, nullable=False), UniqueConstraint("run_id", "candle_date"))
benchmark_runs = Table('benchmark_runs', metadata, Column('id', Integer, primary_key=True), Column('symbol', String(80), nullable=False), Column('instrument_token', BigInteger, nullable=False), Column('requested_from', Date, nullable=False), Column('requested_to', Date, nullable=False), Column('source', String(32), nullable=False), Column('status', String(24), nullable=False), Column('created_at', DateTime(timezone=True), nullable=False, server_default=func.now()), Column('completed_at', DateTime(timezone=True)), Column('candle_count', Integer, nullable=False, server_default='0'), Column('error', String(500)))
benchmark_prices = Table('benchmark_prices', metadata, Column('id', Integer, primary_key=True), Column('run_id', Integer, ForeignKey('benchmark_runs.id'), nullable=False, index=True), Column('candle_date', Date, nullable=False), Column('source_timestamp', DateTime(timezone=True), nullable=False), Column('open', Numeric(24,8), nullable=False), Column('high', Numeric(24,8), nullable=False), Column('low', Numeric(24,8), nullable=False), Column('close', Numeric(24,8), nullable=False), Column('volume', BigInteger, nullable=False), UniqueConstraint('run_id','candle_date'))
calendar_imports = Table('calendar_imports', metadata, Column('id', Integer, primary_key=True), Column('exchange', String(8), nullable=False), Column('source_reference', String(500), nullable=False), Column('sha256', String(64), nullable=False), Column('start_date', Date, nullable=False), Column('end_date', Date, nullable=False), Column('imported_at', DateTime(timezone=True), nullable=False, server_default=func.now()))
calendar_days = Table('calendar_days', metadata, Column('id', Integer, primary_key=True), Column('import_id', Integer, ForeignKey('calendar_imports.id'), nullable=False, index=True), Column('session_date', Date, nullable=False), Column('session_type', String(16), nullable=False), UniqueConstraint('import_id','session_date'))
reference_imports = Table("reference_imports", metadata, Column("id", Integer, primary_key=True), Column("kind", String(32), nullable=False), Column("source_url", String(500), nullable=False), Column("sha256", String(64), nullable=False), Column("imported_at", DateTime(timezone=True), nullable=False, server_default=func.now()), Column("row_count", Integer, nullable=False))
security_reference = Table("security_reference", metadata, Column("id", Integer, primary_key=True), Column("import_id", Integer, ForeignKey("reference_imports.id"), nullable=False, index=True), Column("symbol", String(80), nullable=False), Column("isin", String(12), nullable=False), Column("series", String(20), nullable=False), Column("name", String(255), nullable=False))
symbol_changes = Table("symbol_changes", metadata, Column("id", Integer, primary_key=True), Column("import_id", Integer, ForeignKey("reference_imports.id"), nullable=False, index=True), Column("old_symbol", String(80), nullable=False), Column("new_symbol", String(80), nullable=False), Column("name", String(255), nullable=False), Column("effective_date", Date, nullable=False))
corporate_actions = Table("corporate_actions", metadata, Column("id", Integer, primary_key=True), Column("import_id", Integer, ForeignKey("reference_imports.id"), nullable=False, index=True), Column("symbol", String(80), nullable=False), Column("name", String(255), nullable=False), Column("series", String(20), nullable=False), Column("purpose", String(1000), nullable=False), Column("ex_date", Date, nullable=False), Column("record_date", Date, nullable=True))
research_runs = Table('research_runs', metadata, Column('id', Integer, primary_key=True), Column('created_at', DateTime(timezone=True), nullable=False, server_default=func.now()), Column('index_code', String(40), nullable=False, index=True), Column('snapshot_id', Integer, ForeignKey('universe_snapshots.id'), nullable=False), Column('strategy_version', String(80), nullable=False), Column('stock_count', Integer, nullable=False), Column('result', JSON, nullable=False))
app = FastAPI(title="Indian Stock Analysis", version="0.1.0")
app.add_middleware(SessionMiddleware, secret_key=secret, same_site="strict", https_only=False)


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Capital(BaseModel):
    trading_capital: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class HistoryRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=80)
    start_date: date
    end_date: date
    index_code: str = "nifty50"
    reuse_existing: bool = False


class BenchmarkRequest(BaseModel):
    start_date: date
    end_date: date


class CalendarImport(BaseModel):
    source_reference: str = Field(min_length=1, max_length=500)
    csv_text: str = Field(min_length=1, max_length=2_000_000)


class ReferenceImport(BaseModel):
    csv_text: str = Field(min_length=1, max_length=2_000_000)
    source_reference: str | None = Field(default=None, max_length=500)


class ResearchRunRequest(BaseModel):
    index_code: str = Field(default='nifty50', max_length=40)


def authenticated(request: Request) -> None:
    # Temporarily bypassed for local development. Restore this check before
    # exposing the application to any other users or networks.
    # if not request.session.get("authenticated"):
    #     raise HTTPException(status_code=401, detail="Authentication required")
    pass


def check_origin(request: Request) -> None:
    # Browser mutations are accepted only from the local UI. Non-browser clients
    # must explicitly provide the same Origin header.
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}:
        raise HTTPException(status_code=403, detail="Invalid origin")


app.include_router(kite.router, dependencies=[Depends(authenticated)])


@app.get("/api/v1/research/readiness", dependencies=[Depends(authenticated)])
def research_readiness_status() -> dict:
    """Report known blockers; this endpoint never creates a recommendation."""
    with engine.connect() as connection:
        snapshot = connection.execute(select(portfolio_snapshots).order_by(portfolio_snapshots.c.id.desc()).limit(1)).mappings().first()
        funds = connection.execute(select(funds_snapshots).order_by(funds_snapshots.c.id.desc()).limit(1)).mappings().first()
    return research_readiness.overall_readiness(dict(snapshot) if snapshot else None, as_of=datetime.now(timezone.utc), funds=dict(funds) if funds else None)


@app.get("/api/v1/funds/latest", dependencies=[Depends(authenticated)])
def latest_funds() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(funds_snapshots).order_by(funds_snapshots.c.id.desc()).limit(1)).mappings().first()
    return {"snapshot": {**row["figures"], "retrieved_at": row["retrieved_at"]} if row else None}


@app.post("/api/v1/funds/refresh", dependencies=[Depends(check_origin), Depends(authenticated)])
def refresh_funds() -> dict:
    snapshot = kite.fetch_equity_funds()
    timestamp = datetime.fromisoformat(snapshot.pop("retrieved_at"))
    with engine.begin() as connection:
        connection.execute(funds_snapshots.insert().values(retrieved_at=timestamp, source="kite", figures=snapshot))
    return {"snapshot": {**snapshot, "retrieved_at": timestamp}}


@app.middleware("http")
async def protect_kite_mutations(request: Request, call_next):
    if request.url.path.startswith("/api/v1/integrations/kite/") and request.method != "GET":
        if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}:
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=403, content={"detail": "Invalid origin"})
    return await call_next(request)


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}


@app.post("/api/v1/auth/login", dependencies=[Depends(check_origin)])
def login(payload: Login, request: Request) -> dict[str, str]:
    if not hmac.compare_digest(payload.password.encode(), password.encode()):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    request.session.clear()
    request.session["authenticated"] = True
    return {"status": "authenticated"}


@app.post("/api/v1/auth/logout", dependencies=[Depends(check_origin), Depends(authenticated)])
def logout(request: Request) -> dict[str, str]:
    request.session.clear()
    return {"status": "signed out"}


@app.get("/api/v1/status", dependencies=[Depends(authenticated)])
def status() -> dict[str, str]:
    return {"market_data": "not connected", "portfolio": "not connected", "recommendations": "not available"}


@app.get("/api/v1/settings/capital", dependencies=[Depends(authenticated)])
def get_capital() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(settings_versions).order_by(settings_versions.c.id.desc()).limit(1)).mappings().first()
    return {"trading_capital": str(row["trading_capital"]) if row else None, "version": row["id"] if row else None}


@app.put("/api/v1/settings/capital", dependencies=[Depends(check_origin), Depends(authenticated)])
def set_capital(payload: Capital) -> dict:
    with engine.begin() as connection:
        result = connection.execute(settings_versions.insert().values(trading_capital=payload.trading_capital))
        version = result.inserted_primary_key[0]
    return {"trading_capital": str(payload.trading_capital), "version": version}


@app.get("/api/v1/portfolio/latest", dependencies=[Depends(authenticated)])
def latest_portfolio() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(portfolio_snapshots).order_by(portfolio_snapshots.c.retrieved_at.desc(), portfolio_snapshots.c.id.desc()).limit(1)).mappings().first()
    return {"snapshot": {"id": row["id"], "retrieved_at": row["retrieved_at"], "holdings": row["holdings"], "positions": row["positions"], "summary": portfolio_summary.summarize(row["holdings"], row["positions"])} if row else None}


@app.post("/api/v1/portfolio/refresh", dependencies=[Depends(check_origin), Depends(authenticated)])
def refresh_portfolio() -> dict:
    snapshot = kite.fetch_portfolio()
    with engine.begin() as connection:
        result = connection.execute(portfolio_snapshots.insert().values(retrieved_at=datetime.fromisoformat(snapshot["retrieved_at"]), source="kite", holdings=snapshot["holdings"], positions=snapshot["positions"]))
        snapshot_id = result.inserted_primary_key[0]
    return {"snapshot": {"id": snapshot_id, **snapshot, "summary": portfolio_summary.summarize(snapshot["holdings"], snapshot["positions"])}}


@app.post("/api/v1/instruments/sync", dependencies=[Depends(check_origin), Depends(authenticated)])
def sync_instruments() -> dict:
    records = kite.fetch_equity_instruments()
    with engine.begin() as connection:
        result = connection.execute(instrument_snapshots.insert().values(source="kite", record_count=len(records)))
        snapshot_id = result.inserted_primary_key[0]
        for start in range(0, len(records), 500):
            connection.execute(instruments.insert(), [{**row, "snapshot_id": snapshot_id} for row in records[start:start + 500]])
    return {"snapshot_id": snapshot_id, "count": len(records)}


@app.get("/api/v1/instruments/status", dependencies=[Depends(authenticated)])
def instruments_status() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(instrument_snapshots).order_by(instrument_snapshots.c.id.desc()).limit(1)).mappings().first()
    return {"snapshot_id": row["id"], "count": row["record_count"], "retrieved_at": row["created_at"]} if row else {"snapshot_id": None, "count": 0, "retrieved_at": None}


@app.get("/api/v1/instruments", dependencies=[Depends(authenticated)])
def list_instruments(search: str = Query(default="", max_length=80), exchange: str = "", sort: str = "symbol", direction: str = "asc", offset: int = Query(default=0, ge=0), limit: int = Query(default=25, ge=1, le=100)) -> dict:
    sortable = {name: instruments.c[name] for name in ("symbol", "name", "exchange", "instrument_token", "tick_size", "lot_size")}
    if sort not in sortable or direction not in {"asc", "desc"} or exchange not in {"", "NSE", "BSE"}:
        raise HTTPException(422, "Invalid sort, direction or exchange")
    with engine.connect() as connection:
        snapshot_id = connection.scalar(select(func.max(instrument_snapshots.c.id)) )
        if snapshot_id is None:
            return {"items": [], "total": 0, "snapshot_id": None, "offset": offset, "limit": limit}
        filters = [instruments.c.snapshot_id == snapshot_id]
        if exchange:
            filters.append(instruments.c.exchange == exchange)
        if search.strip():
            term = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            filters.append(instruments.c.symbol.ilike(f"%{term}%", escape="\\") | instruments.c.name.ilike(f"%{term}%", escape="\\"))
        total = connection.scalar(select(func.count()).select_from(instruments).where(*filters))
        column = sortable[sort]
        order = column.asc() if direction == "asc" else column.desc()
        rows = connection.execute(select(instruments).where(*filters).order_by(order, instruments.c.id.asc()).offset(offset).limit(limit)).mappings().all()
    return {"items": [{"exchange": r["exchange"], "symbol": r["symbol"], "name": r["name"], "instrument_token": r["instrument_token"], "tick_size": str(r["tick_size"]), "lot_size": r["lot_size"]} for r in rows], "total": total, "snapshot_id": snapshot_id, "offset": offset, "limit": limit}


@app.post("/api/v1/universe/nifty50/sync", dependencies=[Depends(check_origin), Depends(authenticated)])
def sync_nifty50() -> dict:
    return _sync_index("nifty50", *nifty.fetch_constituents())


def _sync_index(index_code: str, members: list, digest: str) -> dict:
    with engine.begin() as connection:
        instrument_snapshot_id = connection.scalar(select(func.max(instrument_snapshots.c.id)))
        matches = {}
        if instrument_snapshot_id:
            matches = dict(connection.execute(select(instruments.c.symbol, instruments.c.id).where(instruments.c.snapshot_id == instrument_snapshot_id, instruments.c.exchange == "NSE")).all())
        snapshot_id = connection.execute(universe_snapshots.insert().values(index_code=index_code, source_url=nifty.INDICES[index_code][1], content_sha256=digest, instrument_snapshot_id=instrument_snapshot_id)).inserted_primary_key[0]
        connection.execute(universe_members.insert(), [{**m, "snapshot_id": snapshot_id, "instrument_id": matches.get(m["symbol"]) if m["series"] == "EQ" else None} for m in members])
    return {"snapshot_id": snapshot_id, "count": len(members), "symbol_matches": sum(1 for m in members if m["series"] == "EQ" and m["symbol"] in matches)}


@app.get("/api/v1/universe/nifty50", dependencies=[Depends(authenticated)])
def get_nifty50() -> dict:
    return _get_index("nifty50")


def _get_index(index_code: str) -> dict:
    with engine.connect() as connection:
        snapshot = connection.execute(select(universe_snapshots).where(universe_snapshots.c.index_code == index_code).order_by(universe_snapshots.c.id.desc()).limit(1)).mappings().first()
        if not snapshot:
            return {"snapshot": None, "members": []}
        rows = connection.execute(select(universe_members.c.symbol, universe_members.c.name, universe_members.c.industry, universe_members.c.isin, universe_members.c.series, instruments.c.instrument_token).select_from(universe_members.outerjoin(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot["id"]).order_by(universe_members.c.symbol)).mappings().all()
        reference_id = connection.scalar(select(func.max(reference_imports.c.id)).where(reference_imports.c.kind == "securities"))
        current_by_isin = {}
        latest_tokens = {}
        if reference_id:
            refs = connection.execute(select(security_reference.c.isin, security_reference.c.symbol, security_reference.c.series).where(security_reference.c.import_id == reference_id)).all()
            for isin, symbol, series in refs:
                current_by_isin.setdefault(isin, []).append((symbol, series))
            latest_id = connection.scalar(select(func.max(instrument_snapshots.c.id)))
            latest_tokens = dict(connection.execute(select(instruments.c.symbol, instruments.c.instrument_token).where(instruments.c.snapshot_id == latest_id, instruments.c.exchange == "NSE")).all())
    members = []
    for row in rows:
        item = dict(row)
        item["kite_symbol"] = row["symbol"] if row["series"] == "EQ" and row["instrument_token"] is not None else None
        item["identity_status"] = "reference_unavailable"
        if reference_id:
            candidates = current_by_isin.get(row["isin"], [])
            kite_symbol = kite.nse_listing_symbol(row["symbol"], row["series"])
            token = latest_tokens.get(kite_symbol) if kite_symbol else None
            reference_matches = len(candidates) == 1 and candidates[0] == (row["symbol"], row["series"])
            valid = reference_matches and token is not None and (row["series"] == "BE" or token == row["instrument_token"])
            item["identity_status"] = ("trade_for_trade_review" if row["series"] == "BE" else "matched_unverified") if valid else "review_required"
            if valid:
                item["kite_symbol"] = kite_symbol
                item["instrument_token"] = token
            else:
                item["instrument_token"] = None
                item["kite_symbol"] = None
        members.append(item)
    return {"snapshot": {"retrieved_at": snapshot["retrieved_at"], "source_url": snapshot["source_url"], "instrument_snapshot_id": snapshot["instrument_snapshot_id"]}, "members": members}


@app.get("/api/v1/universe/indices", dependencies=[Depends(authenticated)])
def list_indices() -> dict:
    indices = []
    for code, (name, _, _) in nifty.INDICES.items():
        data = _get_index(code)
        indices.append({"code": code, "name": name, "snapshot": data["snapshot"], "count": len(data["members"])})
    return {"indices": indices}


@app.get("/api/v1/universe/indices/{index_code}", dependencies=[Depends(authenticated)])
def get_index(index_code: str) -> dict:
    if index_code not in nifty.INDICES:
        raise HTTPException(404, "Unknown index")
    return _get_index(index_code)


@app.post("/api/v1/universe/indices/{index_code}/sync", dependencies=[Depends(check_origin), Depends(authenticated)])
def sync_index(index_code: str) -> dict:
    if index_code not in nifty.INDICES:
        raise HTTPException(404, "Unknown index")
    return _sync_index(index_code, *nifty.fetch_constituents(index_code))


@app.post("/api/v1/universe/indices/{index_code}/import", dependencies=[Depends(check_origin), Depends(authenticated)])
def import_index(index_code: str, payload: ReferenceImport) -> dict:
    if index_code not in nifty.INDICES:
        raise HTTPException(404, "Unknown index")
    return _sync_index(index_code, *nifty.parse_constituents(index_code, payload.csv_text))


@app.post("/api/v1/history/daily/ingest", dependencies=[Depends(check_origin), Depends(authenticated)])
def ingest_daily(payload: HistoryRequest) -> dict:
    if payload.index_code not in nifty.INDICES:
        raise HTTPException(422, "Unknown index")
    today_ist = datetime.now(historical.IST).date()
    if payload.start_date > payload.end_date or payload.end_date >= today_ist:
        raise HTTPException(422, "Select a period of at most 10 years ending before today in IST")
    try:
        max_end = payload.start_date.replace(year=payload.start_date.year + 10)
    except ValueError:
        max_end = payload.start_date.replace(year=payload.start_date.year + 10, day=28)
    if payload.end_date > max_end:
        raise HTTPException(422, "Select a period of at most 10 years ending before today in IST")
    with engine.begin() as connection:
        snapshot_id = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == payload.index_code))
        row = connection.execute(select(universe_members.c.id, universe_members.c.symbol, universe_members.c.isin, universe_members.c.series, instruments.c.instrument_token).select_from(universe_members.join(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot_id, universe_members.c.symbol == payload.symbol, universe_members.c.series == "EQ")).mappings().first()
        if not row:
            raise HTTPException(404, "Current index symbol is unavailable, unmatched, or not an eligible EQ listing")
        reference_id = connection.scalar(select(func.max(reference_imports.c.id)).where(reference_imports.c.kind == "securities"))
        if reference_id:
            current = connection.execute(select(security_reference.c.symbol).where(security_reference.c.import_id == reference_id, security_reference.c.isin == row["isin"], security_reference.c.series == "EQ")).scalars().all()
            latest_instruments_id = connection.scalar(select(func.max(instrument_snapshots.c.id)))
            latest_token = connection.scalar(select(instruments.c.instrument_token).where(instruments.c.snapshot_id == latest_instruments_id, instruments.c.exchange == "NSE", instruments.c.symbol == row["symbol"]))
            if len(current) != 1 or current[0] != row["symbol"] or latest_token != row["instrument_token"]:
                raise HTTPException(409, "Security mapping differs from the current reference; review and update the index snapshot")
        if payload.reuse_existing:
            existing = connection.execute(select(history_runs.c.id, history_runs.c.candle_count).select_from(history_runs.join(universe_members, history_runs.c.universe_member_id == universe_members.c.id)).where(history_runs.c.isin == row["isin"], history_runs.c.symbol == row["symbol"], history_runs.c.instrument_token == row["instrument_token"], universe_members.c.series == row["series"], history_runs.c.source == "kite", history_runs.c.interval == "day", history_runs.c.status == "complete", history_runs.c.requested_from <= payload.start_date, history_runs.c.requested_to >= payload.end_date).order_by(history_runs.c.id.desc()).limit(1)).mappings().first()
            if existing:
                return {"run_id": existing["id"], "candle_count": existing["candle_count"], "status": "complete", "reused": True, "analysis_ready": False}
        run_id = connection.execute(history_runs.insert().values(universe_member_id=row["id"], symbol=row["symbol"], isin=row["isin"], instrument_token=row["instrument_token"], interval="day", requested_from=payload.start_date, requested_to=payload.end_date, source="kite", adjustment_basis="provider_adjusted_unverified", status="running")).inserted_primary_key[0]
    try:
        candles = historical.fetch_daily(row["instrument_token"], payload.start_date, payload.end_date)
        with engine.begin() as connection:
            for start in range(0, len(candles), 500):
                connection.execute(historical_prices.insert(), [{**candle, "run_id": run_id} for candle in candles[start:start + 500]])
            connection.execute(history_runs.update().where(history_runs.c.id == run_id).values(status="complete" if candles else "no_data", completed_at=func.now(), candle_count=len(candles)))
    except HTTPException as exc:
        with engine.begin() as connection:
            connection.execute(history_runs.update().where(history_runs.c.id == run_id).values(status="failed", error=str(exc.detail)[:500], completed_at=func.now()))
        raise
    return {"run_id": run_id, "candle_count": len(candles), "status": "complete" if candles else "no_data", "reused": False, "analysis_ready": False}


@app.get("/api/v1/history/daily/coverage", dependencies=[Depends(authenticated)])
def daily_coverage(index_code: str = "nifty50") -> dict:
    if index_code not in nifty.INDICES:
        raise HTTPException(422, "Unknown index")
    with engine.connect() as connection:
        snapshot_id = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == index_code))
        members = connection.execute(select(universe_members.c.symbol, universe_members.c.isin, universe_members.c.series, universe_members.c.instrument_id, instruments.c.instrument_token).select_from(universe_members.outerjoin(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot_id).order_by(universe_members.c.symbol)).mappings().all()
        output = []
        for member in members:
            run = connection.execute(select(history_runs).where(history_runs.c.isin == member["isin"], history_runs.c.interval == "day").order_by(history_runs.c.id.desc()).limit(1)).mappings().first()
            entry = {"symbol": member["symbol"], "isin": member["isin"], "mapped": member["series"] == "EQ" and member["instrument_id"] is not None, "latest_run": None}
            if run:
                dates = list(connection.scalars(select(historical_prices.c.candle_date).where(historical_prices.c.run_id == run["id"]).order_by(historical_prices.c.candle_date)).all())
                candidates = historical.candidate_weekday_gaps(run["requested_from"], run["requested_to"], set(dates)) if run["status"] in {"complete", "no_data"} else []
                run_series = connection.scalar(select(universe_members.c.series).where(universe_members.c.id == run["universe_member_id"]))
                entry["latest_run"] = {"id": run["id"], "status": run["status"], "requested_from": run["requested_from"], "requested_to": run["requested_to"], "first_candle": dates[0] if dates else None, "last_candle": dates[-1] if dates else None, "candle_count": run["candle_count"], "retrieved_at": run["completed_at"], "source": run["source"], "adjustment_basis": run["adjustment_basis"], "candidate_weekday_count": len(candidates), "candidate_weekdays": candidates[:30], "error": run["error"], "identity_differs": run["symbol"] != member["symbol"] or run_series != member["series"] or run["instrument_token"] != member["instrument_token"], "analysis_ready": False}
            output.append(entry)
    return {"universe": f"current_{index_code}", "snapshot_available": snapshot_id is not None, "calendar_status": "unverified", "coverage": output}


@app.get('/api/v1/research/index-preview', dependencies=[Depends(authenticated)])
def index_research_preview(index_code: str = 'nifty50', symbol: str = Query(default='', max_length=80)) -> dict:
    """Unverified technical research only; no actionable recommendations."""
    if index_code not in nifty.INDICES:
        raise HTTPException(422, 'Unknown index')
    import pandas as pd
    from app import research_preview, research_features
    today = datetime.now(historical.IST).date()
    result = []
    with engine.connect() as connection:
        benchmark_run = connection.execute(select(benchmark_runs).order_by(benchmark_runs.c.id.desc()).limit(1)).mappings().first()
        benchmark_frame = None
        if benchmark_run and benchmark_run['status'] == 'complete':
            benchmark_rows = connection.execute(select(benchmark_prices.c.candle_date, benchmark_prices.c.open, benchmark_prices.c.high, benchmark_prices.c.low, benchmark_prices.c.close, benchmark_prices.c.volume).where(benchmark_prices.c.run_id == benchmark_run['id'], benchmark_prices.c.candle_date < today).order_by(benchmark_prices.c.candle_date)).mappings().all()
            if benchmark_rows:
                benchmark_index = pd.DatetimeIndex([datetime.combine(row['candle_date'] + timedelta(days=1), time.min, tzinfo=historical.IST) for row in benchmark_rows])
                benchmark_frame = pd.DataFrame([{key: row[key] for key in ('open','high','low','close','volume')} for row in benchmark_rows], index=benchmark_index)
                benchmark_frame['is_complete'] = True
        snapshot_id = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == index_code))
        query = select(universe_members.c.symbol, universe_members.c.name, universe_members.c.industry, universe_members.c.isin, universe_members.c.series, instruments.c.instrument_token).select_from(universe_members.outerjoin(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot_id)
        if symbol:
            query = query.where(universe_members.c.symbol == symbol)
        members = connection.execute(query.order_by(universe_members.c.symbol)).mappings().all()
        for member in members:
            item = {'symbol': member['symbol'], 'name': member['name'], 'industry': member['industry'], 'isin': member['isin'], 'recommendation': 'NO TRADE', 'status': 'NO HISTORY', 'score': None, 'checks': [], 'price': None, 'price_date': None, 'run_id': None, 'benchmark_status': 'unavailable', 'reason': 'No completed matching history.'}
            run = connection.execute(select(history_runs).where(history_runs.c.isin == member['isin'], history_runs.c.interval == 'day').order_by(history_runs.c.id.desc()).limit(1)).mappings().first()
            if run and run['status'] == 'complete' and member['series'] == 'EQ' and run['symbol'] == member['symbol'] and run['instrument_token'] == member['instrument_token']:
                rows = connection.execute(select(historical_prices.c.candle_date, historical_prices.c.open, historical_prices.c.high, historical_prices.c.low, historical_prices.c.close, historical_prices.c.volume).where(historical_prices.c.run_id == run['id'], historical_prices.c.candle_date < today).order_by(historical_prices.c.candle_date)).mappings().all()
                if rows:
                    # Midnight of the next day is a conservative upper bound, not a verified exchange close.
                    index = pd.DatetimeIndex([datetime.combine(row['candle_date'] + timedelta(days=1), time.min, tzinfo=historical.IST) for row in rows])
                    frame = pd.DataFrame([{key: row[key] for key in ('open', 'high', 'low', 'close', 'volume')} for row in rows], index=index)
                    frame['is_complete'] = True
                    try:
                        item.update(research_preview.preview(frame, as_of=pd.Timestamp(datetime.now(timezone.utc))))
                        item.update({'price': float(rows[-1]['close']), 'price_date': rows[-1]['candle_date'], 'price_age_calendar_days': (today - rows[-1]['candle_date']).days, 'run_id': run['id'], 'reason': 'Research preview only; data, liquidity, market and sector checks remain unverified.'})
                        try:
                            comparison = research_features.benchmark_observation(frame, benchmark_frame, as_of=pd.Timestamp(datetime.now(timezone.utc)))
                            item.update({'benchmark_status': comparison['status'], 'relative_return': comparison['relative_return'], 'benchmark_lookback': comparison['lookback'], 'benchmark_run_id': benchmark_run['id'] if benchmark_frame is not None else None})
                            item['benchmark_evidence'] = {'stock_return': comparison.get('stock_return'), 'benchmark_return': comparison.get('benchmark_return'), 'stock_bars_in_window': comparison.get('stock_bars_in_window'), 'missing_benchmark_bars': comparison.get('missing_benchmark_bars'), 'period_from': (comparison['first_bar_end'] - pd.Timedelta(days=1)).date() if comparison.get('first_bar_end') is not None else None, 'period_to': (comparison['last_bar_end'] - pd.Timedelta(days=1)).date() if comparison.get('last_bar_end') is not None else None, 'calendar_days_since_stock_close': (today - rows[-1]['candle_date']).days}
                        except (ValueError, ArithmeticError, TypeError, OverflowError):
                            item.update({'benchmark_status': 'invalid_data', 'relative_return': None})
                    except (ValueError, ArithmeticError, TypeError, OverflowError):
                        item.update({'status': 'INVALID DATA', 'reason': 'Saved candles failed validation.'})
            elif run:
                item.update({'status': 'REVIEW REQUIRED', 'run_id': run['id'], 'reason': 'Latest retrieval failed or its security mapping differs from the selected index.'})
            item['validation_blockers'] = research_preview.validation_blockers(item['status'])
            result.append(item)
    return {'index_code': index_code, 'snapshot_available': snapshot_id is not None, 'snapshot_id': snapshot_id, 'generated_at': datetime.now(timezone.utc), 'research_only': True, 'strategy_version': 'swing-breakout-preview-1', 'items': result}


@app.post('/api/v1/research/runs', dependencies=[Depends(check_origin), Depends(authenticated)])
def save_research_run(payload: ResearchRunRequest) -> dict:
    """Recompute and append a research-only snapshot, including rejected results."""
    result = index_research_preview(payload.index_code, symbol='')
    if not result['snapshot_available'] or not result['items']:
        raise HTTPException(409, 'No index constituents are available to save')
    with engine.begin() as connection:
        run_id = connection.execute(research_runs.insert().values(index_code=payload.index_code, snapshot_id=result['snapshot_id'], strategy_version=result['strategy_version'], stock_count=len(result['items']), result=jsonable_encoder(result))).inserted_primary_key[0]
    return {'id': run_id, 'stock_count': len(result['items']), 'research_only': True}


@app.get('/api/v1/research/runs', dependencies=[Depends(authenticated)])
def list_research_runs(index_code: str = 'nifty50', limit: int = Query(default=25, ge=1, le=100)) -> dict:
    if index_code not in nifty.INDICES:
        raise HTTPException(422, 'Unknown index')
    with engine.connect() as connection:
        rows = connection.execute(select(research_runs.c.id, research_runs.c.created_at, research_runs.c.index_code, research_runs.c.snapshot_id, research_runs.c.strategy_version, research_runs.c.stock_count).where(research_runs.c.index_code == index_code).order_by(research_runs.c.id.desc()).limit(limit)).mappings().all()
    return {'items': [dict(row) for row in rows]}


@app.get('/api/v1/research/runs/{run_id}', dependencies=[Depends(authenticated)])
def get_research_run(run_id: int) -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(research_runs).where(research_runs.c.id == run_id)).mappings().first()
    if not row:
        raise HTTPException(404, 'Research run not found')
    return dict(row)


@app.get('/api/v1/research/stock-history', dependencies=[Depends(authenticated)])
def stock_research_history(index_code: str = 'nifty50', symbol: str = Query(min_length=1, max_length=80), offset: int = Query(default=0, ge=0), limit: int = Query(default=25, ge=1, le=100)) -> dict:
    """Return saved stock observations by ISIN across all saved index reviews."""
    if index_code not in nifty.INDICES:
        raise HTTPException(422, 'Unknown index')
    with engine.connect() as connection:
        snapshot = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == index_code))
        isin = connection.scalar(select(universe_members.c.isin).where(universe_members.c.snapshot_id == snapshot, universe_members.c.symbol == symbol))
        if not isin:
            raise HTTPException(404, 'Stock is not in the selected current index snapshot')
        runs = connection.execute(select(research_runs.c.id, research_runs.c.created_at, research_runs.c.index_code, research_runs.c.snapshot_id, research_runs.c.strategy_version, research_runs.c.result).order_by(research_runs.c.id.desc())).mappings()
        matched = []
        for run in runs:
            item = next((item for item in run['result'].get('items', []) if item.get('isin') == isin), None)
            if item is not None:
                matched.append({'id':run['id'], 'created_at':run['created_at'], 'index_code':run['index_code'], 'snapshot_id':run['snapshot_id'], 'strategy_version':run['strategy_version'], 'item':item})
    return {'isin':isin, 'items':matched[offset:offset+limit], 'total':len(matched), 'offset':offset, 'research_only':True}


@app.get('/api/v1/research/benchmark', dependencies=[Depends(authenticated)])
def benchmark_status() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(benchmark_runs).order_by(benchmark_runs.c.id.desc()).limit(1)).mappings().first()
    return {'latest_run': dict(row) if row else None}


@app.get('/api/v1/calendar/nse', dependencies=[Depends(authenticated)])
def get_calendar() -> dict:
    with engine.connect() as connection:
        row = connection.execute(select(calendar_imports).where(calendar_imports.c.exchange == 'NSE').order_by(calendar_imports.c.id.desc()).limit(1)).mappings().first()
    return {'latest_import': dict(row) if row else None, 'source_verified': False}


@app.post('/api/v1/calendar/nse/import', dependencies=[Depends(check_origin), Depends(authenticated)])
def import_calendar(payload: CalendarImport) -> dict:
    source = payload.source_reference.strip()
    if not source:
        raise HTTPException(422, 'A source reference is required')
    return _save_calendar(payload.csv_text, source)


def _save_calendar(content: str, source: str) -> dict:
    rows, digest = exchange_calendar.parse_calendar(content)
    with engine.begin() as connection:
        import_id = connection.execute(calendar_imports.insert().values(exchange='NSE', source_reference=source, sha256=digest, start_date=rows[0]['session_date'], end_date=rows[-1]['session_date'])).inserted_primary_key[0]
        for start in range(0, len(rows), 500):
            connection.execute(calendar_days.insert(), [{**row, 'import_id':import_id} for row in rows[start:start+500]])
    return {'import_id': import_id, 'count':len(rows), 'start_date':rows[0]['session_date'], 'end_date':rows[-1]['session_date'], 'source_verified':False}


@app.post('/api/v1/calendar/nse/generate-provisional', dependencies=[Depends(check_origin), Depends(authenticated)])
def generate_provisional_calendar(payload: BenchmarkRequest) -> dict:
    if payload.end_date >= datetime.now(historical.IST).date():
        raise HTTPException(422, 'Choose a historical period ending before today in IST')
    try:
        content, source = exchange_calendar.provisional_nse_csv(payload.start_date, payload.end_date)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _save_calendar(content, source)


@app.post('/api/v1/research/benchmark/refresh', dependencies=[Depends(check_origin), Depends(authenticated)])
def refresh_benchmark(payload: BenchmarkRequest) -> dict:
    today = datetime.now(historical.IST).date()
    try:
        latest_end = payload.start_date.replace(year=payload.start_date.year + 10)
    except ValueError:
        latest_end = payload.start_date.replace(year=payload.start_date.year + 10, day=28)
    if payload.start_date > payload.end_date or payload.end_date >= today or payload.end_date > latest_end:
        raise HTTPException(422, 'Select a period of at most 10 years ending before today in IST')
    token = kite.resolve_nifty50_token()
    with engine.begin() as connection:
        run_id = connection.execute(benchmark_runs.insert().values(symbol='NSE:NIFTY 50', instrument_token=token, requested_from=payload.start_date, requested_to=payload.end_date, source='kite', status='running')).inserted_primary_key[0]
    try:
        rows = historical.fetch_daily(token, payload.start_date, payload.end_date)
        with engine.begin() as connection:
            for start in range(0, len(rows), 500):
                connection.execute(benchmark_prices.insert(), [{**row, 'run_id':run_id} for row in rows[start:start+500]])
            connection.execute(benchmark_runs.update().where(benchmark_runs.c.id == run_id).values(status='complete' if rows else 'no_data', completed_at=func.now(), candle_count=len(rows)))
    except HTTPException as exc:
        with engine.begin() as connection:
            connection.execute(benchmark_runs.update().where(benchmark_runs.c.id == run_id).values(status='failed', error=str(exc.detail)[:500], completed_at=func.now()))
        raise
    return {'run_id':run_id, 'status':'complete' if rows else 'no_data', 'candle_count':len(rows), 'verified':False}


@app.get('/api/v1/research/price-history', dependencies=[Depends(authenticated)])
def research_price_history(index_code: str = 'nifty50', symbol: str = Query(min_length=1, max_length=80)) -> dict:
    """Return one saved daily run and calculated averages for research only."""
    if index_code not in nifty.INDICES:
        raise HTTPException(422, 'Unknown index')
    import math
    import pandas as pd
    from app.indicators import calculate_indicators
    today = datetime.now(historical.IST).date()
    with engine.connect() as connection:
        snapshot = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == index_code))
        member = connection.execute(select(universe_members.c.symbol, universe_members.c.isin, universe_members.c.series, instruments.c.instrument_token).select_from(universe_members.outerjoin(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot, universe_members.c.symbol == symbol)).mappings().first()
        if not member:
            raise HTTPException(404, 'Stock is not in the selected current index snapshot')
        run = connection.execute(select(history_runs).where(history_runs.c.isin == member['isin'], history_runs.c.interval == 'day').order_by(history_runs.c.id.desc()).limit(1)).mappings().first()
        if not run or run['status'] != 'complete' or member['series'] != 'EQ' or run['symbol'] != member['symbol'] or run['instrument_token'] != member['instrument_token']:
            return {'symbol': symbol, 'index_code': index_code, 'status': 'unavailable', 'candles': [], 'research_only': True}
        rows = connection.execute(select(historical_prices.c.candle_date, historical_prices.c.open, historical_prices.c.high, historical_prices.c.low, historical_prices.c.close, historical_prices.c.volume).where(historical_prices.c.run_id == run['id'], historical_prices.c.candle_date < today).order_by(historical_prices.c.candle_date)).mappings().all()
    if not rows:
        return {'symbol': symbol, 'index_code': index_code, 'status': 'unavailable', 'candles': [], 'research_only': True}
    index = pd.DatetimeIndex([datetime.combine(row['candle_date'] + timedelta(days=1), time.min, tzinfo=historical.IST) for row in rows])
    frame = pd.DataFrame([{key: row[key] for key in ('open', 'high', 'low', 'close', 'volume')} for row in rows], index=index)
    frame['is_complete'] = True
    try:
        indicators = calculate_indicators(frame, as_of=pd.Timestamp(datetime.now(timezone.utc)))
    except (ValueError, ArithmeticError, TypeError, OverflowError) as exc:
        raise HTTPException(422, 'Saved candles failed validation') from exc
    candles = []
    for i, row in enumerate(rows):
        values = indicators.iloc[i]
        def finite(name):
            value = float(values[name])
            return value if math.isfinite(value) else None
        candles.append({'date': row['candle_date'], 'open': float(row['open']), 'high': float(row['high']), 'low': float(row['low']), 'close': float(row['close']), 'volume': row['volume'], 'ema_20': finite('ema_fast'), 'ema_50': finite('ema_slow'), 'sma_200': finite('sma_long')})
    return {'symbol': symbol, 'isin': member['isin'], 'index_code': index_code, 'status': 'available', 'run_id': run['id'], 'source': run['source'], 'adjustment_basis': run['adjustment_basis'], 'research_only': True, 'candles': candles}


@app.get("/api/v1/history/daily/summary", dependencies=[Depends(authenticated)])
def history_summary() -> dict:
    """Count distinct current constituents by their latest retrieval, across indices."""
    with engine.connect() as connection:
        snapshots = select(func.max(universe_snapshots.c.id)).group_by(universe_snapshots.c.index_code)
        isins = select(universe_members.c.isin).where(universe_members.c.snapshot_id.in_(snapshots)).distinct()
        latest = select(history_runs.c.isin, func.max(history_runs.c.id).label("run_id")).where(history_runs.c.interval == "day", history_runs.c.isin.in_(isins)).group_by(history_runs.c.isin).subquery()
        count = connection.scalar(select(func.count()).select_from(history_runs.join(latest, history_runs.c.id == latest.c.run_id)).where(history_runs.c.status == "complete"))
    return {"completed_stock_count": count, "analysis_ready": False}


@app.get("/api/v1/history/daily/{run_id}/review", dependencies=[Depends(authenticated)])
def review_history(run_id: int) -> dict:
    """Read-only evidence for one retrieval; this is not an eligibility approval."""
    with engine.connect() as connection:
        run = connection.execute(select(history_runs).where(history_runs.c.id == run_id)).mappings().first()
        if not run:
            raise HTTPException(404, "Historical retrieval not found")
        member = connection.execute(select(universe_members).where(universe_members.c.id == run["universe_member_id"])).mappings().one()
        exchange = connection.scalar(select(instruments.c.exchange).where(instruments.c.id == member['instrument_id'])) if member['instrument_id'] else None
        candles = connection.execute(select(historical_prices.c.candle_date, historical_prices.c.open, historical_prices.c.close, historical_prices.c.volume).where(historical_prices.c.run_id == run_id).order_by(historical_prices.c.candle_date)).mappings().all()
        calendar = connection.execute(select(calendar_imports).where(calendar_imports.c.exchange == 'NSE').order_by(calendar_imports.c.id.desc()).limit(1)).mappings().first()
        session_rows = connection.execute(select(calendar_days.c.session_date, calendar_days.c.session_type).where(calendar_days.c.import_id == calendar['id'], calendar_days.c.session_date >= run['requested_from'], calendar_days.c.session_date <= run['requested_to'])).mappings().all() if calendar else []
        imports = {}
        for kind in ("securities", "symbol_changes", "corporate_actions"):
            imports[kind] = connection.execute(select(reference_imports.c.id, reference_imports.c.imported_at, reference_imports.c.sha256).where(reference_imports.c.kind == kind).order_by(reference_imports.c.id.desc()).limit(1)).mappings().first()
        securities = connection.execute(select(security_reference.c.symbol, security_reference.c.series).where(security_reference.c.import_id == imports["securities"]["id"], security_reference.c.isin == run["isin"])).mappings().all() if imports["securities"] else []
        changes = connection.execute(select(symbol_changes.c.old_symbol, symbol_changes.c.new_symbol, symbol_changes.c.effective_date).where(symbol_changes.c.import_id == imports["symbol_changes"]["id"], (symbol_changes.c.old_symbol == run["symbol"]) | (symbol_changes.c.new_symbol == run["symbol"])).order_by(symbol_changes.c.effective_date.desc())).mappings().all() if imports["symbol_changes"] else []
        history_changes = connection.execute(select(symbol_changes.c.old_symbol, symbol_changes.c.new_symbol, symbol_changes.c.effective_date).where(symbol_changes.c.import_id == imports['symbol_changes']['id'], symbol_changes.c.effective_date > run['requested_from'], symbol_changes.c.effective_date <= run['requested_to'])).mappings().all() if imports['symbol_changes'] else []
        prior = action_review.prior_symbol_windows(run['symbol'], history_changes, run['requested_from'], run['requested_to'])
        action_scope = connection.execute(select(func.count(corporate_actions.c.id), func.min(corporate_actions.c.ex_date), func.max(corporate_actions.c.ex_date))).one()
        actions = connection.execute(select(corporate_actions.c.symbol, corporate_actions.c.series, corporate_actions.c.ex_date, corporate_actions.c.record_date, corporate_actions.c.purpose, corporate_actions.c.import_id, reference_imports.c.sha256, reference_imports.c.imported_at, reference_imports.c.source_url).select_from(corporate_actions.join(reference_imports, corporate_actions.c.import_id == reference_imports.c.id)).where(corporate_actions.c.symbol == run["symbol"], corporate_actions.c.series == member["series"], corporate_actions.c.ex_date >= run["requested_from"], corporate_actions.c.ex_date <= run["requested_to"])).mappings().all() if imports["corporate_actions"] else []
        previous_actions = connection.execute(select(corporate_actions.c.symbol, corporate_actions.c.series, corporate_actions.c.ex_date, corporate_actions.c.record_date, corporate_actions.c.purpose, corporate_actions.c.import_id, reference_imports.c.sha256, reference_imports.c.imported_at, reference_imports.c.source_url).select_from(corporate_actions.join(reference_imports, corporate_actions.c.import_id == reference_imports.c.id)).where(corporate_actions.c.symbol.in_([w['symbol'] for w in prior['windows']]), corporate_actions.c.ex_date >= run['requested_from'], corporate_actions.c.ex_date <= run['requested_to'])).mappings().all() if prior['windows'] and imports['corporate_actions'] else []
    action_candidates = action_review.merge_candidates(actions, candles)
    prior_candidates = action_review.merge_candidates([row for row in previous_actions if any(row['symbol'] == w['symbol'] and w['from'] <= row['ex_date'] < w['before'] for w in prior['windows'])], candles)
    discontinuities = historical.review_price_discontinuities(candles)
    comparison = "reference_unavailable" if not imports["securities"] else "no_match" if not securities else "ambiguous" if len(securities) > 1 else "matched" if securities[0]["symbol"] == run["symbol"] and securities[0]["series"] == member["series"] else "different"
    calendar_review = None
    if calendar and run['status'] in {'complete', 'no_data'}:
        observed = {row['candle_date'] for row in candles}
        calendar_review = exchange_calendar.compare_sessions(session_rows, observed, run['requested_from'], run['requested_to'])
        listing = listing_evidence.classify_missing(exchange or '', run['isin'], calendar_review['missing_session_candidates'], observed)
        calendar_review.update(listing, import_id=calendar['id'], source_reference=calendar['source_reference'], imported_at=calendar['imported_at'])
    return {
        "run_id": run_id, "symbol": run["symbol"], "isin": run["isin"], "series": member["series"],
        "status": run["status"], "source": run["source"], "adjustment_basis": run["adjustment_basis"],
        "analysis_ready": False, "reference_imports": {kind: dict(row) if row else None for kind, row in imports.items()},
        "identity_comparison": comparison, "reference_securities": [dict(row) for row in securities],
        "symbol_change_count": len(changes), "symbol_changes": [dict(row) for row in changes[:20]],
        "corporate_action_count": len(action_candidates), "corporate_actions": action_candidates[:20],
        "prior_symbol_review": {"windows": prior['windows'], "warning": prior['warning'], "change_import": dict(imports['symbol_changes']) if imports['symbol_changes'] else None, "candidate_count": len(prior_candidates), "candidates": prior_candidates[:20], "identity_verified": False},
        "corporate_action_scope": {"rows": action_scope[0], "earliest_event": action_scope[1], "latest_event": action_scope[2], "coverage": "unknown", "adjustment_verification": "unverified", "note": "Observed event dates across imported files are not proof of complete coverage; historic symbols and series may differ."},
        "large_open_change_threshold": 0.20, "large_open_change_count": len(discontinuities["large_open_changes"]), "large_open_changes": discontinuities["large_open_changes"][:20],
        "zero_volume_count": len(discontinuities["zero_volume_dates"]), "zero_volume_dates": discontinuities["zero_volume_dates"][:20],
        "stored_candle_count": len(candles), "recorded_candle_count": run["candle_count"],
        "calendar_review": calendar_review,
    }


@app.get('/api/v1/research/data-assessment', dependencies=[Depends(authenticated)])
def research_data_assessment(index_code: str = 'nifty50') -> dict:
    """Aggregate provisional evidence; never certify any candle period as usable."""
    coverage = daily_coverage(index_code)
    previews = index_research_preview(index_code, symbol='')
    by_isin = {row['isin']: row for row in previews['items']}
    output = []
    for stock in coverage['coverage']:
        run = stock['latest_run']
        item = {'symbol':stock['symbol'], 'isin':stock['isin'], 'assessment':'REVIEW REQUIRED', 'analysis_ready':False, 'requested_from':None, 'requested_to':None, 'first_candle':None, 'last_candle':None, 'run_id':None, 'calendar_covered':None, 'calendar_total':None, 'missing_candidates':None, 'reported_actions':None, 'identity_comparison':'unavailable', 'benchmark_status':by_isin.get(stock['isin'], {}).get('benchmark_status', 'unavailable'), 'blockers':[]}
        if not run or run['status'] != 'complete':
            item.update({'assessment':'NO COMPLETE HISTORY', 'blockers':['No completed latest history retrieval is available']})
        else:
            review = review_history(run['id'])
            item.update({'requested_from':run['requested_from'], 'requested_to':run['requested_to'], 'first_candle':run['first_candle'], 'last_candle':run['last_candle'], 'run_id':run['id'], 'identity_comparison':review['identity_comparison'], 'reported_actions':review['corporate_action_count'] if review['reference_imports']['corporate_actions'] else None, 'corporate_action_scope':review['corporate_action_scope'], 'backtest_readiness':'blocked_unverified_history'})
            if run['identity_differs']:
                item['blockers'].append('Latest retrieval and current listing differ')
            if review['identity_comparison'] != 'matched':
                item['blockers'].append('Current identity comparison requires review')
            cal = review['calendar_review']
            if cal:
                item.update({'calendar_covered':cal['calendar_days_covered'], 'calendar_total':cal['calendar_days_requested'], 'missing_candidates':len(cal['missing_session_candidates']), 'pre_listing_candidates':len(cal['pre_listing_candidates']), 'listing_evidence':cal['listing_evidence']})
                if cal['listing_conflict']:
                    item['blockers'].append('Candles predate listing evidence; identity requires review')
                if cal['calendar_days_covered'] < cal['calendar_days_requested']:
                    item['blockers'].append('Calendar has uncovered or unknown dates')
                if cal['missing_session_candidates']:
                    item['blockers'].append('Expected sessions have no candle; listing and suspension dates need review')
                if cal['closed_dates_with_candles']:
                    item['blockers'].append('Candles exist on dates labelled closed')
            else:
                item['blockers'].append('No calendar available for comparison')
            item['blockers'].extend(['Calendar and imported reference sources are unverified', 'Historical identity and corporate-action adjustment coverage are unverified'])
        output.append(item)
    return {'index_code':index_code, 'assessed_at':datetime.now(timezone.utc), 'items':output, 'analysis_ready':False, 'note':'Current index members only; counts are provisional and are not proof of usable history.'}


@app.post("/api/v1/reference/{kind}/import", dependencies=[Depends(check_origin), Depends(authenticated)])
def import_reference(kind: str, payload: ReferenceImport) -> dict:
    rows, digest = reference_data.parse_csv(kind, payload.csv_text)
    table = {"securities": security_reference, "symbol_changes": symbol_changes, "corporate_actions": corporate_actions}[kind]
    source = payload.source_reference.strip() if payload.source_reference else ''
    source = source or 'User-supplied file; source not specified'
    with engine.begin() as connection:
        import_id = connection.execute(reference_imports.insert().values(kind=kind, source_url=source, sha256=digest, row_count=len(rows))).inserted_primary_key[0]
        for start in range(0, len(rows), 500):
            connection.execute(table.insert(), [{**row, "import_id": import_id} for row in rows[start:start + 500]])
    return {"import_id": import_id, "row_count": len(rows), "source_verified": False}


@app.get("/api/v1/reference/status", dependencies=[Depends(authenticated)])
def reference_status() -> dict:
    result = {}
    with engine.connect() as connection:
        for kind in reference_data.SOURCES:
            row = connection.execute(select(reference_imports).where(reference_imports.c.kind == kind).order_by(reference_imports.c.id.desc()).limit(1)).mappings().first()
            result[kind] = {"id": row["id"], "imported_at": row["imported_at"], "row_count": row["row_count"], "sha256": row["sha256"], "source_url": row["source_url"]} if row else None
    return result


@app.get("/api/v1/reference/identity", dependencies=[Depends(authenticated)])
def identity_report() -> dict:
    with engine.connect() as connection:
        current_snapshots = select(func.max(universe_snapshots.c.id)).group_by(universe_snapshots.c.index_code)
        members = connection.execute(select(universe_members.c.symbol, universe_members.c.isin, universe_members.c.name, universe_members.c.series).where(universe_members.c.snapshot_id.in_(current_snapshots))).mappings().all()
        import_id = connection.scalar(select(func.max(reference_imports.c.id)).where(reference_imports.c.kind == "securities"))
        securities = connection.execute(select(security_reference).where(security_reference.c.import_id == import_id)).mappings().all() if import_id else []
        instrument_snapshot_id = connection.scalar(select(func.max(instrument_snapshots.c.id)))
        kite_rows = connection.execute(select(instruments.c.symbol, instruments.c.instrument_token).where(instruments.c.snapshot_id == instrument_snapshot_id, instruments.c.exchange == "NSE")).all() if instrument_snapshot_id else []
    by_isin = {}
    for row in securities:
        by_isin.setdefault(row["isin"], []).append(row)
    kite_by_symbol = dict(kite_rows)
    unique = {}
    for member in members:
        entry = unique.setdefault(member["isin"], {"member": member, "symbols": set(), "series": set()})
        entry["symbols"].add(member["symbol"])
        entry["series"].add(member["series"])
    report = []
    for isin, entry in sorted(unique.items(), key=lambda pair: pair[1]["member"]["symbol"]):
        member = entry["member"]
        candidates = by_isin.get(isin, [])
        if entry["series"] == {"RR"}:
            status, current, current_series, token = "reit_out_of_scope_unverified", None, None, None
        elif not import_id:
            status, current, current_series, token = "reference_unavailable", None, None, None
        elif len(candidates) != 1:
            status, current, current_series, token = ("unmatched" if not candidates else "ambiguous"), None, None, None
        else:
            current = candidates[0]["symbol"]
            current_series = candidates[0]["series"]
            kite_symbol = kite.nse_listing_symbol(current, current_series)
            token = kite_by_symbol.get(kite_symbol) if kite_symbol else None
            if len(entry["symbols"]) > 1 or len(entry["series"]) > 1:
                status = "index_identity_conflict"
            elif current != member["symbol"]:
                status = "symbol_changed"
            elif current_series != member["series"]:
                status = "series_changed"
            else:
                status = ("trade_for_trade_review" if current_series == "BE" else "matched") if token else "kite_unmatched"
        report.append({"isin": isin, "name": member["name"], "index_symbol": ", ".join(sorted(entry["symbols"])), "index_series": ", ".join(sorted(entry["series"])), "nse_symbol": current, "nse_series": current_series, "kite_symbol": kite.nse_listing_symbol(current, current_series) if current and current_series else None, "kite_token": token, "status": status})
    return {"items": report, "reference_import_id": import_id, "instrument_snapshot_id": instrument_snapshot_id, "identity_verified": False}


@app.get("/api/v1/reference/{kind}/records", dependencies=[Depends(authenticated)])
def reference_records(kind: str, search: str = Query(default="", max_length=80), sort: str = "date", direction: str = "desc", offset: int = Query(default=0, ge=0), limit: int = Query(default=25, ge=1, le=100)) -> dict:
    if kind not in {"symbol_changes", "corporate_actions"} or sort not in {"date", "symbol", "name"} or direction not in {"asc", "desc"}:
        raise HTTPException(422, "Invalid reference query")
    table = symbol_changes if kind == "symbol_changes" else corporate_actions
    date_column = table.c.effective_date if kind == "symbol_changes" else table.c.ex_date
    symbol_column = table.c.new_symbol if kind == "symbol_changes" else table.c.symbol
    column = {"date": date_column, "symbol": symbol_column, "name": table.c.name}[sort]
    with engine.connect() as connection:
        import_id = connection.scalar(select(func.max(reference_imports.c.id)).where(reference_imports.c.kind == kind))
        if not import_id:
            return {"items": [], "total": 0}
        filters = [table.c.import_id == import_id]
        if search.strip():
            term = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            match = symbol_column.ilike(f"%{term}%", escape="\\") | table.c.name.ilike(f"%{term}%", escape="\\")
            if kind == "symbol_changes":
                match = match | table.c.old_symbol.ilike(f"%{term}%", escape="\\")
            filters.append(match)
        total = connection.scalar(select(func.count()).select_from(table).where(*filters))
        order = column.asc() if direction == "asc" else column.desc()
        rows = connection.execute(select(table).where(*filters).order_by(order, table.c.id).offset(offset).limit(limit)).mappings().all()
    items = [dict(row) for row in rows]
    if kind == "corporate_actions":
        # Source rows contain no ISIN: compare current symbol and series only and never
        # infer historical identity or apply adjustments from a text description.
        identities = identity_report()["items"]
        by_symbol = {}
        for item in identities:
            symbol = item["nse_symbol"]
            if symbol:
                by_symbol.setdefault(symbol, []).append(item)
        with engine.connect() as connection:
            for item in items:
                matches = [candidate for candidate in by_symbol.get(item["symbol"], []) if candidate["nse_series"] == item["series"]]
                item["possible_category"] = action_review.possible_category(item["purpose"])
                item["identity_match"] = "current_symbol_candidate" if len(matches) == 1 else ("ambiguous" if len(matches) > 1 else "not_matched")
                item["candidate_isin"] = matches[0]["isin"] if len(matches) == 1 else None
                item["history_overlap"] = bool(connection.scalar(select(func.count()).select_from(history_runs).where(history_runs.c.isin == item["candidate_isin"], history_runs.c.status == "complete", history_runs.c.requested_from <= item["ex_date"], history_runs.c.requested_to >= item["ex_date"]))) if item["candidate_isin"] else None
                item["review_status"] = "unverified"
    return {"items": items, "total": total}
