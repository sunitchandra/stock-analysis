import {useEffect, useRef, useState} from 'react';
import {CandlestickSeries, ColorType, createChart, LineSeries, type IChartApi, type Time} from 'lightweight-charts';

type Candle = {date: string; open: number; high: number; low: number; close: number; volume: number; ema_20: number | null; ema_50: number | null; sma_200: number | null};
type History = {status: string; symbol: string; isin?: string; run_id?: number; source?: string; adjustment_basis?: string; candles: Candle[]};
type StockSummary = {symbol: string; name: string; industry: string; isin: string; status: string; recommendation: string; score: number | null; checks: {name: string; passed: boolean; values?: Record<string, number>}[]; price: number | null; price_date: string | null; price_age_calendar_days?: number; rsi?: number; relative_volume?: number; resistance?: number | null; benchmark_status?: string; relative_return?: number | null; benchmark_lookback?: number; benchmark_run_id?: number | null; observations?: {bars: number; average_volume_20: number | null; atr_14: number | null}; validation_blockers?: string[]; reason: string; run_id: number | null};
const ranges = [{label:'1D', days:1}, {label:'15D', days:15}, {label:'1M', months:1}, {label:'3M', months:3}, {label:'6M', months:6}, {label:'1Y', years:1}, {label:'2Y', years:2}, {label:'3Y', years:3}, {label:'5Y', years:5}];
const rupees = (value: number | null | undefined) => value == null ? '—' : new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', maximumFractionDigits:2}).format(value);
const stockHelp: Record<string, string> = {
  'Technical result': 'Whether this stock passed the four experimental technical checks. A technical setup is not a recommendation.',
  'Checks passed': 'Number of the four technical checks met. This is not the planned 100-point score and does not include fundamental or risk checks.',
  'Last close': 'The close of the latest saved daily candle, in rupees. It is not necessarily today’s or an executable price.',
  'Dataset': 'The number of daily candles in the selected saved retrieval. Missing exchange sessions and corporate-action treatment remain unverified.',
  'Trend': 'The preview requires the saved close to be above EMA 20, and EMA 20 to be above EMA 50. These are exponential moving averages.',
  'Momentum': 'The preview requires RSI 14 of at least 50 on a 0–100 scale. Higher shows stronger recent price momentum, but is not automatically better.',
  'Volume': 'The preview requires the latest volume to be at least 1.5 times the previous 20-bar average. High activity does not itself prove buying pressure or adequate liquidity.',
  'Breakout': 'The saved close must exceed the highest high of the preceding 20 bars and be no more than 3% above it. This is an experimental screen, not a prediction.',
  'Average volume': 'Average number of shares traded over the latest 20 saved daily bars, including the latest bar. There is no universal good threshold; spreads and market depth also matter.',
  'ATR': 'Average true range over 14 daily bars, in rupees. Higher means larger typical movement including gaps; it is a volatility measure, not a directional signal.',
  'RSI': 'Relative Strength Index over 14 daily bars. It ranges from 0 to 100; this experimental screen uses 50 as its minimum momentum threshold.',
  'Relative volume': 'The latest bar’s volume divided by the preceding 20-bar average. The experimental screen requires at least 1.5×; this does not guarantee liquidity.',
  'Prior high': 'The highest intraday price in the preceding 20 daily bars, excluding the latest bar. It is a reference level, not a guaranteed resistance or target.',
  'NIFTY 50 relative strength': 'Stock return minus NIFTY 50 return over the same 20 saved daily bars, in percentage points. Positive means outperformance and negative means underperformance over that window. It is not the change from the previous day, and not a forecast.',
  'Identity comparison': 'Compares the current symbol, series and ISIN with an imported reference file. It does not prove historical identity.',
  'Adjustment basis': 'The provider’s stated adjustment basis for saved candles. Individual corporate actions and their treatment have not been verified.',
  'Session coverage': 'Number of requested calendar dates with known labels in the latest calendar. Labels are provisional and do not prove complete market sessions.',
  'Event candidates': 'Imported corporate actions matching the current symbol or a possible earlier symbol. Missing records do not prove there were no events.',
};
function StockHelp({name}: {name: string}) {
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState<{left: number; top: number; width: number} | null>(null);
  useEffect(() => {
    if (!position) return;
    function dismiss(event: PointerEvent) { if (!root.current?.contains(event.target as Node)) setPosition(null); }
    function key(event: KeyboardEvent) { if (event.key === 'Escape') { event.preventDefault(); setPosition(null); button.current?.focus(); } }
    function close() { setPosition(null); }
    document.addEventListener('pointerdown', dismiss); document.addEventListener('keydown', key); document.addEventListener('scroll', close, true); window.addEventListener('resize', close);
    return () => { document.removeEventListener('pointerdown', dismiss); document.removeEventListener('keydown', key); document.removeEventListener('scroll', close, true); window.removeEventListener('resize', close); };
  }, [position]);
  function toggle() {
    if (position) { setPosition(null); return; }
    const anchor = button.current?.getBoundingClientRect(); if (!anchor) return;
    const width = Math.min(280, window.innerWidth - 24);
    setPosition({left: Math.max(12, Math.min(anchor.left, window.innerWidth - width - 12)), top: Math.min(anchor.bottom + 8, Math.max(12, window.innerHeight - 200)), width});
  }
  const id = `stock-help-${name.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`;
  return <span className="stock-help" ref={root}><button ref={button} type="button" className="stock-help-button" aria-label={`Explain ${name}`} aria-expanded={position !== null} aria-describedby={position ? id : undefined} onClick={toggle}>i</button>{position && <span role="tooltip" id={id} className="column-help-popover" style={position}>{stockHelp[name]}</span>}</span>;
}
function checkValues(values?: Record<string, number>) {
  if (!values) return null;
  const labels: Record<string, string> = {close:'Close', ema_20:'EMA 20', ema_50:'EMA 50', rsi:'RSI', relative_volume:'Relative volume', prior_high:'Prior high', extension_percent:'Extension vs high'};
  return Object.entries(values).map(([key, value]) => `${labels[key] ?? key}: ${key === 'rsi' ? value.toFixed(2) : key === 'relative_volume' ? `${value.toFixed(2)}×` : key === 'extension_percent' ? `${value.toFixed(2)}%` : rupees(value)}`).join(' · ');
}

