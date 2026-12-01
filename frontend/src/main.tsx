import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import StockResearch from './StockResearch';
import './style.css';

function formatRupees(value: number | string | null, maximumFractionDigits = 2): string {
  if (value == null || value === '') return '—';
  const amount = Number(value);
  return Number.isFinite(amount) ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits }).format(amount) : '—';
}

type PortfolioSummary = { invested: string | null; current_value: string | null; profit_loss: string | null; profit_loss_percent: string | null; day_change: string | null; warnings: string[]; scope: string };
type PortfolioRow = { tradingsymbol: string; exchange: string; quantity: number | null; average_price: number | null; last_price: number | null; pnl: number | null; t1_quantity: number | null };
type FundsSnapshot = {enabled: boolean; net: string; cash: string; live_balance: string; collateral: string; retrieved_at: string};
type DetailedQuote = {last_price: number | null; last_trade_time: string | null; exchange_timestamp: string | null; freshness: string};
type OrderReview = {exchange: string | null; tradingsymbol: string | null; transaction_type: string | null; status: string | null; pending_quantity: number | null};
type GttReview = {exchange: string | null; tradingsymbol: string | null; status: string | null; type: string | null; details_complete: boolean; legs: {transaction_type: string | null; product: string | null; quantity: number | null}[]};
type InstrumentRow = { symbol: string; name: string; exchange: string; instrument_token: number; tick_size: string; lot_size: number };
type NiftyMember = { symbol: string; name: string; industry: string; isin: string; series: string; instrument_token: number | null; kite_symbol: string | null; identity_status: string };
function useQuotes(keys: string[]) {
  const signature = JSON.stringify(keys);
  const [result, setResult] = useState<{ prices: Record<string, number | null>; retrieved_at: string } | null>(null);
  const [message, setMessage] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setResult(null);
    const instruments = JSON.parse(signature) as string[];
    if (!instruments.length) { setMessage(''); return () => controller.abort(); }
    setMessage('Loading price snapshot…');
    async function loadBatches() {
      const prices: Record<string, number | null> = {}; let retrieved_at = '';
      for (let i = 0; i < instruments.length; i += 100) {
        const response = await fetch('/api/v1/integrations/kite/quotes', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ instruments: instruments.slice(i, i + 100) }), signal: controller.signal });
        if (!response.ok) throw new Error(response.status === 401 ? 'Connect Kite to see prices.' : 'Prices are unavailable. Try again later.');
        const data = await response.json(); Object.assign(prices, data.prices); retrieved_at = data.retrieved_at;
      }
      return { prices, retrieved_at };
    }
    loadBatches().then(data => { setResult(data); setMessage(''); }).catch(error => { if (error.name !== 'AbortError') setMessage(error.message); });
    return () => controller.abort();
  }, [signature]);
  return { result, message };
}
function NiftyUniverse({ indexCode, indexName, sourceUrl }: { indexCode: string; indexName: string; sourceUrl: string }) {
  const [data, setData] = useState<{ snapshot: { retrieved_at: string; source_url: string } | null; members: NiftyMember[] } | null>(null);
  const [message, setMessage] = useState('Loading…');
  const [sort, setSort] = useState<keyof NiftyMember | 'price'>('symbol');
  const [asc, setAsc] = useState(true);
  const [busy, setBusy] = useState(false);
  async function load() {
    try { const response = await fetch(`/api/v1/universe/indices/${indexCode}`); if (!response.ok) throw new Error(); setData(await response.json()); setMessage(''); }
    catch { setMessage('Could not load the universe. Check the database and migrations.'); }
  }
  useEffect(() => { void load(); }, []);
  async function importIndex(file: File | undefined) {
    if (!file) return;
    if (file.size > 100_000) { setMessage('File exceeds the allowed size.'); return; }
    setBusy(true); setMessage('Importing constituent CSV…');
    try {
      const response = await fetch(`/api/v1/universe/indices/${indexCode}/import`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ csv_text: await file.text() }) });
      if (!response.ok) throw new Error('CSV import failed; check the file and try again.');
      await load(); setMessage('Constituent snapshot imported.');
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Import failed.'); }
    finally { setBusy(false); }
  }
  const quotes = useQuotes((data?.members ?? []).filter(row => row.instrument_token != null && row.kite_symbol).map(row => `NSE:${row.kite_symbol}`));
  const columns: [keyof NiftyMember | 'price', string][] = [['symbol', 'Symbol'], ['name', 'Company'], ['price', 'Last price'], ['industry', 'Industry'], ['isin', 'ISIN'], ['series', 'Series'], ['identity_status', 'Identity status'], ['kite_symbol', 'Kite symbol'], ['instrument_token', 'Kite token (symbol match)']];
  const rows = (data?.members ?? []).map(row => ({ ...row, price: row.kite_symbol ? quotes.result?.prices[`NSE:${row.kite_symbol}`] ?? null : null })).sort((a, b) => { const x = a[sort], y = b[sort]; if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * (asc ? 1 : -1); });
  return <section className="card"><h2>{indexName} universe</h2><p>Saved constituent snapshot; imported files are not independently authenticated and historical membership is not available. Kite matches require further identity verification.</p><div className="button-row"><a href={sourceUrl} target="_blank" rel="noreferrer">Open NSE constituent CSV</a><label className="file-button">{busy ? "Importing…" : `Import ${indexName} CSV`}<input type="file" accept=".csv,text/csv" disabled={busy} onChange={event => { void importIndex(event.target.files?.[0]); event.target.value = ""; }}/></label></div> {message && <p role="status">{message}</p>}{data && !data.snapshot && <p>No snapshot yet.</p>}{data?.snapshot && <><p>{rows.length} constituents; retrieved {new Date(data.snapshot.retrieved_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST. <a href={data.snapshot.source_url} target="_blank" rel="noreferrer">NSE source</a></p><p role="status">{quotes.message || (quotes.result ? `Price snapshots completed ${formatTime(quotes.result.retrieved_at)}; retrieval may span multiple batches. Last-trade times are not provided and prices may be stale.` : "")}</p><div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (asc ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (key === sort) setAsc(!asc); else { setSort(key); setAsc(true); } }}>{label} {sort === key ? (asc ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.isin}>{columns.map(([key]) => <td key={key}>{key === 'price' ? formatRupees(row.price) : row[key] ?? 'Unmatched'}</td>)}</tr>)}</tbody></table></div></>}</section>;
}
function InstrumentListings() {
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const [exchange, setExchange] = useState('');
  const [sort, setSort] = useState<keyof InstrumentRow | 'price'>('symbol');
  const [direction, setDirection] = useState<'asc' | 'desc'>('asc');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: InstrumentRow[]; total: number; snapshot_id: number | null } | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const limit = 25;
  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ search, exchange, sort: sort === 'price' ? 'symbol' : sort, direction: sort === 'price' ? 'asc' : direction, offset: String(offset), limit: String(limit) });
    setLoading(true); setError(''); setData(null);
    fetch(`/api/v1/instruments?${query}`, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Could not load listings. Check the backend and database.');
      return response.json();
    }).then(result => { setData(result); setLoading(false); }).catch(err => { if (err.name !== 'AbortError') { setError(err.message); setLoading(false); } });
    return () => controller.abort();
  }, [search, exchange, sort, direction, offset]);
  const quotes = useQuotes((data?.items ?? []).map(row => `${row.exchange}:${row.symbol}`));
  const columns: [keyof InstrumentRow | 'price', string][] = [['symbol', 'Symbol'], ['name', 'Name'], ['exchange', 'Exchange'], ['price', 'Last price (page)'], ['instrument_token', 'Instrument token'], ['tick_size', 'Tick size'], ['lot_size', 'Lot size']];
  const displayed = [...(data?.items ?? [])].sort((a, b) => { if (sort !== 'price') return 0; const x = quotes.result?.prices[`${a.exchange}:${a.symbol}`] ?? null; const y = quotes.result?.prices[`${b.exchange}:${b.symbol}`] ?? null; if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return (x - y) * (direction === 'asc' ? 1 : -1); });
  return <section className="card"><h2>Instrument listings</h2><p>Kite EQ listings from the latest saved snapshot. Stock eligibility and index membership are not yet verified.</p><form className="instrument-filters" onSubmit={event => { event.preventDefault(); setOffset(0); setSearch(input); }}><label htmlFor="instrument-search">Search symbol or name</label><input id="instrument-search" value={input} onChange={event => setInput(event.target.value)} /><button type="submit">Search</button><label htmlFor="instrument-exchange">Exchange</label><select id="instrument-exchange" value={exchange} onChange={event => { setOffset(0); setExchange(event.target.value); }}><option value="">All exchanges</option><option value="NSE">NSE</option><option value="BSE">BSE</option></select></form>{loading && <p role="status">Loading listings…</p>}{data && <p role="status">{quotes.message || (quotes.result ? `Price snapshots completed ${formatTime(quotes.result.retrieved_at)}; retrieval may span multiple batches. Last-trade times are not provided and prices may be stale.` : '')} Price sorting applies to the current page.</p>}{error && <p role="alert">{error}</p>}{data && <>{data.snapshot_id === null ? <p>Sync instruments to create a snapshot.</p> : data.total === 0 ? <p>No matching listings.</p> : <><div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (direction === 'asc' ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { setOffset(0); if (sort === key) setDirection(direction === 'asc' ? 'desc' : 'asc'); else { setSort(key); setDirection('asc'); } }}>{label} {sort === key ? (direction === 'asc' ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{displayed.map(row => <tr key={`${row.exchange}-${row.symbol}`}>{columns.map(([key]) => <td key={key}>{key === 'price' ? formatRupees(quotes.result?.prices[`${row.exchange}:${row.symbol}`] ?? null) : key === 'tick_size' ? formatRupees(row.tick_size, 6) : row[key]}</td>)}</tr>)}</tbody></table></div><p>Showing {offset + 1}–{offset + data.items.length} of {data.total} listings.</p><div className="pagination"><button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button><button disabled={offset + limit >= data.total} onClick={() => setOffset(offset + limit)}>Next</button></div></>}</>}</section>;
}
function PortfolioTable({ title, rows }: { title: string; rows: PortfolioRow[] }) {
  const [sort, setSort] = useState<keyof PortfolioRow>('tradingsymbol');
  const [ascending, setAscending] = useState(true);
  const columns: [keyof PortfolioRow, string][] = [['tradingsymbol', 'Symbol'], ['exchange', 'Exchange'], ['quantity', 'Quantity'], ['t1_quantity', 'T1 quantity'], ['average_price', 'Average ₹'], ['last_price', 'Last ₹'], ['pnl', 'P&L ₹']];
  const sorted = [...rows].sort((a, b) => { const x = a[sort], y = b[sort]; if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * (ascending ? 1 : -1); });
  return <section className="card"><h2>{title}</h2>{rows.length === 0 ? <p>No records returned.</p> : <div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (ascending ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (sort === key) setAscending(!ascending); else { setSort(key); setAscending(true); } }}>{label} {sort === key ? (ascending ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{sorted.map((row, index) => <tr key={`${row.exchange}-${row.tradingsymbol}-${index}`}>{columns.map(([key]) => <td key={key}>{key === 'average_price' || key === 'last_price' || key === 'pnl' ? formatRupees(row[key]) : row[key] ?? '—'}</td>)}</tr>)}</tbody></table></div>}</section>;
}

type HistoryRun = { id: number; status: string; requested_from: string; requested_to: string; first_candle: string | null; last_candle: string | null; candle_count: number; retrieved_at: string | null; candidate_weekday_count: number; candidate_weekdays: string[]; error: string | null; identity_differs: boolean };
type HistoryRow = { symbol: string; isin: string; mapped: boolean; latest_run: HistoryRun | null };
const indices = [{ code: 'nifty50', name: 'NIFTY 50', file: 'ind_nifty50list.csv' }, { code: 'niftynext50', name: 'NIFTY Next 50', file: 'ind_niftynext50list.csv' }, { code: 'nifty100', name: 'NIFTY 100', file: 'ind_nifty100list.csv' }, { code: 'niftymidcap150', name: 'NIFTY Midcap 150', file: 'ind_niftymidcap150list.csv' }, { code: 'niftysmallcap250', name: 'NIFTY Smallcap 250', file: 'ind_niftysmallcap250list.csv' }];
type HistoryReview = { symbol: string; isin: string; series: string; status: string; adjustment_basis: string; identity_comparison: string; stored_candle_count: number; recorded_candle_count: number; reference_imports: Record<string, { imported_at: string; sha256: string } | null>; symbol_change_count: number; symbol_changes: {old_symbol: string; new_symbol: string; effective_date: string}[]; prior_symbol_review: {windows:{symbol:string; from:string; before:string}[]; warning:string | null; candidate_count:number; candidates:{symbol:string; series:string; ex_date:string; purpose:string; sources:{import_id:number}[]}[]; identity_verified:boolean}; corporate_action_count: number; corporate_action_scope: {rows:number; earliest_event:string | null; latest_event:string | null; coverage:string; adjustment_verification:string}; corporate_actions: {sources:{import_id:number; sha256:string; imported_at:string; source_url:string}[]; ex_date: string; purpose: string; possible_category: string; observed_closes?: {before_date: string | null; after_date: string | null; change_percent: number | null}}[]; large_open_change_count: number; large_open_changes: {date: string; previous_date: string; change: number}[]; zero_volume_count: number; zero_volume_dates: string[]; calendar_review?: {calendar_days_covered: number; calendar_days_requested: number; missing_session_candidates: string[]; closed_dates_with_candles: string[]; source_reference: string; pre_listing_candidates: string[]; listing_evidence: {listing_date:string; source:string; description:string} | null; listing_conflict:boolean} | null };
function HistoryReviewModal({ review, message, onClose }: {review: HistoryReview | null; message: string; onClose: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className="history-modal" aria-labelledby="history-review-title" onClose={onClose} onClick={event => { if (event.target === event.currentTarget) event.currentTarget.close(); }}>
    <div className="history-modal-header"><div><p className="eyebrow">DATA QUALITY · RETRIEVAL REVIEW</p><h2 id="history-review-title">Historical data review</h2><p>{review ? `${review.symbol} · ${review.isin} · ${review.series}` : 'Reviewing saved retrieval'}</p></div><button type="button" className="history-modal-close" aria-label="Close review" onClick={() => dialog.current?.close()}>×</button></div>
    <div className="history-modal-body" aria-live="polite">{message && <p>{message}</p>}{review && <>
    <p><strong>{review.symbol} · {review.isin} · {review.series}</strong> — retrieval {review.status}; {review.stored_candle_count} stored of {review.recorded_candle_count} recorded candles.</p>
    <p>Not ready for analysis or backtesting. Identity and adjustment basis ({review.adjustment_basis.replace(/_/g, ' ')}) are unverified. Calendar and source rights also require review.</p>
    <p>Latest security-file comparison: <strong>{review.identity_comparison.replace(/_/g, ' ')}</strong>. A match is provisional and does not verify historical identity.</p>
    <p>Latest imported files: {Object.entries(review.reference_imports).map(([kind, value]) => `${kind.replace(/_/g, ' ')}: ${value ? formatTime(value.imported_at) : 'not imported'}`).join(' · ')}. Imports may not cover the requested dates.</p>
    <details><summary>Possible symbol changes: {review.symbol_change_count}</summary><p>Matches the retrieved symbol only, not ISIN; all dates shown, up to 20.</p><ul>{review.symbol_changes.map((item, i) => <li key={i}>{item.effective_date}: {item.old_symbol} → {item.new_symbol}</li>)}</ul></details>
    <details><summary>Possible corporate actions in requested period: {review.corporate_action_count}</summary><p>Matches the retrieved symbol and series across saved imports only; older symbols and series may differ. Imported records span {review.corporate_action_scope.earliest_event ?? "unknown"} to {review.corporate_action_scope.latest_event ?? "unknown"}. These are event dates, not proof of coverage. Adjacent closes can reflect market moves; adjustments remain unverified. Up to 20 matches shown.</p><ul>{review.corporate_actions.map((item, i) => <li key={i}>{item.ex_date}: {item.purpose} ({item.possible_category.replace(/_/g, ' ')}). {item.observed_closes?.change_percent != null ? `Observed close change ${item.observed_closes.change_percent.toFixed(2)}% from ${item.observed_closes.before_date} to ${item.observed_closes.after_date}; not proof of an adjustment.` : 'Adjacent closes unavailable.'} Sources: {item.sources.map(source => `import ${source.import_id} (SHA-256 ${source.sha256})`).join(', ')}.</li>)}</ul></details>
    <details><summary>Earlier-symbol event candidates: {review.prior_symbol_review.candidate_count}</summary><p>These names are linked by the imported symbol-change file, without ISIN proof. Events match the possible symbol and date window across all series; they may belong to a different security. No price adjustment is inferred. Up to 20 events are shown.</p>{review.prior_symbol_review.warning && <p>{review.prior_symbol_review.warning}</p>}<ul>{review.prior_symbol_review.windows.map((w,i) => <li key={i}>{w.symbol}: {w.from} up to (excluding) {w.before}</li>)}</ul><ul>{review.prior_symbol_review.candidates.map((item,i) => <li key={i}>{item.ex_date} · {item.symbol} · {item.series} · {item.purpose} · imports {item.sources.map(source => source.import_id).join(", ")}</li>)}</ul></details>
    <details><summary>Large opening changes: {review.large_open_change_count}</summary><p>At least 20% from the previous observed close, not necessarily the previous session. These are review flags, not proof of a corporate action; up to 20 shown.</p><ul>{review.large_open_changes.map((item, i) => <li key={i}>{item.previous_date} → {item.date}: {(item.change * 100).toFixed(2)}%</li>)}</ul></details>
    <details><summary>Zero-volume candles: {review.zero_volume_count}</summary><p>{review.zero_volume_dates.join(', ') || 'None in this retrieval.'}{review.zero_volume_count > 20 ? ' (first 20 shown)' : ''}</p></details>
    <details><summary>Calendar comparison</summary>{review.calendar_review ? <><p>Calendar has known labels for {review.calendar_review.calendar_days_covered} of {review.calendar_review.calendar_days_requested} requested dates. Unknown or uncovered dates are not counted as covered. Source and labels are unverified; missing sessions may reflect listing or suspension dates.</p><p>Source reference: {review.calendar_review.source_reference}</p><p>Pre-listing candidates: {review.calendar_review.pre_listing_candidates.length}{review.calendar_review.listing_evidence && <> · Listing date: {review.calendar_review.listing_evidence.listing_date} · <a href={review.calendar_review.listing_evidence.source} target="_blank" rel="noreferrer">View NSE evidence</a></>}{review.calendar_review.listing_conflict && " · Conflicting earlier candles require review."}</p><p>Missing session candidates after listing review: {review.calendar_review.missing_session_candidates.length} · {review.calendar_review.missing_session_candidates.slice(0,30).join(', ') || 'None in covered dates'}{review.calendar_review.missing_session_candidates.length > 30 ? ' (first 30)' : ''}</p><p>Candles on dates marked closed: {review.calendar_review.closed_dates_with_candles.length} · {review.calendar_review.closed_dates_with_candles.slice(0,30).join(', ') || 'None in covered dates'}</p></> : <p>No applicable calendar is available for this retrieval.</p>}</details>
  </>}</div><div className="history-modal-footer"><button type="button" onClick={() => dialog.current?.close()}>Close review</button></div></dialog>;
}
function CalendarPanel() {
  const todayIST = new Date(Date.now() + 5.5 * 3600 * 1000);
  const lastDay = new Date(Date.UTC(todayIST.getUTCFullYear(), todayIST.getUTCMonth(), todayIST.getUTCDate() - 1));
  const firstDay = new Date(lastDay); firstDay.setUTCFullYear(firstDay.getUTCFullYear() - 5);
  const [from, setFrom] = useState(firstDay.toISOString().slice(0,10));
  const [to, setTo] = useState(lastDay.toISOString().slice(0,10));
  const [status, setStatus] = useState<{start_date: string; end_date: string; source_reference: string; imported_at: string} | null>(null);
  const [source, setSource] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function load() { const response = await fetch('/api/v1/calendar/nse'); if (!response.ok) throw new Error('Calendar status unavailable. Check the backend and database migration.'); const data = await response.json(); setStatus(data.latest_import); }
  useEffect(() => { void load().catch(error => setMessage(error.message)); }, []);
  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (!file || file.size > 2_000_000 || !source.trim()) { setMessage('Choose a CSV under 2 MB and enter its source reference.'); return; }
    setBusy(true); setMessage('Importing calendar…');
    try { const response = await fetch('/api/v1/calendar/nse/import', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_reference:source.trim(),csv_text:await file.text()})}); const data = await response.json(); if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Import failed.'); await load(); setMessage(`Imported ${data.count} dates. Source and completeness are not independently verified.`); }
    catch(error) { setMessage(error instanceof Error ? error.message : 'Import failed.'); }
    finally { setBusy(false); }
  }
  async function generate(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setMessage('Generating provisional calendar…');
    try { const response = await fetch('/api/v1/calendar/nse/generate-provisional', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({start_date:from,end_date:to})}); const data = await response.json(); if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Generation failed.'); await load(); setMessage(`Generated ${data.count} dates. Weekends are unknown; all labels require source review.`); }
    catch(error) { setMessage(error instanceof Error ? error.message : 'Generation failed.'); } finally { setBusy(false); }
  }
  return <section className="card"><p className="eyebrow">NSE · SOURCE-REFERENCED CALENDAR</p><h2>Exchange session calendar</h2><p>Generate a provisional weekday calendar from the local market-calendar package. Weekend dates remain UNKNOWN because special weekend sessions may be missing. Package coverage is limited to 1996–2026; all labels require review against exchange circulars.</p><form className="history-retrieve" onSubmit={generate}><div><label htmlFor="calendar-from">From date</label><input id="calendar-from" type="date" value={from} onChange={event => setFrom(event.target.value)} required/></div><div><label htmlFor="calendar-to">To date</label><input id="calendar-to" type="date" value={to} max={lastDay.toISOString().slice(0,10)} onChange={event => setTo(event.target.value)} required/></div><button disabled={busy}>{busy ? 'Working…' : 'Generate provisional calendar'}</button></form><p>You may instead import a reviewed CSV with columns DATE and SESSION_TYPE, one row for every calendar date in the period. Use ISO dates and TRADING, CLOSED, SPECIAL or UNKNOWN. Include weekend and special sessions explicitly; mock sessions are not trading sessions.</p><p>Neither calendar is independently authenticated. A holiday list alone does not establish all special sessions, listing dates or suspensions.</p><p><a href="https://www.nseindia.com/resources/exchange-communication-holidays" target="_blank" rel="noreferrer">NSE holiday information</a> · Check exchange circulars for special sessions.</p><form className="instrument-filters" onSubmit={submit}><label htmlFor="calendar-source">Source reference</label><input id="calendar-source" value={source} onChange={event => setSource(event.target.value)} placeholder="Circular URL or reference" required/><label htmlFor="calendar-file">Calendar CSV</label><input id="calendar-file" type="file" accept=".csv,text/csv" onChange={event => setFile(event.target.files?.[0] ?? null)} required/><button disabled={busy}>{busy ? 'Working…' : 'Import calendar'}</button></form><p>{status ? `Latest import: ${status.start_date} to ${status.end_date}, ${formatTime(status.imported_at)}. Source: ${status.source_reference}` : 'No calendar imported.'}</p>{message && <p role="status">{message}</p>}</section>;
}
type DataAssessmentRow = {symbol:string; assessment:string; first_candle:string | null; last_candle:string | null; calendar_covered:number | null; calendar_total:number | null; missing_candidates:number | null; reported_actions:number | null; pre_listing_candidates?:number; listing_evidence?:{listing_date:string; source:string; description:string} | null; corporate_action_scope?:{rows:number; earliest_event:string | null; latest_event:string | null; coverage:string; adjustment_verification:string}; identity_comparison:string; benchmark_status:string; blockers:string[]};
function DataAssessmentPanel() {
  const [rows,setRows] = useState<DataAssessmentRow[] | null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  type Key = 'symbol' | 'assessment' | 'first_candle' | 'last_candle' | 'calendar_covered' | 'missing_candidates' | 'pre_listing_candidates' | 'reported_actions' | 'identity_comparison' | 'benchmark_status';
  const [sort,setSort] = useState<Key>('symbol');
  const [ascending,setAscending] = useState(true);
  async function assess() {
    setBusy(true); setMessage('Assessing saved NIFTY 50 data…');
    try { const response = await fetch('/api/v1/research/data-assessment?index_code=nifty50'); if (!response.ok) throw new Error('Assessment unavailable. Check the backend and migrations.'); const data = await response.json(); setRows(data.items); setMessage(`Assessed ${data.items.length} current constituents. Results are provisional.`); }
    catch(error) { setRows(null); setMessage(error instanceof Error ? error.message : 'Assessment failed.'); } finally { setBusy(false); }
  }
  const columns:[Key,string][] = [['symbol','Stock'],['assessment','Assessment'],['first_candle','First candle'],['last_candle','Last candle'],['calendar_covered','Calendar dates'],['missing_candidates','Missing candidates'],['pre_listing_candidates','Before listing'],['reported_actions','Possible actions'],['identity_comparison','Identity'],['benchmark_status','Benchmark']];
  const sorted = [...(rows ?? [])].sort((a,b) => {const x=a[sort],y=b[sort]; if (x==null) return y==null?0:1; if (y==null) return -1; return (typeof x==='number' && typeof y==='number' ? x-y : String(x).localeCompare(String(y))) * (ascending?1:-1);});
  return <section className="card"><div className="section-intro"><div><p className="eyebrow">NIFTY 50 · DATA QUALITY</p><h2>Stock data assessment</h2><p>Review saved history, reference matches and calendar coverage for each current constituent. No source is treated as independently verified.</p></div><button disabled={busy} onClick={assess}>{busy?'Assessing…':'Assess NIFTY 50'}</button></div>{message && <p role="status">{message}</p>}{rows && <><p>Calendar numbers count only dates with a known label in the latest calendar. Uncovered and UNKNOWN dates do not count as covered. Before-listing counts use linked evidence when available. Possible actions match the retrieved symbol and series across saved imports, not a complete event history; a dash means no corporate-action file is available. Backtesting remains blocked for these unverified histories.</p>{rows.find(row => row.corporate_action_scope?.rows)?.corporate_action_scope && <p>Imported action event dates: {rows.find(row => row.corporate_action_scope?.rows)?.corporate_action_scope?.earliest_event} to {rows.find(row => row.corporate_action_scope?.rows)?.corporate_action_scope?.latest_event}. This range does not prove complete coverage.</p>}<div className="table-wrap"><table><thead><tr>{columns.map(([key,label]) => <th key={key} aria-sort={sort===key?(ascending?'ascending':'descending'):'none'}><button className="sort-button" title={key === "reported_actions" ? "Events matching the saved symbol and series; imports may not cover all events." : key === "missing_candidates" ? "Candidate sessions without a candle after supported listing-date review; calendar labels are provisional." : key === "pre_listing_candidates" ? "Expected sessions before a source-supported listing date; unknown if listing evidence is unavailable." : key === "calendar_covered" ? "Calendar dates with known session labels, not verified exchange coverage." : `Sort by ${label}`} onClick={() => {if (sort===key) setAscending(!ascending); else {setSort(key);setAscending(true);}}}>{label} {sort===key?(ascending?'↑':'↓'):'↕'}</button></th>)}<th>Review reasons</th></tr></thead><tbody>{sorted.map(row => <tr key={row.symbol}><td>{row.symbol}</td><td>{row.assessment}</td><td>{row.first_candle ?? '—'}</td><td>{row.last_candle ?? '—'}</td><td>{row.calendar_covered == null ? 'Unavailable' : `${row.calendar_covered} / ${row.calendar_total}`}</td><td>{row.missing_candidates ?? '—'}</td><td>{row.listing_evidence ? <a href={row.listing_evidence.source} target="_blank" rel="noreferrer" title={`NSE listing date: ${row.listing_evidence.listing_date}`}>{row.pre_listing_candidates ?? 0}</a> : 'Unknown'}</td><td>{row.reported_actions ?? '—'}</td><td>{row.identity_comparison.replace(/_/g,' ')}</td><td>{row.benchmark_status.replace(/_/g,' ')}</td><td><details><summary>{row.blockers.length} reasons</summary><ul className="review-list">{row.blockers.map(reason => <li key={reason}>{reason}</li>)}</ul></details></td></tr>)}</tbody></table></div></>}</section>;
}
function HistoricalData() {
  const istToday = new Date(Date.now() + 5.5 * 60 * 60 * 1000);
  const yesterday = new Date(Date.UTC(istToday.getUTCFullYear(), istToday.getUTCMonth(), istToday.getUTCDate() - 1));
  const fiveYearsAgo = new Date(yesterday); fiveYearsAgo.setUTCFullYear(fiveYearsAgo.getUTCFullYear() - 5);
  const [startDate, setStartDate] = useState(fiveYearsAgo.toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState(yesterday.toISOString().slice(0, 10));
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [historyIndex, setHistoryIndex] = useState('nifty50');
  const [coverageLoading, setCoverageLoading] = useState(true);
  const [message, setMessage] = useState('Loading coverage…');
  const [busy, setBusy] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [review, setReview] = useState<HistoryReview | null>(null);
  const [reviewMessage, setReviewMessage] = useState('');
  const reviewRequest = useRef(0);
  const [sort, setSort] = useState<'symbol' | 'status' | 'count' | 'requested' | 'first' | 'last' | 'gaps' | 'retrieved'>('symbol');
  const [asc, setAsc] = useState(true);
  const stop = useRef(false);
  useEffect(() => () => { stop.current = true; }, []);
  async function load(indexCode: string, signal?: AbortSignal) {
    try { const response = await fetch(`/api/v1/history/daily/coverage?index_code=${encodeURIComponent(indexCode)}`, { signal }); if (!response.ok) throw new Error(); const data = await response.json(); if (!signal?.aborted) { setRows(data.coverage); setMessage(''); setCoverageLoading(false); } }
    catch { if (!signal?.aborted) { setMessage('Coverage unavailable. Check the database and migrations.'); setCoverageLoading(false); } }
  }
  useEffect(() => { const controller = new AbortController(); setRows([]); setCoverageLoading(true); setMessage('Loading coverage…'); void load(historyIndex, controller.signal); return () => controller.abort(); }, [historyIndex]);
  async function loadReview(runId: number) {
    const request = ++reviewRequest.current;
    setReviewOpen(true); setReview(null); setReviewMessage('Loading review…');
    try {
      const response = await fetch(`/api/v1/history/daily/${runId}/review`);
      if (!response.ok) throw new Error();
      const data: HistoryReview = await response.json();
      if (request === reviewRequest.current) { setReview(data); setReviewMessage(''); }
    } catch { if (request === reviewRequest.current) setReviewMessage('Review unavailable. Check the backend.'); }
  }
  async function ingest(symbols: string[], reuseExisting: boolean) {
    if (!startDate || !endDate || startDate > endDate || endDate > yesterday.toISOString().slice(0, 10)) { setMessage('Choose a valid period ending before today in IST.'); return; }
    stop.current = false; setBusy(true); let successes = 0, failures = 0, reused = 0;
    for (const [index, symbol] of symbols.entries()) {
      if (stop.current) break;
      setMessage(`Retrieving ${symbol} (${index + 1} of ${symbols.length})…`);
      try {
        const response = await fetch('/api/v1/history/daily/ingest', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ symbol, index_code: historyIndex, reuse_existing: reuseExisting, start_date: startDate, end_date: endDate }) });
        if (!response.ok) { failures++; if (response.status === 401 || response.status === 422) { const body = await response.json(); setMessage(body.detail || 'Unable to continue.'); await load(historyIndex); setMessage(body.detail || 'Unable to continue.'); setBusy(false); return; } }
        else { const result = await response.json(); if (result.reused) reused++; else successes++; }
      } catch { failures++; }
    }
    const stopped = stop.current; await load(historyIndex); setMessage(`${stopped ? 'Stopped.' : 'Finished.'} ${successes} retrieved; ${reused} existing retrieval(s) reused; ${failures} failed. See each row for details.`); setBusy(false);
  }
  const columns: [typeof sort, string][] = [['symbol','Stock'],['status','Status'],['requested','Requested period'],['count','Candles'],['first','First candle'],['last','Last candle'],['gaps','Weekday candidates'],['retrieved','Retrieved']];
  function value(row: HistoryRow, key: typeof sort): string | number { if (key === 'symbol') return row.symbol; if (key === 'status') return row.latest_run?.status ?? 'not retrieved'; if (key === 'count') return row.latest_run?.candle_count ?? -1; if (key === 'requested') return row.latest_run?.requested_from ?? ''; if (key === 'retrieved') return row.latest_run?.retrieved_at ?? ''; if (key === 'first') return row.latest_run?.first_candle ?? ''; if (key === 'last') return row.latest_run?.last_candle ?? ''; return row.latest_run?.candidate_weekday_count ?? -1; }
  const sorted = [...rows].sort((a,b) => { const x=value(a,sort), y=value(b,sort); return (typeof x === 'number' && typeof y === 'number' ? x-y : String(x).localeCompare(String(y))) * (asc ? 1 : -1); });
  const completed = rows.filter(row => row.latest_run?.status === 'complete').length;
  const candles = rows.reduce((total, row) => total + (row.latest_run?.candle_count ?? 0), 0);
  return <div className="history-page">
    <section className="card history-hero">
      <div className="history-hero-heading"><div><p className="eyebrow">KITE CONNECT · DAILY OHLCV</p><h2>Historical data coverage</h2><p>Retrieve and review saved daily candles for the selected current index.</p></div><span className="status-badge soft-amber"><span className="status-dot amber-dot"/>Unverified data</span></div>
      <div className="history-summary"><div><span>COMPLETED RETRIEVALS</span><strong>{completed} <small>/ {rows.length} stocks</small></strong></div><div><span>CANDLES IN LATEST RUNS</span><strong>{candles.toLocaleString('en-IN')}</strong></div><div><span>ANALYSIS STATUS</span><strong>Not ready</strong></div></div>
      <div className="history-notice"><span aria-hidden="true">!</span><p>Identity, corporate actions, adjustments and exchange sessions are not yet verified. These records are not ready for analysis or backtesting. Current constituents do not represent historical index membership.</p></div>
      <form className="history-retrieve" onSubmit={event => { event.preventDefault(); void ingest(rows.filter(row => row.mapped).map(row => row.symbol), true); }}>
        <div><label htmlFor="history-index">Index</label><select id="history-index" disabled={busy} value={historyIndex} onChange={event => setHistoryIndex(event.target.value)}>{indices.map(index => <option key={index.code} value={index.code}>{index.name}</option>)}</select></div>
        <div><label htmlFor="history-from">From date</label><input id="history-from" type="date" value={startDate} onChange={event => setStartDate(event.target.value)} required/></div>
        <div><label htmlFor="history-to">To date</label><input id="history-to" type="date" max={yesterday.toISOString().slice(0,10)} value={endDate} onChange={event => setEndDate(event.target.value)} required/></div>
        <button disabled={busy || coverageLoading || !rows.some(row => row.mapped)} type="submit">Retrieve selected index</button>{busy && <button type="button" className="secondary-button" onClick={() => { stop.current = true; }}>Stop after current stock</button>}
      </form><p className="history-helper">Bulk retrieval reuses matching saved history covering the selected dates. Use a stock's Retrieve button to refresh it. Today's daily candle is excluded.</p><p role="status" className="history-message">{message}</p>
    </section>
    <section className="card history-coverage"><div className="history-coverage-heading"><div><p className="eyebrow">SAVED RETRIEVALS</p><h2>Coverage by stock</h2><p>Latest retrieval per stock, including failed attempts. Earlier runs are preserved.</p></div><span className="history-count">{rows.length} stocks</span></div>
      <div className="table-wrap"><table><thead><tr>{columns.map(([key,label]) => <th key={key} aria-sort={sort === key ? (asc ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (sort === key) setAsc(!asc); else { setSort(key); setAsc(true); } }}>{label} {sort === key ? (asc ? '↑' : '↓') : '↕'}</button></th>)}<th>Action</th></tr></thead><tbody>{sorted.map(row => <tr key={row.isin}><td><strong>{row.symbol}</strong></td><td><span className={`history-run-status ${row.latest_run?.status === 'complete' ? 'complete' : ''}`}>{row.latest_run?.status ?? (row.mapped ? 'Not retrieved' : 'Unmatched')}</span>{row.latest_run?.identity_differs && <small className="history-identity-warning">Listing differs from saved run; review required</small>}{row.latest_run?.error && <details><summary>Reason</summary><small>{row.latest_run.error}</small></details>}</td><td>{row.latest_run ? `${row.latest_run.requested_from} to ${row.latest_run.requested_to}` : '—'}</td><td>{row.latest_run?.candle_count?.toLocaleString('en-IN') ?? '—'}</td><td>{row.latest_run?.first_candle ?? '—'}</td><td>{row.latest_run?.last_candle ?? '—'}</td><td>{row.latest_run && ['complete','no_data'].includes(row.latest_run.status) ? <details><summary>{row.latest_run.candidate_weekday_count}</summary><small>First 30 candidates: {row.latest_run.candidate_weekdays.join(', ') || 'None'}</small></details> : '—'}</td><td>{row.latest_run?.retrieved_at ? formatTime(row.latest_run.retrieved_at) : '—'}</td><td><div className="history-actions"><button className="secondary-button" disabled={busy || !row.mapped} onClick={() => void ingest([row.symbol], false)}>Retrieve</button>{row.latest_run && <button className="history-review-button" onClick={() => void loadReview(row.latest_run!.id)}>Review</button>}</div></td></tr>)}</tbody></table></div>
      {rows.length === 0 && <p>No constituents are available for this index. Import its current snapshot on the Market indices page.</p>}<p className="history-footnote">Weekday candidates can include holidays, pre-listing dates or suspensions; they are not confirmed missing candles. Weekend sessions are not assessed. Provider adjustments remain unverified.</p>
    </section>
    <CalendarPanel/><DataAssessmentPanel/>{reviewOpen && <HistoryReviewModal review={review} message={reviewMessage} onClose={() => { reviewRequest.current++; setReviewOpen(false); }}/>}
  </div>;
}

