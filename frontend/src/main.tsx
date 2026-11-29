import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type PortfolioRow = { tradingsymbol: string; exchange: string; quantity: number | null; average_price: number | null; last_price: number | null; pnl: number | null; t1_quantity: number | null };
type InstrumentRow = { symbol: string; name: string; exchange: string; instrument_token: number; tick_size: string; lot_size: number };
type NiftyMember = { symbol: string; name: string; industry: string; isin: string; series: string; instrument_token: number | null };
function NiftyUniverse() {
  const [data, setData] = useState<{ snapshot: { retrieved_at: string; source_url: string } | null; members: NiftyMember[] } | null>(null);
  const [message, setMessage] = useState('Loading…');
  const [sort, setSort] = useState<keyof NiftyMember>('symbol');
  const [asc, setAsc] = useState(true);
  const [busy, setBusy] = useState(false);
  async function load() {
    try { const response = await fetch('/api/v1/universe/nifty50'); if (!response.ok) throw new Error(); setData(await response.json()); setMessage(''); }
    catch { setMessage('Could not load the universe. Check the database and migrations.'); }
  }
  useEffect(() => { void load(); }, []);
  async function sync() {
    setBusy(true); setMessage('Retrieving the NSE constituent list…');
    try { const response = await fetch('/api/v1/universe/nifty50/sync', { method: 'POST' }); if (!response.ok) throw new Error(); await load(); }
    catch { setMessage('Sync failed. The NSE source or database may be unavailable; the previous snapshot is retained.'); }
    finally { setBusy(false); }
  }
  const columns: [keyof NiftyMember, string][] = [['symbol', 'Symbol'], ['name', 'Company'], ['industry', 'Industry'], ['isin', 'ISIN'], ['series', 'Series'], ['instrument_token', 'Kite token (symbol match)']];
  const rows = [...(data?.members ?? [])].sort((a, b) => { const x = a[sort], y = b[sort]; if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * (asc ? 1 : -1); });
  return <section className="card"><h2>NIFTY 50 universe</h2><p>Current list as retrieved from NSE; historical membership is not available. Kite matches use NSE symbol only and require further identity verification.</p><button onClick={sync} disabled={busy}>Sync NIFTY 50</button> {message && <p role="status">{message}</p>}{data && !data.snapshot && <p>No snapshot yet.</p>}{data?.snapshot && <><p>{rows.length} constituents; retrieved {new Date(data.snapshot.retrieved_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST. <a href={data.snapshot.source_url} target="_blank" rel="noreferrer">NSE source</a></p><div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (asc ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (key === sort) setAsc(!asc); else { setSort(key); setAsc(true); } }}>{label} {sort === key ? (asc ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.isin}>{columns.map(([key]) => <td key={key}>{row[key] ?? 'Unmatched'}</td>)}</tr>)}</tbody></table></div></>}</section>;
}
function InstrumentListings() {
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const [exchange, setExchange] = useState('');
  const [sort, setSort] = useState<keyof InstrumentRow>('symbol');
  const [direction, setDirection] = useState<'asc' | 'desc'>('asc');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: InstrumentRow[]; total: number; snapshot_id: number | null } | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const limit = 25;
  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ search, exchange, sort, direction, offset: String(offset), limit: String(limit) });
    setLoading(true); setError(''); setData(null);
    fetch(`/api/v1/instruments?${query}`, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Could not load listings. Check the backend and database.');
      return response.json();
    }).then(result => { setData(result); setLoading(false); }).catch(err => { if (err.name !== 'AbortError') { setError(err.message); setLoading(false); } });
    return () => controller.abort();
  }, [search, exchange, sort, direction, offset]);
  const columns: [keyof InstrumentRow, string][] = [['symbol', 'Symbol'], ['name', 'Name'], ['exchange', 'Exchange'], ['instrument_token', 'Instrument token'], ['tick_size', 'Tick size'], ['lot_size', 'Lot size']];
  return <section className="card"><h2>Instrument listings</h2><p>Kite EQ listings from the latest saved snapshot. Stock eligibility and index membership are not yet verified.</p><form className="instrument-filters" onSubmit={event => { event.preventDefault(); setOffset(0); setSearch(input); }}><label htmlFor="instrument-search">Search symbol or name</label><input id="instrument-search" value={input} onChange={event => setInput(event.target.value)} /><button type="submit">Search</button><label htmlFor="instrument-exchange">Exchange</label><select id="instrument-exchange" value={exchange} onChange={event => { setOffset(0); setExchange(event.target.value); }}><option value="">All exchanges</option><option value="NSE">NSE</option><option value="BSE">BSE</option></select></form>{loading && <p role="status">Loading listings…</p>}{error && <p role="alert">{error}</p>}{data && <>{data.snapshot_id === null ? <p>Sync instruments to create a snapshot.</p> : data.total === 0 ? <p>No matching listings.</p> : <><div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (direction === 'asc' ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { setOffset(0); if (sort === key) setDirection(direction === 'asc' ? 'desc' : 'asc'); else { setSort(key); setDirection('asc'); } }}>{label} {sort === key ? (direction === 'asc' ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{data.items.map(row => <tr key={`${row.exchange}-${row.symbol}`}>{columns.map(([key]) => <td key={key}>{row[key]}</td>)}</tr>)}</tbody></table></div><p>Showing {offset + 1}–{offset + data.items.length} of {data.total} listings.</p><div className="pagination"><button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button><button disabled={offset + limit >= data.total} onClick={() => setOffset(offset + limit)}>Next</button></div></>}</>}</section>;
}
function PortfolioTable({ title, rows }: { title: string; rows: PortfolioRow[] }) {
  const [sort, setSort] = useState<keyof PortfolioRow>('tradingsymbol');
  const [ascending, setAscending] = useState(true);
  const columns: [keyof PortfolioRow, string][] = [['tradingsymbol', 'Symbol'], ['exchange', 'Exchange'], ['quantity', 'Quantity'], ['t1_quantity', 'T1 quantity'], ['average_price', 'Average ₹'], ['last_price', 'Last ₹'], ['pnl', 'P&L ₹']];
  const sorted = [...rows].sort((a, b) => { const x = a[sort], y = b[sort]; if (x == null) return y == null ? 0 : 1; if (y == null) return -1; return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * (ascending ? 1 : -1); });
  return <section className="card"><h2>{title}</h2>{rows.length === 0 ? <p>No records returned.</p> : <div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (ascending ? 'ascending' : 'descending') : 'none'}><button className="sort-button" onClick={() => { if (sort === key) setAscending(!ascending); else { setSort(key); setAscending(true); } }}>{label} {sort === key ? (ascending ? '↑' : '↓') : '↕'}</button></th>)}</tr></thead><tbody>{sorted.map((row, index) => <tr key={`${row.exchange}-${row.tradingsymbol}-${index}`}>{columns.map(([key]) => <td key={key}>{row[key] ?? '—'}</td>)}</tr>)}</tbody></table></div>}</section>;
}