type SavedStock = {id:number; created_at:string; index_code:string; strategy_version:string; item:StockSummary};
type DataReview = {identity_comparison:string; adjustment_basis:string; corporate_action_count:number; calendar_review:{calendar_days_covered:number; calendar_days_requested:number; missing_session_candidates:string[]} | null; prior_symbol_review:{candidate_count:number}; reference_imports:Record<string,unknown>};
function StockEvidence({indexCode, symbol, runId}: {indexCode:string; symbol:string; runId:number | null}) {
  const [review,setReview] = useState<DataReview | null>(null);
  const [saved,setSaved] = useState<SavedStock[]>([]);
  const [total,setTotal] = useState(0);
  const [offset,setOffset] = useState(0);
  const [selected,setSelected] = useState<SavedStock | null>(null);
  const [message,setMessage] = useState('');
  const [reviewMessage,setReviewMessage] = useState('');
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(() => {setOffset(0); setSelected(null);},[indexCode,symbol]);
  useEffect(() => {
    if (!runId) {setReview(null); setReviewMessage('No completed matching history is available to review.'); return;}
    const controller=new AbortController(); setReview(null); setReviewMessage('Loading data review…');
    fetch(`/api/v1/history/daily/${runId}/review`,{signal:controller.signal}).then(async r=>{if(!r.ok) throw new Error(); return r.json();}).then(data=>{setReview(data);setReviewMessage('');}).catch(error=>{if(error.name!=='AbortError') setReviewMessage('Data review unavailable.');});
    return ()=>controller.abort();
  },[runId]);
  useEffect(() => {
    if (!symbol) return;
    const controller=new AbortController(); setSaved([]); setMessage('Loading saved reviews…');
    const query=new URLSearchParams({index_code:indexCode,symbol,offset:String(offset),limit:'25'});
    fetch(`/api/v1/research/stock-history?${query}`,{signal:controller.signal}).then(async r=>{if(!r.ok) throw new Error(); return r.json();}).then(data=>{setSaved(data.items);setTotal(data.total);setMessage(data.total?'':'No saved reviews for this stock yet. Save a review from the Research screen.');}).catch(error=>{if(error.name!=='AbortError') setMessage('Saved research history unavailable.');});
    return ()=>controller.abort();
  },[indexCode,symbol,offset]);
  useEffect(()=>{if(selected) dialog.current?.showModal();},[selected]);
  const when=(value:string)=>new Date(value).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'});
  return <><section className="card"><p className="eyebrow">DATA QUALITY</p><h2>Evidence behind this research</h2><p>These checks describe the saved retrieval. They do not certify the data or approve a trade.</p>{review ? <div className="stock-summary-grid"><div><span>IDENTITY COMPARISON <StockHelp name="Identity comparison"/></span><strong>{review.identity_comparison.replace(/_/g,' ')}</strong><small>Current reference only</small></div><div><span>ADJUSTMENT BASIS <StockHelp name="Adjustment basis"/></span><strong>{review.adjustment_basis.replace(/_/g,' ')}</strong><small>Event treatment unverified</small></div><div><span>SESSION COVERAGE <StockHelp name="Session coverage"/></span><strong>{review.calendar_review ? `${review.calendar_review.calendar_days_covered} / ${review.calendar_review.calendar_days_requested}` : 'Unavailable'}</strong><small>Known calendar date labels</small></div><div><span>EVENT CANDIDATES <StockHelp name="Event candidates"/></span><strong>{review.reference_imports.corporate_actions ? review.corporate_action_count + review.prior_symbol_review.candidate_count : 'Unavailable'}</strong><small>Imported records only</small></div></div> : <p role="status">{reviewMessage}</p>}<p className="data-note">Calendar labels, event identity and adjustment completeness remain unverified. See <a href="#history">Historical Data</a> for the detailed retrieval review.</p></section><section className="card"><div className="section-top"><div><p className="eyebrow">RESEARCH HISTORY</p><h2>Saved reviews for {symbol}</h2><p>Saved observations for this ISIN across your index reviews, newest first. This is not an executed-trade history.</p></div><span className="history-count">{total} saved</span></div>{message && <p role="status">{message}</p>}<div className="research-run-list">{saved.map(run=><div className="research-run-item" key={run.id}><div><strong>{when(run.created_at)} · {run.item.recommendation}</strong><p>{run.index_code.toUpperCase()} · {run.strategy_version} · {run.item.score == null ? 'Checks unavailable' : `${run.item.score} / ${run.item.checks.length} checks`}</p></div><button type="button" className="secondary-button" onClick={()=>setSelected(run)}>Details</button></div>)}</div><div className="pagination"><button type="button" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-25))}>Previous</button><button type="button" disabled={offset+25>=total} onClick={()=>setOffset(offset+25)}>Next</button></div></section><section className="card"><p className="eyebrow">ADDITIONAL RESEARCH</p><h2>Fundamentals and events</h2><p>Financial statements, dividend history and corporate filings are not yet connected to this page. News is planned for a later phase. No values have been inferred.</p></section>{selected && <dialog ref={dialog} className="history-modal" aria-labelledby="stock-saved-title" onClose={()=>setSelected(null)} onClick={event=>{if(event.target===event.currentTarget)event.currentTarget.close();}}><div className="history-modal-header"><div><p className="eyebrow">SAVED · RESEARCH ONLY</p><h2 id="stock-saved-title">{selected.item.symbol} review</h2><p>{when(selected.created_at)} · {selected.strategy_version}</p></div><button type="button" className="history-modal-close" aria-label="Close review" onClick={()=>dialog.current?.close()}>×</button></div><div className="history-modal-body"><p><strong>{selected.item.recommendation}</strong> · {selected.item.status} · Last close {rupees(selected.item.price)} on {selected.item.price_date ?? 'unavailable'}</p><p>Saved history retrieval: {selected.item.run_id ?? 'unavailable'}</p><ul className="research-check-list">{selected.item.checks.map(check=><li className={check.passed?'check-passed':'check-failed'} key={check.name}><span>{check.name}<small>{checkValues(check.values)}</small></span><strong>{check.passed?'Met':'Not met'}</strong></li>)}</ul><h3>Validation blockers</h3><ul className="research-blockers">{selected.item.validation_blockers?.map(blocker=><li key={blocker}>{blocker}</li>)}</ul><p>{selected.item.reason}</p></div><div className="history-modal-footer"><button type="button" onClick={()=>dialog.current?.close()}>Close review</button></div></dialog>}</>;
}

