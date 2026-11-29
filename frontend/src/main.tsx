import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') === 'dark' ? 'dark' : 'light');
  const [password, setPassword] = useState('');
  const [signedIn, setSignedIn] = useState(false);
  const [message, setMessage] = useState('');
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
    {!signedIn ? <section className="card login"><h2>Sign in</h2><p>Enter the local application password configured in your environment.</p><form onSubmit={login}><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={event => setPassword(event.target.value)} required /><button type="submit">Sign in</button></form>{message && <p role="alert">{message}</p>}</section> : <><section className="notice"><strong>Foundation in development</strong><p>Market data, portfolio analysis and recommendations are not connected yet. No orders can be placed.</p></section><div className="grid"><section className="card"><h2>Market overview</h2><p>Market data unavailable</p></section><section className="card"><h2>Portfolio</h2><p>Zerodha connection not configured</p></section><section className="card"><h2>Trading capital</h2><p>Configuration is being developed. No capital has been assumed.</p></section><section className="card"><h2>Research and backtesting</h2><p>Historical data and analysis are not available yet.</p></section></div></>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
