# Deterministic indicator foundation

Status: internal calculations only. No endpoint, signal generation or connection to stored Kite history is enabled. A later workflow must establish source rights, security identity, completed candles, calendar coverage and corporate-action treatment before using real data for analysis. Current NIFTY 50 membership must not be used as historical membership without qualification.

The input is a validated, ordered, unique, timezone-aware series indexed by **bar end time**, with OHLCV and explicit completion flags. The caller must calculate correct bar end times, including special sessions; the function rejects future timestamps and incomplete or invalid candles but cannot independently prove calendar completeness or adjustment correctness. A caller-supplied `as_of` prevents future bars from being included.

Defaults are configurable via `IndicatorConfig`: EMA 20/50, SMA 200, RSI 14, ATR 14, MACD 12/26/9, volume average 20, Bollinger 20/2 and historical volatility 20. Annualization uses 252 sessions as an explicit convention, not a verified trading calendar.

- EMA uses pandas recursive `adjust=False`, seeded at the first close; values are hidden until the period has elapsed. MACD uses the same convention and its signal requires a full signal window of valid MACD values.
- RSI uses Wilder smoothing seeded with the simple average of the first 14 gains and losses. For a completely flat window the chosen convention is 50; zero loss with positive gain is 100.
- ATR uses high-low for the first bar, then the largest of the intrabar range and prior-close gaps, followed by Wilder smoothing.
- Relative volume divides the current bar's volume by the **previous** completed rolling average. A zero denominator is unavailable.
- Bollinger bands use population standard deviation (`ddof=0`). Historical volatility uses standard deviation of log returns (`ddof=1`), annualized by the configured session convention.
- Accumulation/distribution uses the closing location within the bar; zero-range bars contribute zero.

Warm-up and undefined results are `NaN` internally, never filled with fabricated prices. Outputs are research features, not buy/sell signals, and have not been backtested or validated for profitability.

## Relative returns and confirmed structure

The internal `research_features` module compares stock and benchmark returns over a configurable number of bars. Relative return is the arithmetic difference between their decimal returns (multiply by 100 for percentage points), not a price ratio. Bars must have matching end timestamps; no benchmark price is carried forward, and a missing benchmark bar makes the entire overlapping comparison window unavailable. The caller must verify comparable intervals, both series' expected sessions, identity and adjustment treatment. A shared missing session cannot be detected from timestamps alone.

Swing highs and lows require strictly higher or lower values than configurable numbers of bars on each side. They are reported on the **confirmation** bar, alongside the earlier pivot timestamp; tied highs or lows do not qualify. The most recently confirmed high and low are carried forward as descriptive resistance and support references. They do not by themselves establish a breakout or recommendation.

These calculations use synthetic data in tests and are not connected to stored history, the UI or trading signals. Sector benchmark selection, price patterns and reliable calendar checks remain future work.
