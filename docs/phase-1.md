# Phase 1: data infrastructure and universe

Status: in progress; acceptance criteria are not yet met. Application sign-in is temporarily bypassed at the user's request and must be restored before non-local use.

1. Establish local authenticated API, database, UI shell and configuration.
2. Add Alembic migrations, immutable settings versions and entered trading capital.
3. Implement official Kite login, secure server-side token lifecycle and source health.
4. Synchronize and version the instrument master; reconcile exchange listings and security identifiers.
5. Acquire a permitted NIFTY 50 membership source with effective dates and source provenance. Mark historical coverage explicitly.
6. Ingest and validate historical candles, record adjustment basis and timestamps, and detect gaps. Implement bounded retries and rate limits.
7. Add exchange calendar, scheduling, WebSocket reconnect and freshness monitoring.
8. Synchronize holdings and positions separately; reconcile portfolio exposure without duplicate counting.

Implemented so far: local API and dashboard, versioned trading capital, database migrations, encrypted Kite session persistence, manually refreshed read-only portfolio snapshots, Kite instrument snapshots, current NSE index constituent snapshots, on-demand price snapshots, and versioned daily NIFTY 50 historical retrieval with validation and provisional weekday-gap candidates.

Still needed for Phase 1 acceptance: independently verified security identity and corporate-action adjustments; reliable historical index membership and exchange calendar; confirmed gap reconciliation; intraday ingestion; live WebSocket ingestion and freshness monitoring; scheduled jobs and robust source-health reporting; and portfolio exposure reconciliation. Historical candles are explicitly marked not ready for analysis or backtesting.

The user has deferred the exchange calendar for now. Identity and corporate-action work begins with user-supplied source files; current-symbol comparisons, possible event categories and overlapping requested history windows support review but do not independently verify identity or adjustments. NSE's website terms restrict automated collection and simulation use, so automatic NSE index downloads are disabled pending an authorized source. Existing snapshots remain available.

Acceptance requires real-source integration tests, documented setup, migrations, source provenance, data-freshness safeguards, operational failure handling, and a demonstrated sync. No recommendation is allowed merely because this scaffold runs.