type ReferenceKind = 'securities' | 'symbol_changes' | 'corporate_actions';
type Identity = { isin: string; name: string; index_symbol: string; index_series: string; nse_symbol: string | null; nse_series: string | null; kite_symbol: string | null; kite_token: number | null; status: string };
const referenceSources: {kind: ReferenceKind; label: string; url: string; note: string}[] = [
  {kind:'securities', label:'NSE equity securities', url:'https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv', note:'Current symbol and ISIN reference.'},
  {kind:'symbol_changes', label:'NSE symbol changes', url:'https://nsearchives.nseindia.com/content/equities/symbolchange.csv', note:'Reported old and new symbols; the file does not provide ISIN.'},
  {kind:'corporate_actions', label:'NSE corporate actions', url:'https://www.nseindia.com/companies-listing/corporate-filings-actions?tabIndex=equity', note:'Download the equity CSV for the period you want to inspect.'},
];
function ReferenceData() {
  const [tab, setTab] = useState<'identity' | 'symbol_changes' | 'corporate_actions'>('identity');
  const [statuses, setStatuses] = useState<Record<string, {imported_at:string; row_count:number; source_url:string} | null>>({});
  const [sourceReferences, setSourceReferences] = useState<Partial<Record<ReferenceKind,string>>>({});
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [records, setRecords] = useState<Record<string,string | boolean | null>[]>([]);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [sort, setSort] = useState('symbol');
  const [direction, setDirection] = useState<'asc'|'desc'>('asc');
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([fetch('/api/v1/reference/status', {signal:controller.signal}), fetch('/api/v1/reference/identity', {signal:controller.signal})]).then(async ([status, identity]) => {
      if (!status.ok || !identity.ok) throw new Error();
      setStatuses(await status.json()); setIdentities((await identity.json()).items);
    }).catch(error => { if (error.name !== 'AbortError') setMessage('Reference data is unavailable. Check the backend and database migration.'); });
    return () => controller.abort();
  }, [version]);
  useEffect(() => {
    if (tab === 'identity') return;
    const controller = new AbortController();
    const params = new URLSearchParams({search:query, sort: ['date','symbol','name'].includes(sort) ? sort : 'date', direction, offset:String(offset), limit:'25'});
    fetch(`/api/v1/reference/${tab}/records?${params}`, {signal:controller.signal}).then(async response => { if (!response.ok) throw new Error(); const data = await response.json(); setRecords(data.items); setTotal(data.total); }).catch(error => { if (error.name !== 'AbortError') setMessage('Could not load reference records.'); });
    return () => controller.abort();
  }, [tab, query, sort, direction, offset, version]);
  async function importFile(kind: ReferenceKind, file?: File) {
    if (!file) return;
    if (file.size > 2_000_000) { setMessage('The CSV exceeds the 2 MB limit.'); return; }
    setBusy(true); setMessage(`Importing ${kind.replace('_',' ')}…`);
    try {
      const response = await fetch(`/api/v1/reference/${kind}/import`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({csv_text:await file.text(), source_reference:sourceReferences[kind]?.trim() || null})});
      if (!response.ok) { const body = await response.json(); throw new Error(typeof body.detail === 'string' ? body.detail : 'Import failed.'); }
      const data = await response.json(); setVersion(value => value+1); setMessage(`Imported ${data.row_count} records. Source authenticity and coverage are not independently verified.`);
    } catch(error) { setMessage(error instanceof Error ? error.message : 'Import failed.'); }
    finally { setBusy(false); }
  }
  function switchTab(next: typeof tab) { setTab(next); setOffset(0); setSearch(''); setQuery(''); setSort(next === 'identity' ? 'symbol' : 'date'); setDirection('asc'); }
  function toggleSort(key:string) { setOffset(0); if (sort === key) setDirection(direction === 'asc' ? 'desc' : 'asc'); else { setSort(key); setDirection('asc'); } }
  const filtered = identities.filter(row => `${row.index_symbol} ${row.nse_symbol ?? ''} ${row.name} ${row.isin}`.toLowerCase().includes(query.toLowerCase()));
  const identityField: Record<string, keyof Identity> = {symbol:'index_symbol', name:'name', isin:'isin', current:'nse_symbol', index_series:'index_series', nse_series:'nse_series', status:'status'};
  const identitySort = identityField[sort] ?? 'index_symbol';
  const identityRows = [...filtered].sort((a,b) => String(a[identitySort] ?? '').localeCompare(String(b[identitySort] ?? '')) * (direction === 'asc' ? 1 : -1));
  return <><section className="card"><p className="eyebrow">SOURCE FILES · MANUAL IMPORT</p><h2>Security identity &amp; corporate actions</h2><p>Import source files to compare current index ISINs with NSE symbols and the latest Kite listings. User-provided source descriptions are not independently authenticated; older imports may contain a default NSE link rather than a confirmed origin. Files must use the expected CSV columns. Automated NSE downloading is disabled; confirm the applicable data-use rights, especially before simulation or backtesting.</p><div className="reference-grid">{referenceSources.map(source => <div className="reference-source" key={source.kind}><strong>{source.label}</strong><p>{source.note}</p><p>{statuses[source.kind] ? `${statuses[source.kind]!.row_count} records imported ${formatTime(statuses[source.kind]!.imported_at)}` : 'No file imported'}</p>{statuses[source.kind] && <p>Saved source reference: {statuses[source.kind]!.source_url} (not independently verified).</p>}<label htmlFor={`reference-source-${source.kind}`} title="Identify the actual provider or URL for this file. The source and usage rights are not verified automatically.">Source reference for next import (optional)</label><input id={`reference-source-${source.kind}`} type="text" maxLength={500} placeholder="Provider name or source URL" value={sourceReferences[source.kind] ?? ''} onChange={event => setSourceReferences(previous => ({...previous, [source.kind]:event.target.value}))}/><div className="button-row"><a href={source.url} target="_blank" rel="noreferrer">Open source</a><label className="file-button">Import CSV<input type="file" accept=".csv,text/csv" disabled={busy} onChange={event => { void importFile(source.kind,event.target.files?.[0]); event.target.value=''; }}/></label></div></div>)}</div>{message && <p role="status">{message}</p>}</section><section className="card"><div className="reference-tabs" role="group" aria-label="Reference data selection">{([['identity','Identity'],['symbol_changes','Symbol changes'],['corporate_actions','Corporate actions']] as const).map(([id,label]) => <button key={id} className={`reference-tab ${tab === id ? 'reference-tab-active' : ''}`} aria-pressed={tab === id} onClick={() => switchTab(id)}>{label}</button>)}</div><p>{tab === 'identity' ? 'Comparison only: NSE symbol and series come from the imported file. BE is a trade-for-trade series and remains flagged for review; identity conflicts and changes also require review. A symbol match is not independently verified.' : tab === 'symbol_changes' ? 'Only the latest imported file is shown; previous imports remain stored. These reported symbol changes do not include ISIN and are not automatically attached to a security.' : 'Only the latest imported file is shown; earlier imports remain stored. Event labels are tentative text matches, and any ISIN is only a current-symbol candidate. An overlapping window means the date falls within a requested history period, not that the action or adjustment is verified. No matching row does not establish complete coverage. Prices have not been adjusted.'}</p><form className="instrument-filters" onSubmit={event => { event.preventDefault(); setOffset(0); setQuery(search); }}><label htmlFor="reference-search">Search</label><input id="reference-search" value={search} onChange={event => setSearch(event.target.value)}/><button type="submit">Search</button></form><div className="table-wrap"><table><thead><tr>{(tab === 'identity' ? [['symbol','Index symbol'],['name','Company'],['isin','ISIN'],['index_series','Index series'],['current','NSE symbol (imported)'],['nse_series','NSE series (imported)'],['status','Comparison']] : tab === 'symbol_changes' ? [['date','Effective date'],['symbol','New symbol'],['name','Company']] : [['date','Ex-date'],['symbol','Symbol'],['name','Company']]).map(([key,label]) => <th key={key} aria-sort={sort === key ? (direction === 'asc' ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => toggleSort(key)}>{label} {sort === key ? (direction === 'asc' ? '↑' : '↓') : '↕'}</button></th>)}{tab === 'identity' ? <><th>Kite symbol</th><th>Kite token</th></> : tab === 'symbol_changes' ? <th>Old symbol</th> : <><th>Series</th><th>Purpose</th><th>Possible event</th><th>Identity comparison</th><th>History window</th><th>Record date</th></>}</tr></thead><tbody>{tab === 'identity' ? identityRows.slice(offset,offset+25).map(row => <tr key={row.isin}><td>{row.index_symbol}</td><td>{row.name}</td><td>{row.isin}</td><td>{row.index_series}</td><td>{row.nse_symbol ?? '—'}</td><td>{row.nse_series ?? '—'}</td><td>{row.status.replace(/_/g,' ')}</td><td>{row.kite_symbol ?? '—'}</td><td>{row.kite_token ?? '—'}</td></tr>) : records.map((row,index) => <tr key={index}><td>{tab === 'symbol_changes' ? row.effective_date : row.ex_date}</td><td>{tab === 'symbol_changes' ? row.new_symbol : row.symbol}</td><td>{row.name}</td>{tab === 'symbol_changes' ? <td>{row.old_symbol}</td> : <><td>{row.series}</td><td>{row.purpose}</td><td>{typeof row.possible_category === 'string' ? row.possible_category.replace(/_/g,' ') : '—'}</td><td>{row.identity_match === 'current_symbol_candidate' ? `Current-symbol candidate: ${row.candidate_isin}` : row.identity_match === 'ambiguous' ? 'Ambiguous' : 'Not matched'}</td><td>{row.history_overlap === true ? 'Overlaps · review' : row.history_overlap === false ? 'No overlapping run' : 'Unknown'}</td><td>{row.record_date ?? '—'}</td></>}</tr>)}</tbody></table></div><p>{tab === 'identity' ? identityRows.length : total} records. {tab !== 'identity' && !statuses[tab] ? 'Import a file to view records.' : ''}</p><div className="pagination"><button disabled={offset === 0} onClick={() => setOffset(Math.max(0,offset-25))}>Previous</button><button disabled={offset+25 >= (tab === 'identity' ? identityRows.length : total)} onClick={() => setOffset(offset+25)}>Next</button></div></section></>;
}