export default function StockResearch({indexCode, symbol, theme}: {indexCode: string; symbol: string; theme: string}) {
  const [history, setHistory] = useState<History | null>(null);
  const [message, setMessage] = useState('Loading saved price history…');
  const [summary, setSummary] = useState<StockSummary | null>(null);
  const [summaryMessage, setSummaryMessage] = useState('');
  const [selectedRange, setSelectedRange] = useState('1Y');
  const [hovered, setHovered] = useState<Candle | null>(null);
  const container = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  useEffect(() => {
    if (!symbol) { setSummary(null); setSummaryMessage('Choose a stock from the Research screen.'); return; }
    const controller = new AbortController(); setSummary(null); setSummaryMessage('Loading stock details…');
    const query = new URLSearchParams({index_code:indexCode, symbol});
    fetch(`/api/v1/research/index-preview?${query}`, {signal:controller.signal}).then(async response => { if (!response.ok) throw new Error(); return response.json(); }).then(data => { if (!controller.signal.aborted) { setSummary(data.items[0] ?? null); setSummaryMessage(data.items.length ? '' : 'This stock is not in the current index snapshot.'); } }).catch(error => { if (error.name !== 'AbortError') setSummaryMessage('Stock details are unavailable. Check the backend.'); });
    return () => controller.abort();
  }, [indexCode, symbol]);
  useEffect(() => {
    if (!symbol) { setMessage('Choose a stock from the Research screen to view its chart.'); setHistory(null); return; }
    const controller = new AbortController(); setHistory(null); setHovered(null); setMessage('Loading saved price history…');
    const query = new URLSearchParams({index_code:indexCode, symbol});
    fetch(`/api/v1/research/price-history?${query}`, {signal:controller.signal}).then(async response => { if (!response.ok) throw new Error('Saved price history is unavailable or could not be validated.'); return response.json(); }).then((data: History) => { if (!controller.signal.aborted) { setHistory(data); setMessage(data.candles.length ? '' : 'No matching completed daily retrieval is available for this stock.'); } }).catch(error => { if (error.name !== 'AbortError') setMessage(error.message || 'Could not load price history.'); });
    return () => controller.abort();
  }, [indexCode, symbol]);
  useEffect(() => {
    if (!container.current || !history?.candles.length) return;
    const dark = theme === 'dark';
    const chart = createChart(container.current, {height:430, layout:{background:{type:ColorType.Solid,color:dark ? '#172533' : '#ffffff'},textColor:dark ? '#b8c8d5' : '#526375', attributionLogo:true}, grid:{vertLines:{color:dark ? '#243746' : '#eef2f5'}, horzLines:{color:dark ? '#243746' : '#eef2f5'}}, rightPriceScale:{borderColor:dark ? '#344757' : '#dfe6ed'}, timeScale:{borderColor:dark ? '#344757' : '#dfe6ed', timeVisible:false}, localization:{priceFormatter:(value: number) => rupees(value)}});
    chartRef.current = chart;
    const prices = chart.addSeries(CandlestickSeries, {upColor:'#15917b', downColor:'#df6675', wickUpColor:'#15917b', wickDownColor:'#df6675', borderVisible:false});
    prices.setData(history.candles.map(row => ({time:row.date as Time, open:row.open, high:row.high, low:row.low, close:row.close})));
    const addAverage = (key: 'ema_20' | 'ema_50' | 'sma_200', color: string) => {
      const series = chart.addSeries(LineSeries, {color, lineWidth:2, priceLineVisible:false, lastValueVisible:false});
      series.setData(history.candles.filter(row => row[key] !== null).map(row => ({time:row.date as Time, value:row[key] as number})));
    };
    addAverage('ema_20', '#3b9de8'); addAverage('ema_50', '#e6a53a'); addAverage('sma_200', '#b384e8');
    const byDate = new Map(history.candles.map(row => [row.date, row]));
    chart.subscribeCrosshairMove(param => { const t = param.time; const key = typeof t === 'string' ? t : t && typeof t === 'object' ? `${t.year}-${String(t.month).padStart(2,'0')}-${String(t.day).padStart(2,'0')}` : ''; setHovered(byDate.get(key) ?? null); });
    const observer = new ResizeObserver(entries => { if (entries[0]?.contentRect.width) chart.applyOptions({width:entries[0].contentRect.width}); });
    observer.observe(container.current);
    return () => { observer.disconnect(); chart.remove(); chartRef.current = null; };
  }, [history, theme]);
  useEffect(() => {
    if (!chartRef.current || !history?.candles.length) return;
    const last = history.candles[history.candles.length-1].date;
    const start = new Date(`${last}T00:00:00Z`);
    const range = ranges.find(item => item.label === selectedRange);
    if (!range || range.label === '1D') return;
    if ('days' in range && range.days) start.setUTCDate(start.getUTCDate() - range.days);
    if ('months' in range && range.months) start.setUTCMonth(start.getUTCMonth() - range.months);
    if ('years' in range && range.years) start.setUTCFullYear(start.getUTCFullYear() - range.years);
    const from = start.toISOString().slice(0,10) < history.candles[0].date ? history.candles[0].date : start.toISOString().slice(0,10);
    if (from === last) chartRef.current.timeScale().fitContent(); else chartRef.current.timeScale().setVisibleRange({from:from as Time, to:last as Time});
  }, [history, selectedRange, theme]);
  const shown = hovered ?? history?.candles[history.candles.length-1];
  return <><section className="card stock-chart-card"><div className="stock-chart-heading"><div><p className="eyebrow">STOCK RESEARCH · DAILY CANDLES</p><h2>{symbol || 'Select a stock'}</h2><p>{summary ? `${summary.name} · ${summary.industry} · ${summary.isin}` : history?.isin ?? 'Choose a stock from the Research screen'}</p></div><a href={`#research?index=${encodeURIComponent(indexCode)}`}>← Back to research screen</a></div><div className="history-notice"><span aria-hidden="true">!</span><p>Research preview only. Historical identity, adjustment and session coverage are unverified; values are not live and are not trade recommendations.</p></div>{history?.candles.length ? <><div className="stock-range" aria-label="Price chart range">{ranges.map(range => <button key={range.label} type="button" disabled={range.label === '1D'} title={range.label === '1D' ? 'Intraday data is not available yet' : undefined} aria-pressed={selectedRange === range.label} className={selectedRange === range.label ? 'selected' : ''} onClick={() => setSelectedRange(range.label)}>{range.label}</button>)}</div><p className="data-note">Ranges end at the latest saved candle, not today. 1D intraday is not available yet. Zoom and drag the chart to explore; hover a candle to inspect its values.</p><div className="stock-values" aria-live="polite"><span>{shown?.date}</span><span>Open <b>{rupees(shown?.open)}</b></span><span>High <b>{rupees(shown?.high)}</b></span><span>Low <b>{rupees(shown?.low)}</b></span><span>Close <b>{rupees(shown?.close)}</b></span><span>Volume <b>{shown?.volume?.toLocaleString('en-IN')}</b></span></div><div className="stock-legend"><span><i className="legend-ema20"/>EMA 20 {rupees(shown?.ema_20)}</span><span><i className="legend-ema50"/>EMA 50 {rupees(shown?.ema_50)}</span><span><i className="legend-sma200"/>SMA 200 {rupees(shown?.sma_200)}</span></div><div className="stock-chart" ref={container} aria-label={`Daily price chart for ${symbol}`}/><p className="data-note">Showing saved retrieval {history.run_id}, source {history.source}; adjustment basis {history.adjustment_basis?.replace(/_/g,' ')}. Averages are unavailable until enough candles exist. <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">Charts by TradingView</a>.</p></> : <p role="status">{message}</p>}</section><section className="card stock-details-card"><div className="section-top"><div><p className="eyebrow">STOCK SNAPSHOT · RESEARCH PREVIEW</p><h2>Technical summary</h2><p>Latest saved daily retrieval for {symbol || 'the selected stock'}.</p></div>{summary && <span className={`research-decision ${summary.recommendation === 'NO TRADE' ? 'decision-negative' : 'decision-neutral'}`}>{summary.recommendation}</span>}</div>{summary ? <><div className="stock-summary-grid"><div><span>TECHNICAL RESULT <StockHelp name="Technical result"/></span><strong>{summary.status === 'TECHNICAL CHECKS MET' ? 'Technical setup identified' : summary.status.replace(/_/g, ' ')}</strong></div><div><span>CHECKS PASSED <StockHelp name="Checks passed"/></span><strong>{summary.score === null ? 'Unavailable' : `${summary.score} / ${summary.checks.length}`}</strong></div><div><span>LAST CLOSE <StockHelp name="Last close"/></span><strong>{rupees(summary.price)}</strong><small>{summary.price_date ?? 'Date unavailable'}</small></div><div><span>DATASET <StockHelp name="Dataset"/></span><strong>{summary.observations?.bars ?? '—'} daily candles</strong><small>{summary.run_id ? `Retrieval ${summary.run_id}` : 'No saved retrieval'}</small></div></div>{history?.run_id && summary.run_id && history.run_id !== summary.run_id && <div className="history-notice"><span aria-hidden="true">!</span><p>The chart and technical summary reference different retrievals. Reload the page to review the latest data together.</p></div>}<div className="stock-detail-columns"><div><h3>Technical criteria</h3>{summary.checks.length ? <ul className="research-check-list">{summary.checks.map(check => <li key={check.name} className={check.passed ? 'check-passed' : 'check-failed'}><span className="check-icon" aria-hidden="true">{check.passed ? '✓' : '×'}</span><span className="criterion-text">{check.name} <StockHelp name={check.name.startsWith('Close above') ? 'Breakout' : check.name.split(':')[0]}/>{checkValues(check.values) && <small>{checkValues(check.values)}</small>}</span><strong>{check.passed ? 'Met' : 'Not met'}</strong></li>)}</ul> : <p className="data-note">No technical criteria are available for this stock.</p>}</div><div><h3>Stock observations</h3><dl className="stock-observations"><div><dt>20-bar average volume <StockHelp name="Average volume"/></dt><dd>{summary.observations?.average_volume_20 != null ? Math.round(summary.observations.average_volume_20).toLocaleString('en-IN') : 'Unavailable'}</dd></div><div><dt>ATR · 14 bars <StockHelp name="ATR"/></dt><dd>{rupees(summary.observations?.atr_14)}</dd></div><div><dt>RSI · 14 bars <StockHelp name="RSI"/></dt><dd>{summary.rsi != null ? summary.rsi.toFixed(2) : 'Unavailable'}</dd></div><div><dt>Relative volume <StockHelp name="Relative volume"/></dt><dd>{summary.relative_volume != null ? `${summary.relative_volume.toFixed(2)}×` : 'Unavailable'}</dd></div><div><dt>Prior 20-bar high <StockHelp name="Prior high"/></dt><dd>{rupees(summary.resistance)}</dd></div><div><dt>NIFTY 50 relative strength <StockHelp name="NIFTY 50 relative strength"/></dt><dd>{summary.relative_return != null ? `${summary.relative_return >= 0 ? '+' : ''}${(summary.relative_return * 100).toFixed(2)} pp` : (summary.benchmark_status ?? 'unavailable').replace(/_/g, ' ')}</dd></div></dl><details className="benchmark-help stock-benchmark-help"><summary>What does relative strength mean?</summary><p>Stock return minus NIFTY 50 return over {summary.benchmark_lookback ?? 20} matching daily bars, in percentage points. Positive means outperformance for that period; negative means underperformance. Missing matching dates make the result unavailable. It is unverified research data, not a prediction or a buy signal.</p></details><p className="data-note">{summary.price_age_calendar_days != null ? `Saved close is ${summary.price_age_calendar_days} calendar day(s) old.` : 'Saved close age is unavailable.'} Average volume is not a liquidity approval.</p></div></div><div className="stock-validation"><h3>Trade validation pending</h3><p>{summary.reason}</p>{summary.validation_blockers?.length ? <ul className="research-blockers">{summary.validation_blockers.map(blocker => <li key={blocker}>{blocker}</li>)}</ul> : <p>Validation details are unavailable.</p>}</div></> : <p role="status">{summaryMessage}</p>}</section><StockEvidence indexCode={indexCode} symbol={symbol} runId={summary?.run_id ?? null}/></>;
}
