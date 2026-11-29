1. Complete the local foundation
- Verify startup and sign-in with Python 3.12+, PostgreSQL and the .env configuration.
- Add database migrations, structured logging, health checks and backup instructions.
- Add a configuration page for trading capital, risk limits and strategy settings.
- Store configuration changes with timestamps and versions.
2. Connect Zerodha and build the stock universe
- Implement the official Kite Connect login and secure server-side token handling.
- Synchronize the instrument master and map NSE/BSE listings to the correct securities.
- Import NIFTY 50 membership, preserving dated membership where reliable data is available.
- Synchronize holdings and positions separately and reconcile overlapping exposure.
- Add source-health reporting, retries, rate limits and data-freshness checks.
3. Build historical and live market data
- Retrieve and validate available OHLCV history, targeting five to ten years where supported.
- Add WebSocket quote ingestion and completed-candle handling.
- Implement the Indian exchange calendar, gap detection and data reconciliation.
- Record corporate actions and adjustment conventions; prevent signals from using stale or incomplete data.
4. Implement quantitative research
- Calculate the requested trend, momentum, volume, volatility and price-action indicators.
- Add liquidity and eligibility filters, including a watchlist for stocks that do not qualify.
- Build the configurable scoring model, showing missing-data coverage alongside every score.
- Implement swing breakout, swing pullback and positional strategy observations.
- Record candidates, rejected opportunities, evidence and strategy versions.
5. Add market regime and financial results
- Build a transparent market-regime model from verified, available inputs.
- Monitor permitted NSE/BSE and issuer sources for NIFTY 50 financial results.
- Extract and compare financial metrics with source references and publication times.
- Alert you when extraction is uncertain and offer PDF upload; leave uncertain figures unverified.
- Add optional AI summaries without allowing AI output to override calculations or risk rules.
6. Add dividend and portfolio intelligence
- Track dividend announcements, dates, history, sustainability and event-related risks.
- Build separate dividend-income and dividend-event analyses.
- Analyse existing holdings and positions, including concentration, P&L and risk.
- Add hold, additional-buy review, reduce and exit reviews with supporting evidence.
7. Implement trade validation and risk management
- Calculate entry zones, structural stops, targets, cost-adjusted reward/risk and suggested quantities.
- Apply capital, cash-reserve, exposure, concentration and drawdown limits.
- Add trailing-stop and partial-profit review logic.
- Return NO TRADE when required data or risk conditions are unsuitable.
- Keep all execution manual; the application will not place orders.
8. Complete the dashboard and notifications
- Build the market overview, sortable screener, stock research, opportunities and watchlist pages.
- Add interactive charts, results, dividends, portfolio, signal history and configuration pages.
- Add Telegram alerts with deduplication and links to the relevant analysis.
- Add Google Sheets exports as secondary reporting.
- Reserve the news section for the future news phase.
9. Build backtesting and paper trading
- Implement point-in-time historical replay for each strategy using available five-to-ten-year data.
- Model charges, slippage, corporate actions, gaps and realistic execution assumptions.
- Report expectancy, drawdown and the other requested performance measures separately by strategy.
- Use chronological development and held-out test periods; disclose missing historical coverage.
- Run paper trading for the agreed two-year period and compare simulated behaviour with backtest assumptions.
10. Validate and operate
- Complete unit, integration, data-quality, security and recovery tests for each phase.
- Review out-of-sample and paper-trading results without assuming profitability.
- Document operational procedures, limitations and source dependencies.
- Add news intelligence and broader stock universes later, once the core platform is complete.