type ResearchRow = {symbol: string; name: string; isin: string; recommendation: string; status: string; score: number | null; checks: {name: string; passed: boolean; values?: Record<string, number>}[]; price: number | null; price_date: string | null; price_age_calendar_days?: number; rsi?: number; relative_volume?: number; resistance?: number | null; benchmark_status?: string; relative_return?: number | null; benchmark_lookback?: number; benchmark_run_id?: number | null; benchmark_evidence?: {stock_return: number | null; benchmark_return: number | null; period_from: string | null; period_to: string | null; stock_bars_in_window: number | null; missing_benchmark_bars: number | null; calendar_days_since_stock_close: number | null}; observations?: {bars: number; average_volume_20: number | null; atr_14: number | null}; run_id: number | null; reason: string; validation_blockers?: string[]};
const researchHelp: Record<string, string> = {
  'DAILY CANDLES': 'The number of saved daily price bars in this retrieval. More history supports longer indicators; at least 50 bars are needed for the EMA 50 check. This count does not confirm missing sessions or data quality.',
  'AVERAGE VOLUME · 20 BARS': 'Average shares traded per daily bar over the latest 20 bars, including the latest bar. Higher volume can aid liquidity, but there is no universal good range; spread, order depth and trade size also matter.',
  'ATR · 14 BARS': 'Average true range measures typical price movement, including gaps, over 14 bars in rupees. Higher means more volatility, not a better signal. There is no universal range; compare ATR with the share price and your risk tolerance.',
  'RSI · 14 BARS': 'Momentum indicator ranging from 0 to 100. This experimental screen requires RSI ≥ 50; higher shows stronger recent momentum, but very high RSI can persist or reverse and is not automatically better.',
  'RELATIVE VOLUME': 'Latest bar volume divided by the preceding 20-bar average. 1× equals that average; this experimental breakout screen requires at least 1.5×. Higher suggests unusual activity, not guaranteed buying interest or liquidity.',
  'PRIOR 20-BAR HIGH': 'Highest intraday high in the preceding 20 bars, excluding the latest bar. The screen requires the latest close above this level and no more than 3% above it. The rupee level is not inherently good when higher or lower.',
  'NIFTY 50 RELATIVE STRENGTH': 'Stock return minus NIFTY 50 return over the same 20 daily bars, expressed in percentage points. Positive means the stock outperformed over that window; negative means it underperformed. Matching dates are required. Shared missing sessions are not detectable without a calendar; this is not a prediction or a standalone buy signal.',
};
function IndicatorLabel({label}: {label: string}) {
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState<{left: number; top: number; width: number; maxHeight: number} | null>(null);
  useEffect(() => {
    if (!position) return;
    function dismiss(event: PointerEvent) { if (!root.current?.contains(event.target as Node)) setPosition(null); }
    function onKey(event: KeyboardEvent) { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); setPosition(null); button.current?.focus(); } }
    function onScroll(event: Event) { if (!root.current?.contains(event.target as Node)) setPosition(null); }
    function close() { setPosition(null); }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', close);
    return () => { document.removeEventListener('pointerdown', dismiss); document.removeEventListener('keydown', onKey, true); document.removeEventListener('scroll', onScroll, true); window.removeEventListener('resize', close); };
  }, [position]);
  function toggle() {
    if (position) { setPosition(null); return; }
    const anchor = button.current?.getBoundingClientRect();
    const modal = button.current?.closest('dialog')?.getBoundingClientRect();
    if (!anchor || !modal) return;
    const width = Math.min(280, modal.width - 24);
    const maxHeight = Math.min(220, modal.height - 24);
    const left = Math.max(modal.left + 12, Math.min(anchor.left, modal.right - width - 12));
    const top = anchor.bottom + 8 + maxHeight <= modal.bottom - 12 ? anchor.bottom + 8 : Math.max(modal.top + 12, anchor.top - maxHeight - 8);
    setPosition({left, top, width, maxHeight});
  }
  const id = `indicator-help-${label.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`;
  return <div className="indicator-label" ref={root}><span>{label}</span><button ref={button} type="button" className="indicator-help-button" aria-label={`Explain ${label}`} aria-expanded={position !== null} aria-describedby={position ? id : undefined} onClick={toggle}>i</button>{position && <div id={id} role="tooltip" className="indicator-tooltip" style={position}>{researchHelp[label]}</div>}</div>;
}
const researchColumnHelp: Record<string, string> = {
  symbol: 'The stock’s current index symbol and ISIN from the latest imported constituent snapshot. Identity remains unverified.',
  status: 'Shows whether the available historical data met the four experimental technical checks. A setup is not a buy recommendation.',
  score: 'Number of experimental technical conditions met out of four. This is not the planned 100-point score.',
  price: 'The close of the latest saved daily candle, shown in rupees. It is not a live or necessarily executable price.',
  price_date: 'The date of the latest saved daily candle. A recent date does not prove that the source or trading sessions are complete.',
  relative_return: 'Stock return minus NIFTY 50 return over the same 20 observed daily bars, in percentage points. Positive indicates outperformance over that period; missing dates can make it unavailable.',
  recommendation: 'The current trade decision. This research preview remains NO TRADE until the required data and trade validation are completed.',
  evidence: 'Open the technical checks and their supporting values. Sorting this column orders stocks by the number of checks passed.',
};
function ColumnHelp({label, description}: {label: string; description: string}) {
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState<{left: number; top: number; width: number} | null>(null);
  useEffect(() => {
    if (!position) return;
    function dismiss(event: PointerEvent) { if (!root.current?.contains(event.target as Node)) setPosition(null); }
    function onKey(event: KeyboardEvent) { if (event.key === 'Escape') { event.preventDefault(); setPosition(null); button.current?.focus(); } }
    function close() { setPosition(null); }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', onKey);
    document.addEventListener('scroll', close, true);
    window.addEventListener('resize', close);
    return () => { document.removeEventListener('pointerdown', dismiss); document.removeEventListener('keydown', onKey); document.removeEventListener('scroll', close, true); window.removeEventListener('resize', close); };
  }, [position]);
  function toggle() {
    if (position) { setPosition(null); return; }
    const anchor = button.current?.getBoundingClientRect();
    if (!anchor) return;
    const width = Math.min(280, window.innerWidth - 24);
    const left = Math.max(12, Math.min(anchor.left, window.innerWidth - width - 12));
    const top = Math.min(anchor.bottom + 8, Math.max(12, window.innerHeight - 200));
    setPosition({left, top, width});
  }
  const id = `column-help-${label.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`;
  return <span className="column-help" ref={root}><button ref={button} type="button" className="column-help-button" aria-label={`Explain ${label}`} aria-expanded={position !== null} aria-describedby={position ? id : undefined} onClick={toggle}>i</button>{position && <span id={id} role="tooltip" className="column-help-popover" style={position}>{description}</span>}</span>;
}
function criterionValues(values?: Record<string, number>): string | null {
  if (!values) return null;
  const labels: Record<string, string> = {close: 'Close', ema_20: 'EMA 20', ema_50: 'EMA 50', rsi: 'RSI', relative_volume: 'Relative volume', prior_high: 'Prior high', extension_percent: 'Extension vs high'};
  return Object.entries(values).map(([key, value]) => `${labels[key] ?? key}: ${key === 'rsi' ? value.toFixed(2) : key === 'relative_volume' ? `${value.toFixed(2)}×` : key === 'extension_percent' ? `${value.toFixed(2)}%` : formatRupees(value)}`).join(' · ');
}
function decisionClass(decision: string): string {
  const label = decision.trim().toUpperCase();
  if (label === 'NO TRADE' || label === 'EXIT' || label === 'SELL') return 'decision-negative';
  if (label === 'BUY' || label === 'BUY CANDIDATE' || label === 'BUY ZONE REACHED') return 'decision-positive';
  if (label === 'HOLD' || label === 'WATCH') return 'decision-caution';
  return 'decision-neutral';
}
function ResearchDetailsModal({row, indexCode, onClose}: {row: ResearchRow; indexCode: string; onClose: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [quote, setQuote] = useState<DetailedQuote | null>(null);
  const [quoteMessage, setQuoteMessage] = useState('');
  const [quoteBusy, setQuoteBusy] = useState(false);
  useEffect(() => { dialog.current?.showModal(); }, []);
  async function checkQuote() {
    setQuoteBusy(true); setQuote(null); setQuoteMessage('Checking Kite quote…');
    try {
      const key = `NSE:${row.symbol}`;
      const response = await fetch('/api/v1/integrations/kite/quotes/detailed', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({instruments: [key]})});
      if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite in Settings.' : 'Quote unavailable.');
      const data = await response.json(); setQuote(data.quotes[key] ?? null); setQuoteMessage(`Quote retrieved ${formatTime(data.retrieved_at)}.`);
    } catch (error) { setQuoteMessage(error instanceof Error ? error.message : 'Quote unavailable.'); }
    finally { setQuoteBusy(false); }
  }
  return <dialog ref={dialog} className="history-modal research-modal" aria-labelledby="research-details-title" onClose={onClose} onClick={event => { const bounds = event.currentTarget.getBoundingClientRect(); if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) event.currentTarget.close(); }}>
    <div className="history-modal-header"><div><p className="eyebrow">TECHNICAL EVIDENCE · RESEARCH ONLY</p><h2 id="research-details-title">{row.symbol} research details</h2><p>{row.isin} · {row.price_date ? `Last close ${row.price_date}` : 'Price date unavailable'}</p></div><button type="button" className="history-modal-close" aria-label="Close research details" onClick={() => dialog.current?.close()}>×</button></div>
    <div className="history-modal-body"><div className="research-modal-summary"><div><span>LAST CLOSE</span><strong>{formatRupees(row.price)}</strong></div><div><span>CHECKS PASSED</span><strong>{row.score === null ? 'Unavailable' : `${row.score} / ${row.checks.length}`}</strong></div><div><span>DECISION</span><span className={`research-decision ${decisionClass(row.recommendation)}`}>{row.recommendation}</span></div></div><p className="research-modal-note">{row.status === 'TECHNICAL CHECKS MET' ? 'Technical setup identified. Trade validation is pending. ' : ''}{row.reason} {row.run_id ? `Retrieval ${row.run_id}.` : ''}</p><h3>Technical criteria</h3>{row.checks.length ? <ul className="research-check-list">{row.checks.map(check => <li key={check.name} className={check.passed ? 'check-passed' : 'check-failed'}><span className="check-icon" aria-hidden="true">{check.passed ? '✓' : '×'}</span><span className="criterion-text">{check.name}{criterionValues(check.values) && <small>{criterionValues(check.values)}</small>}</span><strong>{check.passed ? 'Met' : 'Not met'}</strong></li>)}</ul> : <p>No criteria are available for this stock.</p>}<h3>Stock observations</h3><div className="research-modal-summary"><div><IndicatorLabel label="DAILY CANDLES"/><strong>{row.observations?.bars ?? 'Unavailable'}</strong></div><div><IndicatorLabel label="AVERAGE VOLUME · 20 BARS"/><strong>{row.observations?.average_volume_20 != null ? Math.round(row.observations.average_volume_20).toLocaleString('en-IN') : 'Unavailable'}</strong></div><div><IndicatorLabel label="ATR · 14 BARS"/><strong>{formatRupees(row.observations?.atr_14 ?? null)}</strong></div></div><div className="research-modal-summary"><div><IndicatorLabel label="RSI · 14 BARS"/><strong>{row.rsi != null ? row.rsi.toFixed(1) : 'Unavailable'}</strong></div><div><IndicatorLabel label="RELATIVE VOLUME"/><strong>{row.relative_volume != null ? `${row.relative_volume.toFixed(2)}×` : 'Unavailable'}</strong></div><div><IndicatorLabel label="PRIOR 20-BAR HIGH"/><strong>{formatRupees(row.resistance ?? null)}</strong></div></div><div className="research-modal-summary"><div><IndicatorLabel label="NIFTY 50 RELATIVE STRENGTH"/><strong>{row.relative_return != null ? `${row.relative_return >= 0 ? '+' : ''}${(row.relative_return * 100).toFixed(2)} pp` : 'Unavailable'}</strong><small className="research-validation">{row.relative_return != null ? `Past ${row.benchmark_lookback ?? 20} bars · unverified` : (row.benchmark_status ?? 'unavailable').replace(/_/g, ' ')}</small></div></div>{row.benchmark_evidence && <p className="research-modal-note">Comparison period: {row.benchmark_evidence.period_from ?? 'unavailable'} to {row.benchmark_evidence.period_to ?? 'unavailable'} · Stock return: {row.benchmark_evidence.stock_return != null ? `${(row.benchmark_evidence.stock_return * 100).toFixed(2)}%` : 'unavailable'} · NIFTY 50 return: {row.benchmark_evidence.benchmark_return != null ? `${(row.benchmark_evidence.benchmark_return * 100).toFixed(2)}%` : 'unavailable'} · Stock bars: {row.benchmark_evidence.stock_bars_in_window ?? 'unknown'} · Unmatched benchmark dates: {row.benchmark_evidence.missing_benchmark_bars ?? 'unknown'}. Calendar completeness and current quote freshness remain unverified.</p>}<p className="research-modal-note">{row.price_age_calendar_days != null ? `The last saved close is ${row.price_age_calendar_days} calendar day(s) old.` : 'Saved close age is unavailable.'} These observations use unverified candles; average volume is not a liquidity approval, and calendar days are not verified sessions.</p><div className="research-quote-check"><button type="button" onClick={checkQuote} disabled={quoteBusy || row.price === null}>{quoteBusy ? 'Checking…' : 'Check current quote'}</button>{quoteMessage && <p role="status">{quoteMessage}</p>}{quote && <p>Last price: <strong>{formatRupees(quote.last_price)}</strong> · Last trade: {quote.last_trade_time ?? 'unavailable'} · Freshness: {quote.freshness.replace(/_/g, ' ')}. Timezone and listing identity may be unverified; this is not an execution price.</p>}</div><h3>Trade validation pending</h3><p className="research-modal-note">The following checks must be resolved before a trade candidate can be considered:</p>{row.validation_blockers?.length ? <ul className="research-blockers">{row.validation_blockers.map(blocker => <li key={blocker}>{blocker}</li>)}</ul> : <p className="research-modal-note">Validation details unavailable. Restart the backend to load the latest checks.</p>}<p className="research-modal-note">These technical checks are experimental. They do not establish data quality or constitute a trading recommendation.</p></div>
    <div className="history-modal-footer"><a className="stock-research-link" href={`#stock-research?index=${encodeURIComponent(indexCode)}&symbol=${encodeURIComponent(row.symbol)}`}>View price chart</a><button type="button" onClick={() => dialog.current?.close()}>Close details</button></div>
  </dialog>;
}
function BenchmarkPanel({onUpdated}: {onUpdated: () => void}) {
  const todayIST = new Date(Date.now() + 5.5 * 3600 * 1000);
  const end = new Date(Date.UTC(todayIST.getUTCFullYear(), todayIST.getUTCMonth(), todayIST.getUTCDate() - 1));
  const start = new Date(end); start.setUTCFullYear(start.getUTCFullYear() - 5);
  const [from, setFrom] = useState(start.toISOString().slice(0,10));
  const [to, setTo] = useState(end.toISOString().slice(0,10));
  const [run, setRun] = useState<{status: string; candle_count: number; completed_at: string | null; requested_from: string; requested_to: string; error: string | null} | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function load() { const response = await fetch('/api/v1/research/benchmark'); if (!response.ok) throw new Error('Benchmark status unavailable; check the backend and database migration.'); const data = await response.json(); setRun(data.latest_run); }
  useEffect(() => { void load().catch(error => setMessage(error.message)); }, []);
  async function refresh(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setMessage('Retrieving NIFTY 50 benchmark history from Kite…');
    try { const response = await fetch('/api/v1/research/benchmark/refresh', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({start_date:from,end_date:to})}); if (!response.ok) { const data = await response.json(); throw new Error(typeof data.detail === 'string' ? data.detail : 'Benchmark retrieval failed.'); } const data = await response.json(); await load(); onUpdated(); setMessage(`Retrieved ${data.candle_count} daily candles. Data and trading sessions remain unverified.`); }
    catch(error) { try { await load(); } catch {} setMessage(error instanceof Error ? error.message : 'Benchmark retrieval failed.'); onUpdated(); }
    finally { setBusy(false); }
  }
  return <section className="card benchmark-panel"><div className="section-top"><div><p className="eyebrow">MARKET BENCHMARK · KITE</p><h2>NIFTY 50 history</h2><p>Save index history to compare each stock with the market over matching daily bars.</p></div><span className="history-count">{run ? run.status.replace(/_/g,' ') : 'Not retrieved'}</span></div><details className="benchmark-help"><summary>How does this comparison work?</summary><p>Relative strength is the stock’s return minus the NIFTY 50 return over the same 20 bars. A positive number means the stock outperformed during that period. This is not a forecast. Missing dates, data quality and corporate actions can affect the result. Shared missing sessions cannot be detected without a verified calendar.</p></details><form className="history-retrieve" onSubmit={refresh}><div><label htmlFor="benchmark-from">From date</label><input id="benchmark-from" type="date" value={from} onChange={event => setFrom(event.target.value)} required/></div><div><label htmlFor="benchmark-to">To date</label><input id="benchmark-to" type="date" max={end.toISOString().slice(0,10)} value={to} onChange={event => setTo(event.target.value)} required/></div><button disabled={busy}>{busy ? 'Retrieving…' : 'Retrieve benchmark history'}</button></form><p className="data-note">{run ? `Latest retrieval: ${run.candle_count} candles · ${run.requested_from} to ${run.requested_to}${run.completed_at ? ` · ${formatTime(run.completed_at)}` : ''}. ${run.error ?? ''}` : 'No saved benchmark history yet.'} Today’s daily candle is excluded; source and calendar coverage remain unverified.</p>{message && <p role="status">{message}</p>}</section>;
}
type SavedResearchRun = {id:number; created_at:string; strategy_version:string; stock_count:number; snapshot_id:number; result:{generated_at:string; items:ResearchRow[]}};
function ResearchRunHistory({indexCode}:{indexCode:string}) {
  const [runs,setRuns] = useState<Omit<SavedResearchRun,'result'>[]>([]);
  const [selected,setSelected] = useState<SavedResearchRun | null>(null);
  const [symbol,setSymbol] = useState('');
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [version,setVersion] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const controller = new AbortController(); setRuns([]); setSelected(null);
    fetch(`/api/v1/research/runs?index_code=${encodeURIComponent(indexCode)}`,{signal:controller.signal}).then(async r => {if (!r.ok) throw new Error(); return r.json();}).then(data => setRuns(data.items)).catch(error => {if (error.name !== 'AbortError') setMessage('Saved reviews unavailable. Check the backend and database migration.');});
    return () => controller.abort();
  },[indexCode,version]);
  useEffect(() => {if (selected) dialog.current?.showModal();},[selected]);
  async function save() {
    setBusy(true); setMessage('Running and saving research review…');
    try {const r=await fetch('/api/v1/research/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index_code:indexCode})}); const data=await r.json(); if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not save review.'); setVersion(v => v+1); setMessage(`Saved review for ${data.stock_count} stocks.`);}
    catch(error) {setMessage(error instanceof Error ? error.message : 'Could not save review.');} finally {setBusy(false);}
  }
  async function open(id:number) {
    setBusy(true);
    try {const r=await fetch(`/api/v1/research/runs/${id}`); if (!r.ok) throw new Error(); const data:SavedResearchRun=await r.json(); setSymbol(data.result.items[0]?.symbol ?? ''); setSelected(data);}
    catch {setMessage('Could not load saved review.');} finally {setBusy(false);}
  }
  const stock=selected?.result.items.find(item => item.symbol===symbol);
  return <section className="card"><div className="section-intro"><div><p className="eyebrow">RESEARCH HISTORY</p><h2>Saved research reviews</h2><p>Run the current index screen again and save its results, checks and data references. Each saved review is research only.</p></div><button type="button" disabled={busy} onClick={save}>{busy?'Working…':'Run & save review'}</button></div>{message && <p role="status">{message}</p>}{runs.length ? <div className="research-run-list">{runs.map(run => <div className="research-run-item" key={run.id}><div><strong>{formatTime(run.created_at)}</strong><p>{run.stock_count} stocks · {run.strategy_version}</p></div><button type="button" className="secondary-button" disabled={busy} onClick={() => open(run.id)}>View review</button></div>)}</div> : <p>No saved reviews for this index yet.</p>}{selected && <dialog ref={dialog} className="history-modal" aria-labelledby="saved-review-title" onClose={() => setSelected(null)} onClick={event => {if(event.target === event.currentTarget) event.currentTarget.close();}}><div className="history-modal-header"><div><p className="eyebrow">SAVED · RESEARCH ONLY</p><h2 id="saved-review-title">Research review</h2><p>{formatTime(selected.created_at)} · {selected.strategy_version} · index snapshot {selected.snapshot_id}</p></div><button type="button" className="history-modal-close" aria-label="Close review" onClick={() => dialog.current?.close()}>×</button></div><div className="history-modal-body"><p>Saved observations are not live prices or trading recommendations. All results and blockers reflect the time of this review.</p><label htmlFor="saved-stock">Stock</label><select id="saved-stock" value={symbol} onChange={event => setSymbol(event.target.value)}>{selected.result.items.map(item => <option key={item.isin} value={item.symbol}>{item.symbol}</option>)}</select>{stock && <><h3>{stock.symbol} · {stock.recommendation}</h3><p>{stock.status} · Checks passed: {stock.score ?? 'Unavailable'} / {stock.checks.length} · Last close: {formatRupees(stock.price)} on {stock.price_date ?? 'unavailable'}</p><p>Price history retrieval: {stock.run_id ?? 'unavailable'} · Benchmark retrieval: {stock.benchmark_run_id ?? 'unavailable'}</p><ul className="review-list">{stock.checks.map(check => <li key={check.name}>{check.name}: {check.passed ? 'Met' : 'Not met'}{check.values && ` · ${criterionValues(check.values)}`}</li>)}</ul><h3>Validation blockers</h3><ul className="review-list">{stock.validation_blockers?.map(blocker => <li key={blocker}>{blocker}</li>)}</ul><p>{stock.reason}</p></>}</div><div className="history-modal-footer"><button type="button" onClick={() => dialog.current?.close()}>Close review</button></div></dialog>}</section>;
}

