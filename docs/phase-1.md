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

Implemented so far: local API and dashboard, versioned trading capital, database migrations, encrypted Kite session persistence, manually refreshed read-only portfolio snapshots, Kite instrument snapshots, current NSE index constituent snapshots, on-demand price snapshots, and versioned daily historical retrieval for selected current index constituents with validation and provisional weekday-gap candidates. Bulk retrieval can reuse matching saved runs; coverage of a requested window is not proof of complete sessions.

Still needed for Phase 1 acceptance: independently verified security identity and corporate-action adjustments; reliable historical index membership and exchange calendar; confirmed gap reconciliation; intraday ingestion; live WebSocket ingestion and freshness monitoring; scheduled jobs and robust source-health reporting; and portfolio exposure reconciliation. Historical candles are explicitly marked not ready for analysis or backtesting.

The user has deferred the exchange calendar for now. Identity and corporate-action work begins with user-supplied source files; current-symbol comparisons, possible event categories and overlapping requested history windows support review but do not independently verify identity or adjustments. NSE's website terms restrict automated collection and simulation use, so automatic NSE index downloads are disabled pending an authorized source. Existing snapshots remain available.

Each saved daily retrieval has a read-only review, available from Historical Data. It compares the retrieval's ISIN, symbol and series with the latest security import; shows potential symbol changes and corporate actions from the latest respective imports; and flags zero-volume candles and opening moves of at least 20% from the previous observed close. The 20% threshold is a review heuristic, not an adjustment or trading rule. The review lists at most 20 items per category and reports the full counts. Source files may be incomplete, symbols can be reused, and adjacent observations need not be consecutive sessions. An absent flag or matching reference does not verify the series. Imported files retain their timestamps and hashes in the API response; review reports are computed on demand and can change when new reference files are imported. No prices are modified and analytical eligibility remains disabled.

Acceptance requires real-source integration tests, documented setup, migrations, source provenance, data-freshness safeguards, operational failure handling, and a demonstrated sync. No recommendation is allowed merely because this scaffold runs.
