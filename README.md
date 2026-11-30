# Indian Stock Analysis

Personal, local, recommendation-only Indian equity research platform. This repository currently contains the initial Phase 1 foundation, not a completed trading or research system. It does not place orders or generate investment recommendations.

## Requirements

- Docker Desktop with the Linux engine running and Docker Compose
- Kite Connect credentials when the broker integration is implemented

Copy `.env.example` to `.env`, replace the application password and session secret with unique values, and run `docker compose up --build`. Open http://localhost:5173. The API is accessible only from the local machine at http://localhost:8000; documentation is at /docs. Stop with `docker compose down`. PostgreSQL data persists in the Compose volume.

Sign-in and API authentication are temporarily disabled for local development. Run the application only on your own machine; anyone with access to the local endpoints can access its data. Keep `.env` private. Trading capital is stored as a versioned setting. Read-only portfolio snapshots, price snapshots and historical data retrieval are available; calendar reconciliation, decision audit history, backtesting and paper trading are not yet implemented. Do not use this foundation for trading decisions.

## Development and validation

### Run without Docker on Windows

Install Python 3.12 or newer, Node.js, and PostgreSQL. Start PostgreSQL and create a database and user for this application. Copy `.env.example` to `.env` in the repository root and set `APP_PASSWORD`, `SESSION_SECRET` and `DATABASE_URL` there. Replace the example credentials with your own, URL-encoding special characters in the database URL. The backend loads this file regardless of the current working directory. Existing process environment variables take precedence over `.env` values; Docker Compose sets its own database URL for the container.

Then, in PowerShell from the repository root, start the backend:

```powershell
py -3.12 -m venv .stock-analysis
.\.stock-analysis\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m alembic -c backend/alembic.ini upgrade head
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Sign-in is temporarily bypassed. The Vite development server proxies API requests to `127.0.0.1:8000`. The database connection can be checked at http://127.0.0.1:8000/health/ready. If you have a different supported Python version, substitute it for `-3.12` in the virtual environment command. Do not commit `.env` or share its contents.

From the `backend` directory instead, run `python -m alembic -c alembic.ini upgrade head` and `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Run the migration after updating dependencies and before starting the API. Compose runs migrations on API startup.

Run `python -m pytest backend/tests` from the repository root after installing backend dependencies. Run `docker compose config` to validate the Compose configuration.

## Roadmap and acceptance

See [Phase 1 plan](docs/phase-1.md). Five to ten years is the desired historical research and backtest window, subject to reliable point-in-time data. Two years of paper trading is the agreed validation period. No profitability is assumed.

## Connect Kite

1. In your Kite Connect developer account, configure the app's redirect URL as `http://localhost:5173/kite/callback` (if your Kite app permits this local redirect).
2. Add `KITE_API_KEY` and `KITE_API_SECRET` to the project-root `.env` file. Generate a key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and put it in `.env` as `KITE_TOKEN_ENCRYPTION_KEY`. Never share these values or commit `.env`.
3. Restart the backend and frontend, open `http://localhost:5173`, and select **Connect Kite**. Complete the Zerodha login in the browser.
4. After redirection, the card should report that a session was established. The token is encrypted and saved locally under `backend/data`, or in the Compose session volume, and restored across backend restarts. Keep the encryption key private and stable; changing it prevents the saved session from being read. The local clear button removes this application's copy but does not revoke the broker session.

