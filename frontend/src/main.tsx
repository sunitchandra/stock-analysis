import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') === 'dark' ? 'dark' : 'light');
  const [password, setPassword] = useState('');
  // Temporarily bypass the sign-in screen for local development.
  const [signedIn, setSignedIn] = useState(true);
  const [message, setMessage] = useState('');
  const [capital, setCapital] = useState('');
  const [capitalMessage, setCapitalMessage] = useState('');
  const [kiteStatus, setKiteStatus] = useState('Checking connection…');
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
    } catch { setKiteStatus('Could not start Kite login. Check credentials and backend.'); }
  }
  async function disconnectKite() {
    try {
      const response = await fetch('/api/v1/integrations/kite/disconnect', { method: 'POST' });
      if (!response.ok) throw new Error();
      await refreshKite();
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
    {!signedIn ? <section className="card login"><h2>Sign in</h2><p>Enter the local application password configured in your environment.</p><form onSubmit={login}><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={event => setPassword(event.target.value)} required /><button type="submit">Sign in</button></form>{message && <p role="alert">{message}</p>}</section> : <><section className="notice"><strong>Foundation in development</strong><p>Market data, portfolio analysis and recommendations are not connected yet. No orders can be placed.</p></section><div className="grid"><section className="card"><h2>Market overview</h2><p>Market data unavailable</p></section><section className="card"><h2>Zerodha connection</h2><p role="status">{kiteStatus}</p><button onClick={connectKite}>Connect Kite</button> <button onClick={disconnectKite}>Clear local session</button><p>Holdings and market data are not yet synchronized.</p></section><section className="card"><h2>Trading capital</h2><p>Set the amount available for trading in rupees.</p><form onSubmit={saveCapital}><label htmlFor="capital">Amount (₹)</label><input id="capital" type="number" min="0.01" step="0.01" value={capital} onChange={event => setCapital(event.target.value)} required /><button type="submit">Save capital</button></form>{capitalMessage && <p role="status">{capitalMessage}</p>}</section><section className="card"><h2>Research and backtesting</h2><p>Historical data and analysis are not available yet.</p></section></div></>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