function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') === 'dark' ? 'dark' : 'light');
  const [password, setPassword] = useState('');
  // Temporarily bypass the sign-in screen for local development.
  const [signedIn, setSignedIn] = useState(true);
  const [message, setMessage] = useState('');
  const [capital, setCapital] = useState('');
  const [capitalMessage, setCapitalMessage] = useState('');
  const [kiteStatus, setKiteStatus] = useState('Checking connection…');
  const [portfolio, setPortfolio] = useState<{ holdings: PortfolioRow[]; positions: PortfolioRow[]; retrieved_at: string } | null>(null);
  const [portfolioMessage, setPortfolioMessage] = useState('');
  const [instrumentMessage, setInstrumentMessage] = useState('Checking instrument data…');
  const [showInstruments, setShowInstruments] = useState(false);
  async function instrumentStatus() {
    try {
      const response = await fetch('/api/v1/instruments/status');
      if (!response.ok) throw new Error();
      const data = await response.json();
      setInstrumentMessage(data.retrieved_at ? `${data.count} listings; retrieved ${new Date(data.retrieved_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST.` : 'No instrument snapshot yet.');
    } catch { setInstrumentMessage('Instrument database unavailable. Check the database and migrations.'); }
  }
  useEffect(() => { void instrumentStatus(); }, []);
  async function syncInstruments() {
    setInstrumentMessage('Syncing the Kite instrument master…');
    try {
      const response = await fetch('/api/v1/instruments/sync', { method: 'POST' });
      if (!response.ok) throw new Error(response.status === 401 ? 'Reconnect Kite before syncing.' : 'Sync failed. Check Kite, database and migrations.');
      await instrumentStatus();
    } catch (error) { setInstrumentMessage(error instanceof Error ? error.message : 'Sync failed.'); }
  }
  async function loadPortfolio() {
    setPortfolioMessage('Loading portfolio…');
    try {
      const response = await fetch('/api/v1/integrations/kite/portfolio');
      if (!response.ok) throw new Error(response.status === 401 ? 'Kite session is missing or expired. Reconnect Kite.' : 'Portfolio data is unavailable. Try again later.');
      setPortfolio(await response.json()); setPortfolioMessage('');
    } catch (error) { setPortfolio(null); setPortfolioMessage(error instanceof Error ? error.message : 'Portfolio data is unavailable.'); }
  }
  async function refreshKite() {
    try {
      const response = await fetch('/api/v1/integrations/kite/status');
      if (!response.ok) throw new Error();
      const data = await response.json();
      setKiteStatus(!data.configured ? 'Add Kite credentials to .env and restart the backend.' : data.session === 'connected_unverified' ? 'Session established; live data not yet verified.' : 'Not connected.');
    } catch { setKiteStatus('Backend connection unavailable.'); }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get('request_token'); const state = params.get('state');
    if (window.location.pathname === '/kite/callback') {
      window.history.replaceState({}, '', '/');
      if (!token || !state || params.get('status') !== 'success') { setKiteStatus('Kite login was cancelled or incomplete.'); return; }
      setKiteStatus('Completing Kite connection…');
      fetch('/api/v1/integrations/kite/callback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state, request_token: token }) }).then(response => {
        if (!response.ok) throw new Error();
        return refreshKite();
      }).catch(() => setKiteStatus('Kite connection failed or expired. Please try again.'));
    } else { void refreshKite(); }
  }, []);
  async function connectKite() {
    try {
      const response = await fetch('/api/v1/integrations/kite/connect', { method: 'POST' });
      if (!response.ok) throw new Error();
      const data = await response.json(); window.location.assign(data.login_url);
    } catch { setKiteStatus('Could not start Kite login. Check the Kite credentials and encryption key in .env, then restart the backend.'); }
  }
  async function disconnectKite() {
    try {
      const response = await fetch('/api/v1/integrations/kite/disconnect', { method: 'POST' });
      if (!response.ok) throw new Error();
      setPortfolio(null); await refreshKite();
    } catch { setKiteStatus('Could not clear local session.'); }
  }
  useEffect(() => {
    if (!signedIn) return;
    fetch('/api/v1/settings/capital').then(async response => {
      if (!response.ok) throw new Error('Could not load trading capital. Check the database and migrations.');
      const data = await response.json();
      setCapital(data.trading_capital ?? '');
    }).catch(error => setCapitalMessage(error.message));
  }, [signedIn]);
  async function saveCapital(event: React.FormEvent) {
    event.preventDefault(); setCapitalMessage('');
    try {
      const response = await fetch('/api/v1/settings/capital', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ trading_capital: capital }) });
      if (!response.ok) throw new Error(response.status === 422 ? 'Enter a positive amount with at most two decimal places.' : 'Could not save. Check the database and migrations.');
      const data = await response.json(); setCapital(data.trading_capital); setCapitalMessage('Trading capital saved.');
    } catch (error) { setCapitalMessage(error instanceof Error ? error.message : 'Could not save.'); }
  }
  async function login(event: React.FormEvent) {
    event.preventDefault();
    try {
      const response = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) });
      if (response.status === 401) throw new Error('Incorrect application password. Check APP_PASSWORD in the project .env file.');
      if (response.status === 403) throw new Error('Sign-in was blocked because the dashboard address is not permitted. Open http://localhost:5173.');
      if (!response.ok) throw new Error('The backend could not complete sign-in. Check that the API is running.');
      setPassword(''); setSignedIn(true); setMessage('');
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Connection failed.'); }
  }
  function toggleTheme() { const next = theme === 'light' ? 'dark' : 'light'; setTheme(next); localStorage.setItem('theme', next); }
  return <main data-theme={theme}><header><div><p className="eyebrow">PERSONAL RESEARCH WORKSPACE</p><h1>Indian Stock Analysis</h1></div><button className="theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`} title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}><span aria-hidden="true">{theme === 'light' ? '☾' : '☀'}</span></button></header>
    {!signedIn ? <section className="card login"><h2>Sign in</h2><p>Enter the local application password configured in your environment.</p><form onSubmit={login}><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={event => setPassword(event.target.value)} required /><button type="submit">Sign in</button></form>{message && <p role="alert">{message}</p>}</section> : <><section className="notice"><strong>Foundation in development</strong><p>Portfolio data is read-only. Market analysis and recommendations are not yet available. No orders can be placed.</p></section><div className="grid"><section className="card"><h2>Instrument master</h2><p role="status">{instrumentMessage}</p><button onClick={syncInstruments}>Sync instruments</button> <button onClick={() => setShowInstruments(!showInstruments)}>{showInstruments ? "Hide listings" : "View listings"}</button><p>NSE/BSE listings classified as EQ by Kite; stock eligibility and NIFTY 50 membership are not yet verified.</p></section><section className="card"><h2>Zerodha connection</h2><p role="status">{kiteStatus}</p><button onClick={connectKite}>Connect Kite</button> <button onClick={disconnectKite}>Clear local session</button><p><button onClick={loadPortfolio}>Load portfolio</button></p><p role="status">{portfolioMessage}</p></section><section className="card"><h2>Trading capital</h2><p>Set the amount available for trading in rupees.</p><form onSubmit={saveCapital}><label htmlFor="capital">Amount (₹)</label><input id="capital" type="number" min="0.01" step="0.01" value={capital} onChange={event => setCapital(event.target.value)} required /><button type="submit">Save capital</button></form>{capitalMessage && <p role="status">{capitalMessage}</p>}</section><section className="card"><h2>Research and backtesting</h2><p>Historical data and analysis are not available yet.</p></section></div><NiftyUniverse />{showInstruments && <InstrumentListings key={instrumentMessage} />}{portfolio && <><p>Broker snapshot retrieved {new Date(portfolio.retrieved_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST. Prices may be delayed or stale. Holdings and positions can overlap and are not aggregated.</p><PortfolioTable title="Holdings" rows={portfolio.holdings}/><PortfolioTable title="Cash equity positions (net)" rows={portfolio.positions}/></>}</>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