function ResearchPreview() {
  const [indexCode, setIndexCode] = useState(() => { const code = new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('index'); return indices.some(index => index.code === code) ? code! : 'nifty50'; });
  const [rows, setRows] = useState<ResearchRow[]>([]);
  const [selected, setSelected] = useState<ResearchRow | null>(null);
  const [benchmarkVersion, setBenchmarkVersion] = useState(0);
  const [stockSearch, setStockSearch] = useState('');
  const [message, setMessage] = useState('Loading research preview…');
  type ResearchSort = 'symbol' | 'status' | 'score' | 'price' | 'price_date' | 'recommendation' | 'evidence' | 'relative_return';
  const [sort, setSort] = useState<ResearchSort>('symbol');
  const [ascending, setAscending] = useState(true);
  useEffect(() => {
    const controller = new AbortController(); setRows([]); setMessage('Loading research preview…'); setSelected(null);
    fetch(`/api/v1/research/index-preview?index_code=${encodeURIComponent(indexCode)}`, {signal: controller.signal}).then(async response => { if (!response.ok) throw new Error(); return response.json(); }).then(data => { if (!controller.signal.aborted) { setRows(data.items); setMessage(data.snapshot_available ? '' : 'Import this index snapshot under Market indices first.'); } }).catch(error => { if (error.name !== 'AbortError') setMessage('Research preview unavailable. Check that the backend is running and up to date.'); });
    return () => controller.abort();
  }, [indexCode, benchmarkVersion]);
  function sortValue(row: ResearchRow, key: ResearchSort): string | number | null { return key === 'evidence' ? row.score : row[key] ?? null; }
  const sorted = rows.filter(row => `${row.symbol} ${row.name ?? ''} ${row.isin}`.toLowerCase().includes(stockSearch.trim().toLowerCase())).sort((a,b) => { const x = sortValue(a,sort), y = sortValue(b,sort); if (x == null) return y == null ? 0 : 1; if (y == null) return -1; const result = typeof x === 'number' && typeof y === 'number' ? x-y : String(x).localeCompare(String(y)); return result * (ascending ? 1 : -1) || a.symbol.localeCompare(b.symbol); });
  const columns: [ResearchSort, string][] = [['symbol','Stock'],['status','Technical checks'],['score','Checks passed'],['price','Last close'],['price_date','Price date'],['relative_return','vs NIFTY 50'],['recommendation','Decision'],['evidence','Evidence']];
  const checked = rows.filter(row => row.score !== null).length;
  const passed = rows.filter(row => row.status === 'TECHNICAL CHECKS MET').length;
  return <div className="research-page"><section className="card research-hero"><div className="research-hero-top"><div><p className="eyebrow">INDEX SCREEN · EXPERIMENTAL</p><h2>Swing breakout research</h2><p>Explore technical conditions across your selected index.</p></div><span className="research-preview-label">RESEARCH PREVIEW</span></div><div className="research-stats"><div><span>STOCKS IN INDEX</span><strong>{rows.length}</strong></div><div><span>STOCKS CHECKED</span><strong>{checked}</strong></div><div><span>ALL CHECKS MET</span><strong>{passed}</strong></div></div><div className="history-notice"><span aria-hidden="true">!</span><p>Research only: corporate actions, identity, trading sessions and price freshness are unverified. Market, sector and liquidity checks are unavailable. Decisions remain NO TRADE; last close is not a live price.</p></div><div className="research-controls"><label htmlFor="research-index">Selected index</label><select id="research-index" value={indexCode} onChange={event => setIndexCode(event.target.value)}>{indices.map(index => <option key={index.code} value={index.code}>{index.name}</option>)}</select><span>Current constituents · daily candles</span></div><p className="research-helper">The four technical checks are not the planned 100-point score. Current membership is not historical membership; trade levels are unavailable until validation.</p>{message && <p role="status">{message}</p>}</section><BenchmarkPanel onUpdated={() => setBenchmarkVersion(value => value + 1)}/><ResearchRunHistory indexCode={indexCode}/><section className="card research-results"><div className="research-results-heading"><div><p className="eyebrow">SCREENER RESULTS</p><h2>Technical review</h2><p>Open a stock to inspect its criteria. NIFTY 50 comparison shows the 20-bar return difference in percentage points.</p></div><span className="history-count">{rows.length} stocks</span></div><div className="instrument-filters"><label htmlFor="research-search">Find a stock</label><input id="research-search" placeholder="Symbol, name or ISIN" value={stockSearch} onChange={event => setStockSearch(event.target.value)}/><span>{sorted.length} shown</span></div><div className="table-wrap"><table><thead><tr>{columns.map(([key,label]) => <th key={key} aria-sort={sort === key ? (ascending ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (sort === key) setAscending(!ascending); else { setSort(key); setAscending(true); } }}>{label} {sort === key ? (ascending ? '↑' : '↓') : '↕'}</button><ColumnHelp label={label} description={researchColumnHelp[key]}/></th>)}</tr></thead><tbody>{sorted.map(row => <tr key={row.isin}><td><a href={`#stock-research?index=${encodeURIComponent(indexCode)}&symbol=${encodeURIComponent(row.symbol)}`}><strong>{row.symbol}</strong></a><small className="research-isin">{row.isin}</small></td><td><span className={`research-status ${row.status === 'TECHNICAL CHECKS MET' ? 'research-status-met' : ''}`}>{row.status === 'TECHNICAL CHECKS MET' ? 'Technical setup identified' : row.status.replace(/_/g, ' ')}</span></td><td>{row.score === null ? '—' : `${row.score} / ${row.checks.length}`}</td><td>{formatRupees(row.price)}</td><td>{row.price_date ?? '—'}</td><td>{row.relative_return != null ? <><strong>{row.relative_return >= 0 ? '+' : ''}{(row.relative_return * 100).toFixed(2)} pp</strong><small className="research-validation">{row.benchmark_lookback ?? 20} bars · unverified</small></> : <><span>Unavailable</span><small className="research-validation">{(row.benchmark_status ?? 'unavailable').replace(/_/g, ' ')}</small></>}</td><td><span className={`research-decision ${decisionClass(row.recommendation)}`}>{row.recommendation}</span><small className="research-validation">Trade validation pending</small></td><td><div className="research-evidence"><button className="research-details-button" onClick={() => setSelected(row)} aria-label={`View research details for ${row.symbol}`}>Details <span aria-hidden="true">↗</span></button></div></td></tr>)}</tbody></table></div>{!message && !rows.length && <p>No stocks are available for this index.</p>}{rows.length > 0 && sorted.length === 0 && <p>No stocks match your search.</p>}</section>{selected && <ResearchDetailsModal row={selected} indexCode={indexCode} onClose={() => setSelected(null)}/>}</div>;
}

