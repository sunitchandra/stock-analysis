# Proposed architecture for review

The platform should begin as a **single-user, recommendation-only research system**, with NIFTY 50 as its initial research universe, Zerodha as its primary market-data source, PostgreSQL as its system of record, and manual trade execution.

The design below is a proposal, not an implemented system. It deliberately treats data availability, historical testing, and risk controls as release gates. In particular, a score or an attractive financial result cannot independently generate a buy recommendation.

## Decisions and challenges to resolve first

1. **Historical NIFTY 50 membership is a prerequisite for representative backtesting.** Testing today’s constituents over the past creates survivorship bias. If reliable dated membership is unavailable, results must be labeled as a current-constituent study and cannot validate the strategy for historical deployment.

2. **The 2–4% stock-price loss is a preference, not a dependable risk cap.** Gaps, liquidity, circuit limits, slippage, and market closures can produce larger losses. A stop should follow market structure and volatility; if it is too wide for the configured risk budget, position size falls or the system returns **NO TRADE**.

3. **Positive expectancy is a research objective, not an input the application can promise.** The proposed score and strategy rules are hypotheses until tested after costs on unseen periods.

4. **The specified score totals 100 but reserves 10 points for news, which is explicitly deferred.** Initially, report **earned points / available points** and coverage separately. Do not silently award the missing 10 points or interpret missing news as neutral. The 65/75/85 classifications remain provisional until coverage and out-of-sample calibration justify them.

5. **A NIFTY 50-only initial universe conflicts with broader market breadth and size filters.** The initial UI can display the filters, but Mid Cap and Small Cap selections should show “not yet supported,” not imply that those universes have been analysed. Broad breadth, sector coverage, FII/DII flows, and global inputs require separately verified sources.

