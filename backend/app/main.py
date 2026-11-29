"""Initial local-only API; market and broker integrations are not implemented."""
import hmac
import os
from decimal import Decimal
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import JSON, BigInteger, Column, Date, DateTime, ForeignKey, Integer, MetaData, Numeric, String, Table, UniqueConstraint, create_engine, func, select, text
from starlette.middleware.sessions import SessionMiddleware
from app import kite, nifty, historical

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
history_runs = Table("history_runs", metadata, Column("id", Integer, primary_key=True), Column("universe_member_id", Integer, ForeignKey("universe_members.id"), nullable=False), Column("symbol", String(80), nullable=False), Column("isin", String(12), nullable=False), Column("instrument_token", BigInteger, nullable=False), Column("interval", String(16), nullable=False), Column("requested_from", Date, nullable=False), Column("requested_to", Date, nullable=False), Column("source", String(32), nullable=False), Column("adjustment_basis", String(80), nullable=False), Column("status", String(24), nullable=False), Column("error", String(500), nullable=True), Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()), Column("completed_at", DateTime(timezone=True), nullable=True), Column("candle_count", Integer, nullable=False, server_default="0"))
historical_prices = Table("historical_prices", metadata, Column("id", Integer, primary_key=True), Column("run_id", Integer, ForeignKey("history_runs.id"), nullable=False, index=True), Column("candle_date", Date, nullable=False), Column("source_timestamp", DateTime(timezone=True), nullable=False), Column("open", Numeric(24, 8), nullable=False), Column("high", Numeric(24, 8), nullable=False), Column("low", Numeric(24, 8), nullable=False), Column("close", Numeric(24, 8), nullable=False), Column("volume", BigInteger, nullable=False), UniqueConstraint("run_id", "candle_date"))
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
    return {"snapshot": {"id": row["id"], "retrieved_at": row["retrieved_at"], "holdings": row["holdings"], "positions": row["positions"]} if row else None}


@app.post("/api/v1/portfolio/refresh", dependencies=[Depends(check_origin), Depends(authenticated)])
def refresh_portfolio() -> dict:
    snapshot = kite.fetch_portfolio()
    with engine.begin() as connection:
        result = connection.execute(portfolio_snapshots.insert().values(retrieved_at=datetime.fromisoformat(snapshot["retrieved_at"]), source="kite", holdings=snapshot["holdings"], positions=snapshot["positions"]))
        snapshot_id = result.inserted_primary_key[0]
    return {"snapshot": {"id": snapshot_id, **snapshot}}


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
    return {"snapshot": {"retrieved_at": snapshot["retrieved_at"], "source_url": snapshot["source_url"], "instrument_snapshot_id": snapshot["instrument_snapshot_id"]}, "members": [dict(row) for row in rows]}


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


@app.post("/api/v1/history/daily/ingest", dependencies=[Depends(check_origin), Depends(authenticated)])
def ingest_daily(payload: HistoryRequest) -> dict:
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
        snapshot_id = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == "nifty50"))
        row = connection.execute(select(universe_members.c.id, universe_members.c.symbol, universe_members.c.isin, instruments.c.instrument_token).select_from(universe_members.join(instruments, universe_members.c.instrument_id == instruments.c.id)).where(universe_members.c.snapshot_id == snapshot_id, universe_members.c.symbol == payload.symbol)).mappings().first()
        if not row:
            raise HTTPException(404, "Current NIFTY 50 symbol is unavailable or unmatched")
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
    return {"run_id": run_id, "candle_count": len(candles), "status": "complete" if candles else "no_data", "analysis_ready": False}


@app.get("/api/v1/history/daily/coverage", dependencies=[Depends(authenticated)])
def daily_coverage() -> dict:
    with engine.connect() as connection:
        snapshot_id = connection.scalar(select(func.max(universe_snapshots.c.id)).where(universe_snapshots.c.index_code == "nifty50"))
        members = connection.execute(select(universe_members.c.symbol, universe_members.c.isin, universe_members.c.instrument_id).where(universe_members.c.snapshot_id == snapshot_id).order_by(universe_members.c.symbol)).mappings().all()
        output = []
        for member in members:
            run = connection.execute(select(history_runs).where(history_runs.c.isin == member["isin"], history_runs.c.interval == "day").order_by(history_runs.c.id.desc()).limit(1)).mappings().first()
            entry = {"symbol": member["symbol"], "isin": member["isin"], "mapped": member["instrument_id"] is not None, "latest_run": None}
            if run:
                dates = list(connection.scalars(select(historical_prices.c.candle_date).where(historical_prices.c.run_id == run["id"]).order_by(historical_prices.c.candle_date)).all())
                candidates = historical.candidate_weekday_gaps(run["requested_from"], run["requested_to"], set(dates)) if run["status"] in {"complete", "no_data"} else []
                entry["latest_run"] = {"id": run["id"], "status": run["status"], "requested_from": run["requested_from"], "requested_to": run["requested_to"], "first_candle": dates[0] if dates else None, "last_candle": dates[-1] if dates else None, "candle_count": run["candle_count"], "retrieved_at": run["completed_at"], "source": run["source"], "adjustment_basis": run["adjustment_basis"], "candidate_weekday_count": len(candidates), "candidate_weekdays": candidates[:30], "error": run["error"], "analysis_ready": False}
            output.append(entry)
    return {"universe": "current_nifty50", "calendar_status": "unverified", "coverage": output}