The Portfolio page loads the latest saved snapshot from PostgreSQL. Select **Refresh portfolio** to request and store a new read-only snapshot of holdings and net cash-equity positions from Kite. Failed refreshes retain the previous snapshot. The overview calculates a holdings-only summary from quantity plus T1 quantity, average price, last price and previous close. Positions are excluded because they may overlap. Missing or discrepant costs, missing prices, duplicate ISINs or margin-funded holdings can make totals unavailable. Day change uses the current snapshot quantity and the change from previous close; it is an estimate and does not account for intraday transactions. Older snapshots lack previous close and need a refresh. Snapshot prices may be stale. A successful request verifies the session for that request. Kite states that standard access tokens expire at 6 a.m. the following day or may be invalidated earlier, so a fresh login is still required after expiry. The one-time request token passes through the local browser redirect and is removed from the address bar immediately. Use only on a trusted local machine while application sign-in is disabled. The login flow follows [Kite Connect's documentation](https://kite.trade/docs/connect/v3/user/).

Select **Sync instruments** to save a timestamped snapshot of NSE/BSE listings classified as `EQ` in Kite's instrument master. These listings have not yet been verified as eligible cash equities or matched to NIFTY 50 membership. The instrument dump is not a live quote feed. Apply database migrations before using this feature.

The Market indices page accepts a user-supplied constituent CSV for NIFTY 50, NIFTY Next 50, NIFTY 100, NIFTY Midcap 150 or NIFTY Smallcap 250. Automated NSE website downloads are disabled. Existing snapshots are retained. NSE symbols are provisionally matched to the latest Kite instrument snapshot; unmatched entries remain visible. Imported content is not independently authenticated, and users must verify applicable data-use rights. A current list is not a historical membership dataset.

The index and instrument tables request Kite last-traded-price snapshots for displayed entries. The displayed timestamp is when the app completed retrieval, not the last trade time; larger indices require multiple batches, and values can be stale, especially outside market hours. Missing quotes are shown as unavailable. On the instrument page, price sorting applies only to the currently displayed page.

## Historical daily data

The **Historical data** page retrieves completed daily OHLCV candles for the selected current index using Kite. Import its constituent snapshot on the Market indices page first. Choose a period ending before the current IST date; the maximum request span is ten years. Bulk retrieval reuses a completed Kite run only when ISIN, symbol, series and token match and its requested period covers the chosen period. Reuse does not verify that every exchange session is present. Use a stock's **Retrieve** button to request fresh data. Each new retrieval has its own run, source, requested dates, instrument mapping and immutable candle records. Invalid responses fail the run rather than saving a partial series. Individual failures and unavailable data are visible in coverage. EQ listings are supported; BE and other series remain excluded pending review.

The adjustment basis is recorded as `provider_adjusted_unverified`: the platform has not independently reconciled corporate actions or established the point-in-time series needed for backtesting. Missing weekdays are **candidates**, not confirmed gaps: exchange holidays, listings, suspensions and special weekend sessions require a reliable historical calendar. Current index constituents are not historical membership. All retrieved data remains marked not ready for analysis or backtesting. Intraday ingestion and historical calendar reconciliation are not yet implemented.

The internal [indicator foundation](docs/indicators.md) includes deterministic calculations and tests, but is not connected to this historical data or to recommendations.

## Security and corporate-action reference files

The **Security & actions** page accepts user-supplied NSE-format CSV files for the equity security list, symbol changes and corporate actions. Imports are validated and stored as separate snapshots with a content hash and import time. The app compares ISIN and current NSE symbol records with index snapshots and the latest Kite symbol mapping, flagging differences and ambiguity. Symbol-change CSV rows do not contain ISIN and are not automatically attached to an identity. Corporate-action descriptions are kept as reported, with tentative keyword labels and provisional current-symbol matches for review. A history-window overlap means only that the event date falls inside a requested period; it does not confirm the event, identity or adjustment. Ratios are not inferred and prices are not adjusted. The latest imported file is not proof of complete coverage. A source URL is a reference to the expected source, not proof of a file's origin, completeness or permission to use it. NSE website terms restrict automated collection and simulation use; confirm the applicable licence before use. Historical analysis remains gated.

NSE `BE` series is trade-for-trade: when the imported index and equity reference agree on the ISIN, symbol and BE series, the app can provisionally look up Kite's `-BE` symbol and flags it for review. This is not trade eligibility approval or independent ISIN verification. Index entries marked `RR` are provisionally marked as REITs outside the cash-equity strategy scope; the source records still require verification. Historical retrieval remains blocked where the mapping is unresolved.