6. **Google search is discovery, not a financial-data source.** Search results can point to an original filing; extracted figures should come from a permitted, attributable source and be checked. Google’s Custom Search JSON API is closed to new customers, so it should not be assumed available for this purpose. Screener.in access and reuse also require verification before an adapter is enabled. [Google Custom Search documentation](https://developers.google.com/custom-search/v1/overview?hl=en)

7. **Historical price adjustments need explicit reconciliation.** Kite supplies historical candles, and Zerodha staff describe adjustment for certain corporate actions, but the platform must independently verify the adjustment convention, retain source snapshots, and avoid applying the same action twice. Ordinary dividends also require explicit cash-flow handling in total-return simulations. [Kite historical API](https://kite.trade/docs/connect/v3/historical/), [Zerodha’s adjustment discussion](https://kite.trade/forum/discussion/15358/documentation-of-adjustments-in-historical-data)

8. **Portfolio exclusion needs an explicit meaning.** I propose that the toggle excludes existing holdings from research and allocation calculations, but the UI prominently shows that actual account exposure and concentration may then differ. Open positions and available cash used for sizing should not be silently assumed absent.

9. **Tax and costs are date- and account-dependent.** Use versioned, effective-dated cost schedules and clearly separate modeled transaction costs from personalized tax estimates. Do not infer an individual’s dividend tax rate. Zerodha publishes delivery charges and applicable taxes, which must be checked when configuring the model. [Zerodha charges](https://zerodha.com/charges)

10. **Distribution matters legally.** This design assumes personal use. Before offering recommendations to other users or commercially, obtain qualified advice on applicable SEBI research analyst and investment adviser requirements. [SEBI research analyst information](https://investor.sebi.gov.in/research_analyst.html), [SEBI investment adviser information](https://investor.sebi.gov.in/investment_advisor.html)

## 1. System architecture

```mermaid
flowchart LR
    UI["React dashboard"] --> API["FastAPI application"]
    API --> AUTH["Authentication and configuration"]
    API --> QUERY["Research and reporting queries"]
    API --> DOMAIN["Analysis and decision domains"]

    SCHED["APScheduler worker"] --> INGEST["Ingestion and reconciliation"]
    STREAM["Kite WebSocket worker"] --> INGEST
    INGEST --> KITE["Kite Connect"]
    INGEST --> FILINGS["Permitted NSE/BSE and issuer sources"]
    INGEST --> DB[("PostgreSQL")]
    INGEST --> CACHE[("Redis: optional cache")]

    DOMAIN --> DB
    DOMAIN --> RISK["Risk and trade validation"]
    RISK --> AUDIT["Append-only decisions and evidence"]
    AUDIT --> DB
    DOMAIN --> OUTBOX["Notification/export outbox"]
    OUTBOX --> TELEGRAM["Telegram"]
    OUTBOX --> SHEETS["Google Sheets"]

    AI["Optional LLM adapter"] --> DOMAIN
    DB --> REPLAY["Backtest and paper-trading replay"]
    REPLAY --> DB
```

**Deployment:** one repository and one application domain model, deployed initially as a small number of processes: API, scheduler/worker, and WebSocket ingestion. PostgreSQL is required; Redis is optional until caching or coordination justifies it. Docker Compose supports local deployment. Add Celery only if workload or reliability measurements justify a separate task queue.

The scheduler must have **one active owner**. Jobs use database-backed leases, idempotency keys, and run records so restarts or multiple processes do not duplicate work. No scheduler runs implicitly in every API worker.

**Data flow:**

1. Ingest source data with timestamps, source identifiers, validation results, and raw-response references.
2. Reconcile instruments and corporate actions; finalize candles only after their interval closes.
3. Calculate deterministic indicators and point-in-time features.
4. Produce scores and strategy observations with coverage and evidence.
5. Apply freshness, eligibility, portfolio, liquidity, and risk gates.
6. Append a decision or rejection and its inputs to the audit history.
7. Send deduplicated alerts through an outbox; export secondary reports to Sheets.

### Component breakdown

| Domain | Responsibilities |
|---|---|
| Identity and settings | User authentication, portfolio toggle, capital, risk limits, thresholds, versioned settings |
| Instrument and universe | Exchange listings, ISIN-based issuer/security identity, dated index membership, mapping and watchlists |
| Market data | Kite instruments, quotes, WebSocket, candles, freshness, validation, source reconciliation |
| Corporate actions | Dividends, splits, bonuses, rights and related adjustment records |
| Technical research | Indicators, benchmark and sector comparisons, price structure, feature provenance |
| Fundamentals and results | Reports, period-specific metrics, extraction review, financial-sector models, event reactions |
| Regime | Market inputs, component coverage, regime classification and exposure multiplier |
| Scoring and strategies | Versioned scoring, five independent strategy hypotheses and reasons |
| Risk and decisions | Trade validation, sizing, costs, portfolio constraints, lifecycle and rejections |
| Portfolio | Holdings and positions as separate broker concepts, snapshots and reconciliation |
| Backtest and paper trading | Point-in-time replay, execution assumptions, trade accounting, performance and experiment registry |
| Alerts and exports | Telegram, Google Sheets, deduplication, retry and delivery status |
| Operations | Source health, jobs, structured logs, monitoring, backups and audit |
| Optional AI | Schema-validated summaries and classifications with model, prompt and source references; no authority over risk |

## 2. Data model and ER diagram

All domain tables use primary keys, created timestamps, appropriate foreign keys, and source/run references where applicable. Prices, money, and quantities use appropriate `NUMERIC` types; timestamps use `timestamptz` stored in UTC and displayed in IST. Missing values are `NULL` with a reason, not zero.

```mermaid
erDiagram
    STOCKS ||--o{ INSTRUMENTS : has
    EXCHANGES ||--o{ INSTRUMENTS : lists
    STOCKS ||--o{ INDEX_MEMBERSHIPS : belongs_to
    INSTRUMENTS ||--o{ HISTORICAL_PRICES : has
    STOCKS ||--o{ CORPORATE_ACTIONS : has
    STOCKS ||--o{ FINANCIAL_REPORTS : publishes
    FINANCIAL_REPORTS ||--o{ FINANCIAL_METRICS : contains
    STOCKS ||--o{ DIVIDEND_EVENTS : declares
    STOCKS ||--o{ STOCK_SCORES : receives
    STRATEGY_VERSIONS ||--o{ STOCK_SCORES : defines
    STRATEGY_VERSIONS ||--o{ TRADE_SIGNALS : defines
    STOCKS ||--o{ TRADE_SIGNALS : receives
    TRADE_SIGNALS ||--o{ TRADE_SIGNAL_HISTORY : changes
    TRADE_SIGNALS ||--o{ ALERTS : generates
    PORTFOLIO_SNAPSHOTS ||--o{ PORTFOLIO_HOLDINGS : contains
    PORTFOLIO_SNAPSHOTS ||--o{ PORTFOLIO_POSITIONS : contains
    BACKTEST_RUNS ||--o{ SIMULATED_TRADES : contains
    AGENT_RUNS ||--o{ DATA_SOURCE_LOGS : records
    SOURCE_DOCUMENTS ||--o{ FINANCIAL_REPORTS : supports
```

### Proposed schema

| Group | Tables and important fields / constraints |
|---|---|
| Identity | `users`, `settings_versions` (effective time, immutable JSON configuration, author); secrets remain outside ordinary settings |
| Securities | `stocks` (canonical security, ISIN where reliable, sector); `exchanges`; `instruments` (stock, exchange, symbol, broker token, validity dates); `instrument_aliases` |
| Universe | `indices`, `index_memberships` (stock, index, valid-from/to, source, known-at); `watchlists`, `watchlist_items` (reason and status) |
| Market data | `historical_prices` (instrument, interval, candle start/end, OHLCV, source, adjustment basis, observed-at, revision); unique instrument/interval/time/source/revision; `quote_snapshots`; `technical_indicators` (inputs, values, version, as-of) |
| Corporate actions | `corporate_actions` (type, ex-date, terms, announced-at, source, revision); `dividend_events` (amount, type, relevant dates and status) |
| Fundamentals | `source_documents` (URL, checksum, publisher, published/received times, permitted storage location); `financial_reports` (stock, period, consolidated/standalone, filing and revision); `financial_metrics` (metric, value, unit, period, published/available times, extraction confidence and evidence); `fundamentals` for derived snapshots |
| News, future | `news_articles`, `news_sentiment` with source, deduplication, model and prompt versions; inactive until a permitted source is selected |
| Market state | `market_snapshots`, `sector_snapshots` (component values, timestamps, coverage and regime version) |
| Decisions | `strategy_config`, `strategy_versions`; `stock_scores` (component scores, available weight, coverage, inputs); `trade_signals` (immutable initial decision); `trade_signal_history` (append-only state changes and evidence); `decision_rejections` |
| Portfolio | `portfolio_snapshots`, `portfolio_holdings`, `portfolio_positions`; separate broker records and canonical security references; `executed_trades` only from supported imports/manual records, with provenance |
| Experiments | `backtest_runs` (data snapshot, date splits, assumptions, code/config versions, status); `simulated_trades`, `paper_accounts`, `paper_orders`, `paper_fills`, `performance_snapshots` |
| Operations | `agent_runs` (analysis/job runs), `data_source_logs`, `alerts`, `notification_outbox`, `audit_events`, `job_leases` |

Use indexes on instrument and candle time; stock and report period; signal creation time, strategy and state; source publication/availability time; and alert delivery status. Prevent overlapping index-membership intervals for the same stock/index when the data supports that constraint. Raw filing blobs may live in controlled object storage or a mounted local volume; PostgreSQL stores references and checksums.

**Point-in-time rule:** record both when something was valid in the market and when the platform could have known it. Corrections create revisions. Backtests query the information available at the simulated decision time, not the latest corrected database row.

## 3. API specification

All endpoints are versioned under `/api/v1`, authenticated except health checks, and return structured errors with request IDs. Collections support pagination, filters, and a whitelist of sortable fields. Timestamps are ISO 8601 with offsets; amounts use decimal strings.

| Method and route | Purpose |
|---|---|
| `GET /health/live`, `GET /health/ready` | Process liveness and dependency readiness |
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/session` | Application session |
| `GET /integrations/kite/status`, `POST /integrations/kite/connect`, `GET /integrations/kite/callback` | Broker connection through the official login flow |
| `GET /universe/stocks` | Filter and sort by symbol, exchange, sector, membership, coverage and eligibility |
| `GET /stocks/{id}` | Identity, data freshness and research overview |
| `GET /stocks/{id}/prices`, `/indicators`, `/fundamentals`, `/reports`, `/dividends`, `/signals` | Stock research, with time-range filters |
| `GET /market/overview`, `/market/regime` | Market components, coverage and explanation |
| `GET /opportunities` | Filter by date, stock, strategy, sector, recommendation and score |
| `GET /signals/{id}`, `GET /signals/{id}/history` | Decision, evidence, risks and subsequent changes |
| `GET /watchlists`, `POST /watchlists/{id}/items`, `DELETE /watchlists/{id}/items/{stock_id}` | Watchlist management |
| `GET /portfolio`, `GET /portfolio/holdings`, `GET /portfolio/positions` | Latest synchronized portfolio and freshness |
| `GET /results`, `GET /results/{id}` | Financial results and linked evidence |
| `GET /dividends`, `GET /dividends/{id}` | Dividend events and analysis |
| `GET /settings`, `PUT /settings` | Read and create a validated configuration version |
| `GET /system/sources`, `/system/jobs`, `/system/alerts` | Freshness, failures, job history and alert delivery |
| `POST /backtests`, `GET /backtests/{id}`, `GET /backtests/{id}/trades` | Create and inspect a reproducible experiment |
| `GET /paper/accounts`, `/paper/trades`, `/analytics` | Paper account and strategy-specific analytics |

Mutating operations accept idempotency keys where retries could duplicate work. A signal response includes all requested recommendation fields when meaningful, plus data freshness, score coverage, unavailable fields, source references, versions and rejection reasons. For **NO TRADE**, prices and targets may be absent instead of fabricated.

No order placement endpoint is included.

## 4. Research, scoring and strategy rules

### Scoring

| Component | Maximum | Initial evidence examples |
|---|---:|---|
| Trend and price action | 25 | Price and EMA/SMA relationships, confirmed structure, support/resistance |
| Momentum and relative strength | 20 | RSI/MACD and benchmark/sector-relative performance |
| Volume and delivery | 15 | Relative volume, breakout participation; delivery only with a reliable source |
| Fundamental quality | 15 | Sector-specific growth, cash flow, balance sheet and quality |
| Market and sector alignment | 10 | Regime and available sector data |
| News and event sentiment | 10 | Deferred news; verified financial events can be represented separately once validated |
| Liquidity and volatility | 5 | Traded value, spread where available, volatility suitability |

Each component has deterministic, configurable subrules, bounded points, evidence, and a missing-data flag. Store both the raw earned points and the denominator of available points. Initial classification thresholds are experimental; missing required strategy data blocks a recommendation even if the normalized score is high.

Indicators use completed candles, explicit warm-up periods and adjusted-data conventions. Swing highs/lows and patterns are timestamped only when confirmation becomes observable. Relative strength uses aligned market sessions and flags missing benchmark data. Sector-specific fundamentals are unavailable until reliable comparable data exists.

### Strategy specifications

| Strategy | Candidate hypothesis | Required validation / no-trade conditions |
|---|---|---|
| Swing breakout | Confirmed resistance break, volume participation, momentum, relative strength and sector alignment | Reject excessive extension, poor liquidity, stale data, insufficient net reward/risk or unsuitable regime |
| Swing pullback | Established uptrend, pullback near support or moving average, easing selling volume and a completed reversal confirmation | Reject broken structure, unconfirmed reversal or inadequate room to target |
| Positional | Financial quality and growth, valuation context and positive long-term trend | Require available sector-specific financial data and point-in-time filings; no invented competitive-moat score |
| Dividend income | Multi-year dividend consistency, cash-flow and payout sustainability, debt and earnings quality | Require coverage and flag unusually high yield; do not promise future payouts |
| Dividend event | Event-specific total-return hypothesis using ex-date price behaviour, costs and risk | Do not assume dividend capture creates free profit; require dated events and sufficient historical samples |

For all strategies, entry, stop and targets derive from observable structure and volatility. Targets are feasible levels, not a forced percentage. A separate risk gate decides whether a candidate can become a recommendation. Portfolio reviews may produce HOLD, additional-buy review, REDUCE or EXIT review, with an explicit explanation.

### Market regime

Start with a transparent, versioned rule model using available NIFTY trend, volatility and other verified inputs. Map the score to the four requested regimes; store each input and its age. Missing critical inputs yield **regime unavailable**, and missing optional inputs reduce coverage. Exposure multipliers and stricter candidate thresholds are configurable and cannot override hard risk limits. Broader breadth, flows and global inputs are added only after source validation.

### Financial results

For NIFTY 50 companies:

- Poll permitted exchange or issuer announcement sources at a configurable 5–10 minute cadence, subject to their terms and operational limits.
- Store the original reference, publication time, discovery time, document checksum, reporting basis and revisions.
- Extract metrics with units and page/section evidence. Uncertain or missing metrics remain unverified or absent; material extraction discrepancies require review.
- Compare like-for-like periods and reporting bases. Handle negative or zero prior values without misleading growth percentages.
- Use separate financial-sector metrics where applicable. Consensus surprise is unavailable unless a reliable, licensed point-in-time consensus feed exists.
- Measure price and volume reaction only after publication and after the relevant candle closes.
- Results classification and alerts do not independently create a BUY.

Optional LLM summaries operate on untrusted document content, use schema validation, and record model, prompt version, source and output. Deterministic calculations and risk rules remain authoritative.

## 5. Risk and decision rules

Initial settings are configurable: **0.75%** risk per trade, **1%** maximum, four concurrent positions, **80%** maximum exposure, **20%** minimum reserve, **2:1** minimum reward/risk, **5%** drawdown warning and **8%** suspension threshold. These are starting assumptions, not validated optimal settings.

For a long cash-equity candidate:

```text
risk budget = configured trading capital × applicable risk percentage
risk per share = entry − stop + estimated adverse execution and relevant costs
quantity = floor(min(
    risk budget / risk per share,
    available allocation / entry,
    remaining exposure allowance / entry,
    liquidity-based quantity limit
))
```

Then apply sector/correlation limits, existing positions, regime restrictions, lot and price validity, cost-adjusted reward/risk, and cash reserve. If any critical input is unknown, stale, or invalid, or quantity is zero, return **NO TRADE** with reasons.

Define drawdown against a documented portfolio-equity high-water mark and cash-flow treatment. The 8% threshold suspends **new** candidates until the user reviews and explicitly resets the suspension; monitoring and exit reviews continue. Portfolio holdings and positions must be reconciled without counting the same economic exposure twice, while retaining the broker’s original records.

Stops are planned exit levels, not guaranteed fills. Trailing-stop changes and partial-profit decisions are appended to signal history with timestamps and evidence. No averaging down or automatic orders are permitted.

## 6. Dashboard wireframes

All data tables support accessible column sorting, pagination and relevant filters. Empty, stale, unavailable and partially covered states are visible.

```text
MARKET OVERVIEW
[Market status + IST] [Data freshness] [Broker status] [Risk suspension]
[Regime + component coverage] [NIFTY / sector charts] [Risk summary]
[Recent results] [Opportunities] [Alerts and source failures]
```

```text
STOCK SCREENER / OPPORTUNITIES
[Search] [Exchange] [Size] [Sector] [Strategy] [Recommendation]
[Score / coverage] [Date] [Freshness]                       [Reset]
| Stock ↕ | Exchange ↕ | Strategy ↕ | Suggestion ↕ | Score ↕ | Coverage ↕ |
| Price ↕ | Risk/reward ↕ | Data time ↕ | Status ↕ | Research →           |
```

```text
STOCK RESEARCH
[Company, exchange, symbol] [Data timestamps] [Watchlist]
[Interactive chart: interval, price, volume, indicators]
[Technical] [Fundamentals] [Results] [Dividends] [Announcements]
[Recommendation history] [Evidence and source links]
[News: future / unavailable]
```

```text
PORTFOLIO AND CONFIGURATION
[Include existing holdings: ON/OFF] [Last sync] [Account exposure]
[Holdings table] [Positions table] [Sector concentration] [Risk alerts]
[Capital] [Risk limits] [Strategy settings] [Source health] [Save version]
```

Trade-history detail shows the original decision, every subsequent state change, source timestamps, risk inputs, version, and any simulated or manually recorded outcome.

## 7. External integrations and operations

| Integration | Proposed use and constraint |
|---|---|
| Kite Connect | Official server-side login, instrument master, historical candles, holdings, positions and WebSocket quotes. Verify subscription, endpoint limits and session renewal for the actual account. The documented WebSocket supports up to 3,000 instruments per connection and up to three connections per API key. [Kite WebSocket docs](https://kite.trade/docs/connect/v3/websocket/) |
| NSE/BSE filings | Prefer official, permitted announcement and filing access. Establish access terms, rate limits, reliability and historical coverage before automation. NSE’s data policy may restrict usage and redistribution. [NSE data policy](https://betanseapi.nseindia.com/static/market-data/nse-data-policy) |
| Issuer investor relations | Optional corroborating primary source; per-site access and document availability vary |
| Screener.in | Optional only after confirming permitted automated access, licensing, historical coverage and provenance |
| Search | Optional discovery adapter only; never treat snippets as authoritative financial metrics |
| Telegram | Server-side bot; outbox, retry and deduplication; deep links to dashboard |
| Google Sheets | Secondary export; retryable and replaceable, never the source of truth |
| Azure OpenAI / provider | Optional, schema-validated extraction and explanations; credentials and model configuration server-side |
| Zerodha MCP | Optional future AI interface, independently assessed; not a substitute for the direct Kite integration |

Use IST-aware exchange calendars with holiday and special-session overrides. WebSocket reconnects trigger gap detection and reconciliation. Job schedules are configurable; freshness thresholds depend on source and market state. A stale required input blocks new signals and creates an operational alert.

## 8. Security and audit design

- Single-user authentication initially, secure session cookies, CSRF protection where applicable, and TLS for any non-local deployment.
- Broker secrets and access tokens remain server-side, encrypted where persisted, excluded from logs and source control; use environment or an appropriate secrets manager.
- Least-privilege database and integration accounts; restrict network exposure and apply rate limits.
- Treat filings and LLM outputs as untrusted. Extraction cannot change configuration, invoke tools, or bypass risk gates.
- Append decisions, configuration versions, source references and signal transitions. Restrict changes to audit records and retain backups with tested restoration.
- Redact credentials and sensitive portfolio details in logs and alerts. Define retention and deletion policies before deployment.

## 9. Testing and release gates

- **Unit:** indicator reference cases, warm-up and missing data; sector-specific ratios; cost and position-sizing boundaries; eligibility, risk and signal state transitions.
- **Integration:** broker and source adapters against recorded permitted fixtures, database migrations, token expiry, retries, scheduler leases, notification deduplication and portfolio reconciliation.
- **Data quality:** OHLC validity, duplicate and missing candles, timezone/calendar boundaries, corporate-action revisions, stale feeds and source disagreement.
- **Backtesting:** point-in-time membership and filings, no incomplete candles or future-confirmed pivots, next-eligible execution, realistic slippage, charges, gaps and corporate actions. If stop and target both fall inside the same candle, use a documented conservative rule or higher-resolution data.
- **Validation:** chronological train/validation/test periods, documented experiment registry and held-out test discipline. Report sample sizes, benchmark comparisons, drawdown, expectancy and uncertainty; do not select a strategy solely by win rate or repeatedly tune on the test set.
- **Paper trading:** run the same decision and risk code against live data, record simulated fills and deviations, and compare results with backtest assumptions before using signals to inform manual trades.
- **Security and operations:** authentication, secret leakage, untrusted documents, backup restore, alerts, idempotency and failure recovery.
- Each phase requires working code, migrations where needed, tests, documentation and demonstrable acceptance criteria. No profitability claim follows merely from passing tests.

## 10. Phased development plan

| Phase | Deliverable | Acceptance gate |
|---|---|---|
| **1. Data infrastructure and universe** | Compose environment, authenticated API foundation, PostgreSQL migrations, Kite connection, NIFTY 50 membership, instrument mapping, candles, source health and calendar | Reproducible setup; real-source sync and failure handling; no fabricated data; mapping and freshness tests pass |
| **2. Quantitative research and scoring** | Deterministic indicators, eligibility, scoring coverage, strategy observations and audit trail | Reference calculations and no-look-ahead tests pass; missing data and NO TRADE are explicit |
| **3. Regime and financial results** | Regime model and NIFTY 50 results ingestion/extraction; news remains future | Verified filing provenance, point-in-time comparisons and operational alerts; unavailable inputs visible |
| **4. Dividend and portfolio** | Corporate-action/dividend data, holdings and positions, portfolio toggle and risk calculations | Reconciliation, cash/exposure and dividend accounting tests pass; portfolio exclusion is visible |
| **5. Dashboard and alerts** | Responsive sortable dashboard, Telegram and Sheets exports | All required active sections work with live or explicitly unavailable data; alert deduplication and audit links pass |
| **6. Backtesting and paper trading** | Reproducible strategy replay, versioned costs, metrics and paper account | Bias checks, corporate-action accounting and execution assumptions documented; paper fills auditable |
| **7. Performance validation** | Out-of-sample evaluation and operational readiness review | Results and limitations reviewed against agreed criteria; recommendation-only deployment remains manual |

The original phase list mentions news in Phase 3; I have deferred it consistently with your instruction that news comes after the analysis platform. The dashboard can reserve a clearly labeled future section.

## Decisions needed for architecture approval

Please review the design and confirm or amend these points before implementation:

1. Is the initial deployment **personal, single-user, and local/private**, or should multi-user hosting be designed now?
2. When existing holdings are excluded, should their market value also be excluded from the capital and exposure limits, as proposed, even though that makes the displayed risk view partial?
3. What starting trading capital should be configured, and is it separate from the value of existing holdings? The system will require an entered value rather than assume one.
4. Are you willing to obtain a licensed historical membership/fundamentals source if free, permitted sources do not provide sufficient point-in-time coverage? Without it, affected backtests and strategies must remain limited.
5. Should financial-result extraction require manual verification before an alert is sent, or should alerts distinguish **unverified extraction** from verified results?
6. What minimum paper-trading period and validation criteria should gate the use of recommendations for manual trades? I recommend agreeing these before examining backtest results.

Once you approve the architecture and resolve these decisions, development can start with Phase 1.