"""Initial local-only API; market and broker integrations are not implemented."""
import hmac
import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from starlette.middleware.sessions import SessionMiddleware

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

password = os.environ.get("APP_PASSWORD", "")
secret = os.environ.get("SESSION_SECRET", "")
database_url = os.environ.get("DATABASE_URL", "")
if not password or not secret or not database_url:
    raise RuntimeError("APP_PASSWORD, SESSION_SECRET and DATABASE_URL are required")

engine = create_engine(database_url, pool_pre_ping=True)
app = FastAPI(title="Indian Stock Analysis", version="0.1.0")
app.add_middleware(SessionMiddleware, secret_key=secret, same_site="strict", https_only=False)


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Capital(BaseModel):
    trading_capital: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


def authenticated(request: Request) -> None:
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Authentication required")


def check_origin(request: Request) -> None:
    # Browser mutations are accepted only from the local UI. Non-browser clients
    # must explicitly provide the same Origin header.
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}:
        raise HTTPException(status_code=403, detail="Invalid origin")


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
