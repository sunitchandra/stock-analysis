# Phase 1: data infrastructure and universe

Status: initial foundation only; acceptance criteria are not yet met.

1. Establish local authenticated API, database, UI shell and configuration.
2. Add Alembic migrations, immutable settings versions and entered trading capital.
3. Implement official Kite login, secure server-side token lifecycle and source health.
4. Synchronize and version the instrument master; reconcile exchange listings and security identifiers.
5. Acquire a permitted NIFTY 50 membership source with effective dates and source provenance. Mark historical coverage explicitly.
6. Ingest and validate historical candles, record adjustment basis and timestamps, and detect gaps. Implement bounded retries and rate limits.
7. Add exchange calendar, scheduling, WebSocket reconnect and freshness monitoring.
8. Synchronize holdings and positions separately; reconcile portfolio exposure without duplicate counting.

Acceptance requires real-source integration tests, documented setup, migrations, source provenance, data-freshness safeguards, operational failure handling, and a demonstrated sync. No recommendation is allowed merely because this scaffold runs.