type Page = 'dashboard' | 'universe' | 'instruments' | 'portfolio' | 'history' | 'research' | 'stock-research' | 'reference' | 'settings';
const pages: { id: Page; label: string; icon: string; description: string }[] = [
  { id: 'dashboard', label: 'Overview', icon: '◫', description: 'A clear view of your research workspace.' },
  { id: 'universe', label: 'Market indices', icon: '◉', description: 'Explore index constituents and snapshots.' },
  { id: 'instruments', label: 'Instruments', icon: '▤', description: 'Browse the latest Kite instrument master.' },
  { id: 'portfolio', label: 'Portfolio', icon: '▣', description: 'Your holdings and positions, in one place.' },
  { id: 'history', label: 'Historical data', icon: '◷', description: 'Review daily price coverage and data quality.' },
  { id: 'research', label: 'Research screen', icon: '⌁', description: 'Explore experimental index-based technical checks.' },
  { id: 'stock-research', label: 'Stock research', icon: '⌁', description: 'Explore a stock’s saved daily price history.' },
  { id: 'reference', label: 'Security & actions', icon: '◇', description: 'Review identity, symbol changes and corporate actions.' },
  { id: 'settings', label: 'Settings', icon: '⚙', description: 'Manage your connection and trading capital.' },
];
function currentPage(): Page {
  const value = window.location.hash.slice(1).split('?')[0] as Page;
  return pages.some(page => page.id === value) ? value : 'dashboard';
}
function formatTime(value: string | null) {
  return value ? `${new Date(value).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' })} IST` : 'Not available';
}
function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') === 'dark' ? 'dark' : 'light');
  const [page, setPage] = useState<Page>(currentPage);
  const [indexTab, setIndexTab] = useState('nifty50');
  const [capital, setCapital] = useState('');
  const [capitalMessage, setCapitalMessage] = useState('');
  const [kiteStatus, setKiteStatus] = useState('Checking connection…');
  const [kiteConnected, setKiteConnected] = useState(false);
  const [portfolio, setPortfolio] = useState<{ holdings: PortfolioRow[]; positions: PortfolioRow[]; retrieved_at: string; summary: PortfolioSummary } | null>(null);
  const [portfolioMessage, setPortfolioMessage] = useState('');
  const [funds, setFunds] = useState<FundsSnapshot | null>(null);
  const [fundsMessage, setFundsMessage] = useState('');
  const [fundsBusy, setFundsBusy] = useState(false);
  const [quoteReview, setQuoteReview] = useState<Record<string, DetailedQuote> | null>(null);
  const [orderReview, setOrderReview] = useState<OrderReview[] | null>(null);
  const [gttReview, setGttReview] = useState<GttReview[] | null>(null);
  const [reviewStatus, setReviewStatus] = useState('');
  const [checksBusy, setChecksBusy] = useState(false);
  const [instrumentMessage, setInstrumentMessage] = useState('Checking instrument data…');
  const [instrumentCount, setInstrumentCount] = useState<number | null>(null);
  const [instrumentTime, setInstrumentTime] = useState<string | null>(null);
  const [universeStatus, setUniverseStatus] = useState('Checking universe…');
  const [indexCoverage, setIndexCoverage] = useState<number | null>(null);
  const [databaseStatus, setDatabaseStatus] = useState('Checking…');
  const [historyCount, setHistoryCount] = useState<number | null>(null);
  const [researchStatus, setResearchStatus] = useState<{as_of: string; checks: {portfolio: {snapshot_status: string; reasons: string[]; position_comparisons?: {symbol: string | null; exchange: string | null; match: string}[]}}} | null>(null);
  const [syncBusy, setSyncBusy] = useState(false);
  useEffect(() => { const onHash = () => setPage(currentPage()); window.addEventListener('hashchange', onHash); return () => window.removeEventListener('hashchange', onHash); }, []);
  async function instrumentStatus() {
    try {
      const response = await fetch('/api/v1/instruments/status'); if (!response.ok) throw new Error();
      const data = await response.json(); setInstrumentCount(data.snapshot_id == null ? null : data.count); setInstrumentTime(data.retrieved_at);
      setInstrumentMessage(data.retrieved_at ? `Last synced ${formatTime(data.retrieved_at)}` : 'No instrument snapshot yet.');
    } catch { setInstrumentCount(null); setInstrumentTime(null); setInstrumentMessage('Instrument database unavailable.'); }
  }
  async function refreshOverview() {
    try { const response = await fetch('/api/v1/research/readiness'); if (!response.ok) throw new Error(); setResearchStatus(await response.json()); } catch { setResearchStatus(null); }
    try { const response = await fetch('/api/v1/universe/indices'); if (!response.ok) throw new Error(); const data = await response.json(); const available = data.indices.filter((item: { snapshot: unknown }) => item.snapshot); setIndexCoverage(available.length); setUniverseStatus(`${available.length} of ${data.indices.length} index snapshots available`); }
    catch { setIndexCoverage(null); setUniverseStatus('Index data unavailable.'); }
    try { const response = await fetch('/api/v1/history/daily/summary'); if (!response.ok) throw new Error(); const data = await response.json(); setHistoryCount(data.completed_stock_count); } catch { setHistoryCount(null); }
    try { const response = await fetch('/health/ready'); setDatabaseStatus(response.ok ? 'Available' : 'Unavailable'); } catch { setDatabaseStatus('Unavailable'); }
  }
  useEffect(() => { void instrumentStatus(); void refreshOverview(); }, [page]);
  async function syncInstruments() {
    setSyncBusy(true); setInstrumentMessage('Syncing the Kite instrument master…');
    try { const response = await fetch('/api/v1/instruments/sync', { method: 'POST' }); if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite before syncing.' : 'Sync failed. Check Kite, database and migrations.'); await instrumentStatus(); }
    catch (error) { setInstrumentMessage(error instanceof Error ? error.message : 'Sync failed.'); } finally { setSyncBusy(false); }
  }
  const [portfolioBusy, setPortfolioBusy] = useState(false);
  useEffect(() => {
    fetch('/api/v1/portfolio/latest').then(async response => {
      if (!response.ok) throw new Error();
      const data = await response.json(); setPortfolio(data.snapshot);
    }).catch(() => setPortfolioMessage('Saved portfolio unavailable. Check the database and migrations.'));
  }, []);
  useEffect(() => { fetch('/api/v1/funds/latest').then(async response => { if (!response.ok) throw new Error(); const data = await response.json(); setFunds(data.snapshot); }).catch(() => setFundsMessage('Saved funds are unavailable. Check the backend and migrations.')); }, []);
  async function refreshFunds() {
    setFundsBusy(true); setFundsMessage('Refreshing equity funds from Kite…');
    try { const response = await fetch('/api/v1/funds/refresh', { method: 'POST' }); if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite in Settings.' : 'Funds refresh failed. The saved snapshot is unchanged.'); const data = await response.json(); setFunds(data.snapshot); setFundsMessage('Equity funds snapshot saved.'); }
    catch (error) { setFundsMessage(error instanceof Error ? error.message : 'Funds refresh failed.'); } finally { setFundsBusy(false); }
  }
  async function checkHoldingPrices() {
    const keys = [...new Set((portfolio?.holdings ?? []).filter(row => (row.exchange === 'NSE' || row.exchange === 'BSE') && row.tradingsymbol).map(row => `${row.exchange}:${row.tradingsymbol}`))];
    if (!keys.length) { setReviewStatus('No saved holdings are available to check.'); return; }
    setChecksBusy(true); setQuoteReview(null); setReviewStatus('Checking last-trade timestamps…');
    try {
      const quotes: Record<string, DetailedQuote> = {};
      for (let start = 0; start < keys.length; start += 100) {
        const response = await fetch('/api/v1/integrations/kite/quotes/detailed', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({instruments: keys.slice(start, start + 100)})});
        if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite in Settings.' : 'Price timestamp check failed.');
        Object.assign(quotes, (await response.json()).quotes);
      }
      setQuoteReview(quotes); setReviewStatus('Price timestamp check completed; results are not saved.');
    } catch (error) { setReviewStatus(error instanceof Error ? error.message : 'Price timestamp check failed.'); }
    finally { setChecksBusy(false); }
  }
  async function checkOrders() {
    setChecksBusy(true); setOrderReview(null); setReviewStatus('Checking order book…');
    try { const response = await fetch('/api/v1/integrations/kite/orders/review'); if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite in Settings.' : 'Order review failed.'); const data = await response.json(); setOrderReview(data.orders); setReviewStatus(`Order book checked ${formatTime(data.retrieved_at)}; results are not saved.`); }
    catch (error) { setReviewStatus(error instanceof Error ? error.message : 'Order review failed.'); }
    finally { setChecksBusy(false); }
  }
  async function checkGtt() {
    setChecksBusy(true); setGttReview(null); setReviewStatus('Checking GTT triggers…');
    try { const response = await fetch('/api/v1/integrations/kite/gtt/review'); if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite in Settings.' : 'GTT review failed.'); const data = await response.json(); setGttReview(data.triggers); setReviewStatus(`GTT triggers checked ${formatTime(data.retrieved_at)}; results are not saved.`); }
    catch (error) { setReviewStatus(error instanceof Error ? error.message : 'GTT review failed.'); }
    finally { setChecksBusy(false); }
  }
  async function refreshPortfolio() {
    setPortfolioBusy(true); setQuoteReview(null); setPortfolioMessage('Refreshing portfolio from Kite…');
    try { const response = await fetch('/api/v1/portfolio/refresh', { method: 'POST' }); if (!response.ok) throw new Error(response.status === 401 ? 'Kite session is missing or expired. Reconnect Kite in Settings.' : 'Refresh failed. The saved snapshot is unchanged.'); const data = await response.json(); setPortfolio(data.snapshot); setPortfolioMessage('Portfolio refreshed and saved.'); }
    catch (error) { setPortfolioMessage(error instanceof Error ? error.message : 'Refresh failed. The saved snapshot is unchanged.'); } finally { setPortfolioBusy(false); }
  }
  async function refreshKite() {
    try { const response = await fetch('/api/v1/integrations/kite/status'); if (!response.ok) throw new Error(); const data = await response.json(); setKiteConnected(data.session === 'connected_unverified'); setKiteStatus(!data.configured ? 'Add Kite credentials to .env and restart the backend.' : data.session === 'connected_unverified' ? 'Session saved; validity not yet verified.' : 'Not connected.'); }
    catch { setKiteConnected(false); setKiteStatus('Connection status unavailable.'); }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search); const token = params.get('request_token'); const state = params.get('state');
    if (window.location.pathname === '/kite/callback') {
      window.history.replaceState({}, '', '/#settings'); setPage('settings');
      if (!token || !state || params.get('status') !== 'success') { setKiteStatus('Kite login was cancelled or incomplete.'); return; }
      setKiteStatus('Completing Kite connection…');
      fetch('/api/v1/integrations/kite/callback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state, request_token: token }) }).then(response => { if (!response.ok) throw new Error(); return refreshKite(); }).catch(() => setKiteStatus('Kite connection failed or expired. Please try again.'));
    } else { void refreshKite(); }
  }, []);
  async function connectKite() { try { const response = await fetch('/api/v1/integrations/kite/connect', { method: 'POST' }); if (!response.ok) throw new Error(); const data = await response.json(); window.location.assign(data.login_url); } catch { setKiteStatus('Could not start Kite login. Check credentials and encryption key in .env.'); } }
  async function disconnectKite() { try { const response = await fetch('/api/v1/integrations/kite/disconnect', { method: 'POST' }); if (!response.ok) throw new Error(); await refreshKite(); } catch { setKiteStatus('Could not clear local session.'); } }
  useEffect(() => { fetch('/api/v1/settings/capital').then(async response => { if (!response.ok) throw new Error(); const data = await response.json(); setCapital(data.trading_capital ?? ''); }).catch(() => setCapitalMessage('Could not load trading capital. Check the database and migrations.')); }, []);
  async function saveCapital(event: React.FormEvent) {
    event.preventDefault(); setCapitalMessage('');
    try { const response = await fetch('/api/v1/settings/capital', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ trading_capital: capital }) }); if (!response.ok) throw new Error(response.status === 422 ? 'Enter a positive amount with at most two decimal places.' : 'Could not save. Check the database and migrations.'); const data = await response.json(); setCapital(data.trading_capital); setCapitalMessage('Trading capital saved.'); }
    catch (error) { setCapitalMessage(error instanceof Error ? error.message : 'Could not save.'); }
  }
  function toggleTheme() { const next = theme === 'light' ? 'dark' : 'light'; setTheme(next); localStorage.setItem('theme', next); }
  const active = pages.find(item => item.id === page)!;
  return <div className="app-shell" data-theme={theme}>
    <aside className="sidebar"><a className="brand" href="#dashboard"><span className="brand-mark">◈</span><span><strong>Market Lens</strong><small>INDIA EQUITY RESEARCH</small></span></a><div className="nav-label">WORKSPACE</div><nav aria-label="Main navigation">{pages.filter(item => item.id !== 'stock-research').map(item => <a href={`#${item.id}`} key={item.id} className={`nav-link ${page === item.id || (page === 'stock-research' && item.id === 'research') ? 'active' : ''}`} aria-current={page === item.id || (page === 'stock-research' && item.id === 'research') ? 'page' : undefined}><span className="nav-icon" aria-hidden="true">{item.icon}</span>{item.label}</a>)}</nav><div className="sidebar-bottom"><span className="sidebar-badge">LOCAL WORKSPACE</span><p>Research with clarity.<br/>Execute on your terms.</p></div></aside>
    <div className="main-area"><header className="topbar"><span>YOUR RESEARCH WORKSPACE</span><div className="top-actions"><span className="readonly-pill"><span className="status-dot"/> Recommendation only</span><button className="theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`} title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}>{theme === 'light' ? '☾' : '☀'}</button></div></header>
      <main className="content"><div className="page-heading"><div><p className="eyebrow">{page === 'dashboard' ? 'WORKSPACE OVERVIEW' : 'RESEARCH WORKSPACE'}</p><h1>{active.label === 'Overview' ? 'Good to see you.' : active.label}</h1><p>{active.description}</p></div>{page === 'dashboard' && <span className="heading-tag">NSE <span> / </span> BSE</span>}</div>
      {page === 'dashboard' && <><div className="summary-grid"><a className="metric-card" href="#settings"><span className="metric-icon">◈</span><span className="metric-label">KITE CONNECTION</span><strong>{kiteConnected ? 'Session saved' : kiteStatus === 'Not connected.' ? 'Not connected' : 'Unavailable'}</strong><span className="metric-detail">{kiteStatus}</span></a><a className="metric-card" href="#universe"><span className="metric-icon blue">◉</span><span className="metric-label">MARKET INDICES</span><strong>{indexCoverage === null ? 'Unavailable' : `${indexCoverage} indices available`}</strong><span className="metric-detail">{universeStatus}</span></a><a className="metric-card" href="#instruments"><span className="metric-icon violet">▤</span><span className="metric-label">INSTRUMENT MASTER</span><strong>{instrumentCount === null ? 'Unavailable' : `${instrumentCount.toLocaleString('en-IN')} listings`}</strong><span className="metric-detail">{instrumentTime ? `Synced ${formatTime(instrumentTime)}` : instrumentMessage}</span></a><a className="metric-card portfolio-metric" href="#portfolio"><span className="metric-icon amber">₹</span><span className="metric-label">HOLDINGS VALUE</span><strong>{portfolio?.summary?.current_value != null ? formatRupees(portfolio.summary.current_value) : 'Unavailable'}</strong><div className="portfolio-metric-lines"><span>Invested <b>{formatRupees(portfolio?.summary?.invested ?? null)}</b></span><span>Unrealised P&amp;L <b>{portfolio?.summary?.profit_loss != null ? `${formatRupees(portfolio.summary.profit_loss)}${portfolio.summary.profit_loss_percent != null ? ` (${portfolio.summary.profit_loss_percent}%)` : ''}` : 'Unavailable'}</b></span><span>Day change* <b>{formatRupees(portfolio?.summary?.day_change ?? null)}</b></span></div><span className="metric-detail">{portfolio ? `Holdings only · ${formatTime(portfolio.retrieved_at)}` : 'No saved snapshot'}</span>{!!portfolio?.summary?.warnings?.length}</a></div>
        <div className="dashboard-grid"><section className="card status-panel"><div className="section-top"><div><p className="eyebrow">SYSTEM HEALTH</p><h2>Data &amp; connections</h2></div><span className="subtle-tag">CURRENT STATUS</span></div><div className="status-row"><div><strong>Kite Connect</strong><p>Broker connection and portfolio access</p></div><span className={`status-badge ${kiteConnected ? 'soft-green' : ''}`}>{kiteConnected ? <><span className="status-dot"/>Session saved · unverified</> : kiteStatus === 'Not connected.' ? 'Not connected' : 'Unavailable'}</span></div><div className="status-row"><div><strong>PostgreSQL</strong><p>Primary data storage</p></div><span className={`status-badge ${databaseStatus === 'Available' ? 'soft-green' : ''}`}>{databaseStatus === 'Available' && <span className="status-dot"/>}{databaseStatus}</span></div><div className="status-row"><div><strong>Portfolio snapshot</strong><p>{portfolio ? `Retrieved ${formatTime(portfolio.retrieved_at)}` : "No saved portfolio snapshot yet."}</p></div><span className={`status-badge ${portfolio ? "soft-green" : ""}`}>{portfolio ? <><span className="status-dot"/>Available</> : "Not available"}</span></div><div className="status-row"><div><strong>Historical prices</strong><p>Current index constituents · latest daily retrievals · unverified</p></div><span className={`status-badge ${historyCount !== null && historyCount > 0 ? 'soft-amber' : ''}`}>{historyCount !== null && historyCount > 0 && <span className="status-dot amber-dot"/>}{historyCount === null ? "Unavailable" : `${historyCount} stocks · unverified`}</span></div><div className="status-row"><div><strong>Market analysis</strong><p>Signals, scoring and recommendations</p></div><span className="status-badge">Not available</span></div></section>
        <section className="card quick-panel"><p className="eyebrow">GET STARTED</p><h2>Your workspace</h2><p className="section-copy">Everything you need to keep your research data organized.</p><a className="quick-link" href="#universe"><span className="quick-icon">◉</span><span><strong>Explore market indices</strong><small>View your current universe</small></span><span className="chevron">›</span></a><a className="quick-link" href="#instruments"><span className="quick-icon">▤</span><span><strong>Browse instruments</strong><small>Search NSE and BSE listings</small></span><span className="chevron">›</span></a><a className="quick-link" href="#portfolio"><span className="quick-icon">▣</span><span><strong>View portfolio</strong><small>Review holdings and positions</small></span><span className="chevron">›</span></a></section></div><section className="card research-readiness"><div className="section-top"><div><p className="eyebrow">RECOMMENDATION READINESS</p><h2>Checks before recommendations</h2></div><span className="status-badge soft-amber">Not ready</span></div><p>Historical identity, corporate-action adjustments, session coverage and current prices are unverified. Liquidity, market and sector checks, backtesting and paper trading are pending.</p>{researchStatus ? <><p><strong>Portfolio snapshot: {researchStatus.checks.portfolio.snapshot_status.replace(/_/g, ' ')}</strong> · checked {formatTime(researchStatus.as_of)}</p><ul>{researchStatus.checks.portfolio.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>{!!researchStatus.checks.portfolio.position_comparisons?.length && <details><summary>Possible holding and position overlaps</summary><p className="data-note">Matching exchange and symbol is provisional; quantities have not been combined.</p><ul>{researchStatus.checks.portfolio.position_comparisons.map((item, index) => <li key={index}>{item.exchange ?? 'Unknown exchange'} · {item.symbol ?? 'Unknown symbol'}: {item.match.replace(/_/g, ' ')}</li>)}</ul></details>}</> : <p>Portfolio readiness unavailable. Check that the backend is running and up to date.</p>}</section><div className="info-banner"><span className="info-icon">i</span><div><strong>Built for thoughtful decisions</strong><p>Market analysis is still in development. Portfolio data is read-only and no orders can be placed.</p></div></div></>}
      {page === 'universe' && <><div className="index-navigation" aria-label="Market index selection">{indices.map(item => <button key={item.code} className={item.code === indexTab ? 'index-tab index-active' : 'index-tab'} aria-pressed={item.code === indexTab} onClick={() => setIndexTab(item.code)}>{item.name}</button>)}</div><NiftyUniverse key={indexTab} indexCode={indexTab} indexName={indices.find(item => item.code === indexTab)!.name} sourceUrl={`https://nsearchives.nseindia.com/content/indices/${indices.find(item => item.code === indexTab)!.file}`} /></>}
      {page === 'instruments' && <><section className="card section-intro"><div><p className="eyebrow">DATA SOURCE · KITE CONNECT</p><h2>Instrument master</h2><p>{instrumentMessage} NSE/BSE listings classified as EQ by Kite; stock eligibility and index membership are not yet verified.</p></div><button onClick={syncInstruments} disabled={syncBusy}>{syncBusy ? 'Syncing…' : 'Sync instruments'}</button></section><InstrumentListings key={instrumentMessage}/></>}
      {page === 'portfolio' && <><section className="card section-intro"><div><p className="eyebrow">ZERODHA · READ ONLY</p><h2>Portfolio snapshot</h2><p>Your latest saved holdings and net cash-equity positions.</p></div><button onClick={refreshPortfolio} disabled={portfolioBusy}>{portfolioBusy ? "Refreshing…" : "Refresh portfolio"}</button></section><section className="card"><div className="section-intro"><div><p className="eyebrow">KITE · MANUALLY REFRESHED</p><h2>Equity funds</h2><p>{funds ? `Saved ${formatTime(funds.retrieved_at)} · equity segment ${funds.enabled ? 'enabled' : 'disabled'}` : 'No saved funds snapshot yet.'}</p></div><button onClick={refreshFunds} disabled={fundsBusy}>{fundsBusy ? 'Refreshing…' : 'Refresh equity funds'}</button></div>{funds && <div className="funds-grid"><div><span>Broker net</span><strong>{formatRupees(funds.net)}</strong></div><div><span>Raw cash</span><strong>{formatRupees(funds.cash)}</strong></div><div><span>Available balance</span><strong>{formatRupees(funds.live_balance)}</strong></div><div><span>Collateral</span><strong>{formatRupees(funds.collateral)}</strong></div></div>}<p className="data-note">Broker-reported figures can include margin or collateral. They are not yet verified as cash-only buying power or used for position sizing.</p>{fundsMessage && <p role="status">{fundsMessage}</p>}</section><section className="card"><p className="eyebrow">READ-ONLY CHECKS</p><h2>Price and order review</h2><p>Check the last-trade timestamps of saved holdings and review orders and GTT triggers that may require attention. These checks do not update portfolio prices or calculate available buying power.</p><div className="button-row"><button onClick={checkHoldingPrices} disabled={checksBusy || !portfolio?.holdings.length}>Check holding prices</button><button className="secondary-button" onClick={checkOrders} disabled={checksBusy}>Check pending orders</button><button className="secondary-button" onClick={checkGtt} disabled={checksBusy}>Check GTT triggers</button></div>{reviewStatus && <p role="status">{reviewStatus}</p>}{quoteReview && <details open><summary>Holding price timestamps ({Object.keys(quoteReview).length})</summary><p className="data-note">Timestamp shown as returned by Kite. Without a timezone offset, freshness remains unverified; a recent trade is not a guarantee of an executable price.</p><ul className="review-list">{Object.entries(quoteReview).map(([key, quote]) => <li key={key}><strong>{key}</strong> · {formatRupees(quote.last_price)} · last trade {quote.last_trade_time ?? 'unavailable'} · {quote.freshness.replace(/_/g, ' ')}</li>)}</ul></details>}{orderReview && <details open><summary>Orders requiring review ({orderReview.length})</summary><p className="data-note">Includes orders in nonterminal or unknown states. Funds may already reflect blocked amounts; no amounts are deducted here. GTT triggers are checked separately.</p><ul className="review-list">{orderReview.map((order, index) => <li key={index}><strong>{order.exchange ?? 'Unknown'}:{order.tradingsymbol ?? 'Unknown'}</strong> · {order.transaction_type ?? 'Unknown side'} · {order.status ?? 'Unknown status'} · pending {order.pending_quantity ?? 'unknown'}</li>)}</ul></details>}{gttReview && <details open><summary>GTT triggers requiring review ({gttReview.length})</summary><p className="data-note">Active, triggered, disabled and unknown states are shown. Triggers may overlap with the order book; no commitment is deducted. Verify details in Kite.</p><ul className="review-list">{gttReview.map((trigger, index) => <li key={index}><strong>{trigger.exchange ?? 'Unknown'}:{trigger.tradingsymbol ?? 'Unknown'}</strong> · {trigger.status ?? 'Unknown status'} · {trigger.type ?? 'Unknown type'} · {trigger.legs.length ? trigger.legs.map(leg => `${leg.transaction_type ?? 'unknown side'} ${leg.quantity ?? 'unknown quantity'} (${leg.product ?? 'unknown product'})`).join(' / ') : 'order details unavailable'}{!trigger.details_complete && ' · incomplete details'}</li>)}</ul></details>}</section>{portfolioMessage && <p role="status">{portfolioMessage}</p>}{portfolio ? <><p className="data-note">Retrieved {formatTime(portfolio.retrieved_at)}. Saved snapshot: prices can become stale. Holdings and positions can overlap and are not aggregated.</p>{portfolio.summary?.warnings?.length > 0 && <div className="info-banner"><span className="info-icon">i</span><div><strong>Holdings summary notes</strong>{portfolio.summary.warnings.map(warning => <p key={warning}>{warning}</p>)}</div></div>}<PortfolioTable title="Holdings" rows={portfolio.holdings}/><PortfolioTable title="Cash equity positions (net)" rows={portfolio.positions}/></> : <section className="card empty-state"><span className="empty-icon">▣</span><h2>Your portfolio, when you need it.</h2><p>Refresh from Kite once to save a read-only snapshot here.</p></section>}</>}
      {page === 'history' && <HistoricalData />}
      {page === 'research' && <ResearchPreview />}
      {page === 'stock-research' && <StockResearch indexCode={new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('index') ?? 'nifty50'} symbol={new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('symbol') ?? ''} theme={theme}/>}
      {page === 'reference' && <ReferenceData />}
      {page === 'settings' && <div className="settings-grid"><section className="card"><p className="eyebrow">BROKER CONNECTION</p><h2>Kite Connect</h2><p>{kiteStatus}</p><div className="button-row"><button onClick={connectKite}>Connect Kite</button><button className="secondary-button" onClick={disconnectKite}>Clear local session</button></div><p className="data-note">Clearing the local session does not revoke it at Zerodha.</p></section><section className="card"><p className="eyebrow">CAPITAL CONFIGURATION</p><h2>Trading capital</h2><p>Set the amount available for your research and future risk calculations.</p><form className="capital-form" onSubmit={saveCapital}><label htmlFor="capital">Amount (₹)</label><input id="capital" type="number" min="0.01" step="0.01" value={capital} onChange={event => setCapital(event.target.value)} required /><button type="submit">Save capital</button></form>{capitalMessage && <p role="status">{capitalMessage}</p>}</section></div>}
      <footer className="footer"><span>MARKET LENS <span className="footer-dot">·</span> PERSONAL RESEARCH</span><span>Data shown as available from connected sources</span></footer></main></div></div>;
}
createRoot(document.getElementById('root')!).render(<App />);
