import { useCallback, useEffect, useState } from 'react'
import './ops.css'
import BrandLogo from '../shared/BrandLogo'
import Review from './Review'
import { LINKS, REPLAY } from '../replay'

/**
 * Observability and data dashboard at `/ops`: live service health, automated analysis of
 * every stored session, and a searchable event log. Everything comes from the service's
 * `/api/metrics`, `/api/analysis` and `/api/logs`; nothing is computed from raw data here.
 */

type Json = Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
type Tab = 'live' | 'analysis' | 'review' | 'logs'

function usePoll<T>(url: string, ms: number, enabled = true): { data: T | null; error: string; reload: () => void } {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    fetch(url).then(async response => {
      if (!response.ok) throw new Error(String(response.status))
      setData(await response.json() as T)
      setError('')
    }).catch(() => setError('The service is not reachable.'))
  }, [url])
  useEffect(() => {
    if (!enabled) return
    load()
    const timer = window.setInterval(load, ms)
    return () => window.clearInterval(timer)
  }, [load, ms, enabled])
  return { data, error, reload: load }
}

const fmt = (v: unknown, digits = 1, unit = '') => typeof v === 'number' && Number.isFinite(v) ? `${v.toFixed(digits)}${unit}` : '—'
const pct = (v: unknown) => typeof v === 'number' ? `${Math.round(v * 100)}%` : '—'
const ago = (iso?: string) => iso ? new Date(iso).toLocaleTimeString() : '—'

function initialTab(): Tab {
  const hash = location.hash.slice(1)
  return hash === 'analysis' || hash === 'logs' || hash === 'review' ? hash : 'live'
}

export default function OpsApp() {
  const [tab, setTab] = useState<Tab>(initialTab)
  useEffect(() => { history.replaceState(null, '', `#${tab}`) }, [tab])
  return <div className="ops">
    <header className="ops-top">
      <a className="ops-brand" href={LINKS.tracker}><BrandLogo size={30} suffix="Data" /></a>
      <nav className="ops-tabs" role="tablist">
        {(['live', 'analysis', 'review', 'logs'] as Tab[]).map(t => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{({ live: 'Live', analysis: 'Analysis', review: 'Review', logs: 'Logs' } as Record<Tab, string>)[t]}</button>)}
      </nav>
      <a className="ops-link" href={LINKS.tracker}>Open tracker</a>
    </header>
    <main className="ops-main">
      {tab === 'live' && <Live />}
      {tab === 'analysis' && <Analysis />}
      {tab === 'review' && <Review />}
      {tab === 'logs' && <Logs />}
    </main>
  </div>
}

// ---- Live ---------------------------------------------------------------------------

function Sparkline({ values, height = 60 }: { values: number[]; height?: number }) {
  if (values.length < 2) return <p className="ops-muted">Waiting for frames…</p>
  const max = Math.max(...values, 1), w = 600
  const d = values.map((v, i) => `${i ? 'L' : 'M'}${(i / (values.length - 1) * w).toFixed(1)} ${(height - v / max * (height - 6) - 3).toFixed(1)}`).join(' ')
  return <svg className="ops-spark" viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" role="img" aria-label="Recent inference times"><path d={d} /></svg>
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'good' | 'warn' | 'bad' }) {
  return <div className={`ops-stat ${tone ?? ''}`}><span className="ops-label">{label}</span><b>{value}</b>{sub && <span className="ops-muted">{sub}</span>}</div>
}

function Live() {
  const { data: m, error } = usePoll<Json>('/api/metrics', 2000)
  if (error) return <p className="ops-flag bad">{error}</p>
  if (!m) return <p className="ops-muted">Loading…</p>
  const live = m.live as Json | null
  const c = (m.counters ?? {}) as Record<string, number>
  const fpsTone = live ? (live.fps >= 15 ? 'good' : live.fps >= 10 ? 'warn' : 'bad') : undefined
  return <div className="ops-grid">
    <section className="ops-card wide">
      <div className="ops-row"><h2>{live ? 'Session running' : m.busy ? 'Camera in use' : 'Ready'}</h2><span className={`ops-pill ${live ? 'live' : ''}`}>{live ? 'LIVE' : 'idle'}</span></div>
      {live ? <div className="ops-stats">
        <Stat label="Protocol" value={live.protocol} sub={`${live.participant_label} · ${live.elapsed_s} s`} />
        <Stat label="Frame rate" value={fmt(live.fps, 1, ' fps')} sub="last 5 s" tone={fpsTone} />
        <Stat label="Person visible" value={pct(live.person_visible)} tone={live.person_visible >= 0.9 ? 'good' : live.person_visible >= 0.6 ? 'warn' : 'bad'} />
        <Stat label="Frames" value={String(live.frames)} sub={`${live.trace ? 'trace on' : 'no trace'} · ${live.hands_free ? 'hands-free' : 'button start'}`} />
      </div> : <p className="ops-muted">{m.last_session ? `Last: ${m.last_session.protocol} for ${m.last_session.participant_label}, ${m.last_session.reps ?? '—'} reps, quality ${m.last_session.quality ?? '—'}, ${m.last_session.seconds} s.` : (REPLAY ? 'No session since this page opened.' : 'No session since the service started.')}</p>}
    </section>
    <section className="ops-card">
      <h3>Pose inference</h3>
      <div className="ops-stats three"><Stat label="p50" value={fmt(m.inference_ms.p50, 2, ' ms')} /><Stat label="p95" value={fmt(m.inference_ms.p95, 2, ' ms')} /><Stat label="p99" value={fmt(m.inference_ms.p99, 2, ' ms')} /></div>
      <Sparkline values={m.inference_ms.recent ?? []} />
      <p className="ops-muted">{m.inference_ms.samples} samples since start</p>
    </section>
    <section className="ops-card">
      <h3>Frames</h3>
      <div className="ops-stats three"><Stat label="Median rate" value={fmt(m.frame_interval_ms.fps_median, 1, ' fps')} /><Stat label="Gap p50" value={fmt(m.frame_interval_ms.p50, 0, ' ms')} /><Stat label="Gap p95" value={fmt(m.frame_interval_ms.p95, 0, ' ms')} tone={m.frame_interval_ms.p95 > 150 ? 'warn' : undefined} /></div>
      <p className="ops-muted">Counting holds from about 10 fps. Gaps above 150 ms suggest the {REPLAY ? 'device' : 'laptop'} is overloaded.</p>
    </section>
    <section className="ops-card">
      <h3>Sessions</h3>
      <div className="ops-stats">
        <Stat label="Started" value={String(c.sessions_started ?? 0)} /><Stat label="Stored" value={String(c.sessions_stored ?? 0)} />
        <Stat label="Turned away (busy)" value={String(c.sessions_rejected_busy ?? 0)} /><Stat label="Failures" value={String((c.start_failures ?? 0) + (c.camera_failures ?? 0))} tone={(c.start_failures ?? 0) + (c.camera_failures ?? 0) ? 'bad' : undefined} />
      </div>
      <p className="ops-muted">Quality: pass {c.quality_pass ?? 0} · review {c.quality_review ?? 0} · invalid {c.quality_invalid ?? 0}</p>
    </section>
    {m.hardware && <section className="ops-card">
      <div className="ops-row"><h3>Chip usage</h3><span className={`ops-pill ${m.hardware.connected ? 'live' : ''}`}>{m.hardware.connected ? 'streaming' : 'stats server offline'}</span></div>
      <div className="ops-stats">
        <Stat label="NPU" value={fmt(m.hardware.latest?.npu, 0, '%')} sub={m.hardware.npu_peak != null ? `peak ${fmt(m.hardware.npu_peak, 0, '%')} in 2 min` : undefined} />
        <Stat label="GPU" value={fmt(m.hardware.latest?.gpu, 0, '%')} />
        <Stat label="CPU" value={fmt(m.hardware.latest?.cpu, 0, '%')} tone={(m.hardware.latest?.cpu ?? 0) > 85 ? 'warn' : undefined} />
        <Stat label="Memory" value={fmt(m.hardware.latest?.mem, 0, '%')} />
      </div>
      <Sparkline values={(m.hardware.npu_recent ?? []).filter((v: unknown) => typeof v === 'number')} />
      <p className="ops-muted">NPU over the last two minutes, from the team stats server on the laptop.</p>
    </section>}
    <section className="ops-card">
      <h3>{REPLAY ? 'This browser' : 'Laptop'}</h3>
      {REPLAY ? <p className="ops-muted">Pose runs with MediaPipe in this browser and the analysis engine in WebAssembly; the laptop's CPU, GPU and NPU readings are not available here. Sessions are stored in this browser only.</p> : m.resources ? <div className="ops-stats">
        <Stat label="CPU" value={fmt(m.resources.cpu_percent, 0, '%')} tone={m.resources.cpu_percent > 85 ? 'warn' : undefined} />
        <Stat label="Memory" value={fmt(m.resources.memory_percent, 0, '%')} />
        <Stat label="Service memory" value={fmt(m.resources.process_rss_mb, 0, ' MB')} />
        <Stat label="Disk free" value={fmt(m.resources.disk_free_gb, 1, ' GB')} tone={m.resources.disk_free_gb < 5 ? 'bad' : undefined} />
      </div> : <p className="ops-muted">Resource readings need the psutil package.</p>}
      <p className="ops-muted">Up {Math.round(m.uptime_s / 60)} min · started {ago(m.started_at)}</p>
    </section>
  </div>
}

// ---- Analysis -----------------------------------------------------------------------

function Bars({ data, unit = '' }: { data: Record<string, number>; unit?: string }) {
  const entries = Object.entries(data)
  if (!entries.length) return <p className="ops-muted">Nothing yet.</p>
  const max = Math.max(...entries.map(([, v]) => v), 1)
  return <div className="ops-bars">{entries.map(([k, v]) => <div key={k} className="ops-bar"><span className="ops-bar-label" title={k}>{k}</span><span className="ops-bar-track"><i style={{ width: `${v / max * 100}%` }} /></span><span className="ops-bar-value">{v}{unit}</span></div>)}</div>
}

function BlandAltman({ pairs }: { pairs: Json[] }) {
  if (!pairs.length) return <p className="ops-muted">Enter stopwatch reference times in the Clinic view to see agreement here.</p>
  const w = 640, h = 280, pad = 44
  const means = pairs.map(p => (p.app_ms + p.reference_ms) / 2000), diffs = pairs.map(p => p.difference_ms / 1000)
  const xMin = Math.min(...means) - 0.5, xMax = Math.max(...means) + 0.5
  const span = Math.max(1, ...diffs.map(Math.abs)) * 1.2
  const X = (v: number) => pad + (v - xMin) / (xMax - xMin) * (w - pad - 12), Y = (v: number) => h / 2 - v / span * (h / 2 - 24)
  const bias = diffs.reduce((s, v) => s + v, 0) / diffs.length
  const sd = Math.sqrt(diffs.reduce((s, v) => s + (v - bias) ** 2, 0) / diffs.length)
  return <svg className="ops-ba" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="App time minus stopwatch time against their mean">
    <line x1={pad} x2={w - 12} y1={Y(0)} y2={Y(0)} className="axis" />
    {[[bias, 'bias'], [bias + 1.96 * sd, '+1.96 SD'], [bias - 1.96 * sd, '−1.96 SD']].map(([v, l]) => <g key={String(l)}><line x1={pad} x2={w - 12} y1={Y(v as number)} y2={Y(v as number)} className={l === 'bias' ? 'bias' : 'loa'} /><text x={w - 14} y={Y(v as number) - 5} textAnchor="end">{l} {(v as number).toFixed(2)} s</text></g>)}
    <rect x={pad} width={w - pad - 12} y={Y(0.5)} height={Y(-0.5) - Y(0.5)} className="band" />
    {pairs.map((p, i) => <circle key={p.session_id} cx={X(means[i]!)} cy={Y(diffs[i]!)} r="5"><title>{`${p.protocol} ${p.participant_label}: app ${(p.app_ms / 1000).toFixed(2)} s, stopwatch ${(p.reference_ms / 1000).toFixed(2)} s`}</title></circle>)}
    <text x={pad} y={h - 8}>mean of app and stopwatch (s) →</text>
    <text x={8} y={16}>app − stopwatch (s)</text>
  </svg>
}

function Analysis() {
  const { data: r, error, reload } = usePoll<Json>('/api/analysis', 15000)
  if (error) return <p className="ops-flag bad">{error}</p>
  if (!r) return <p className="ops-muted">Loading…</p>
  const overall = r.agreement_overall as Json | null
  return <div className="ops-grid">
    <section className="ops-card wide">
      <div className="ops-row"><h2>{r.sessions} sessions · {r.participants} participants</h2><span className="ops-actions"><button onClick={reload}>Refresh</button><a className="ops-button" href="/api/analysis/sessions.csv">Download CSV</a></span></div>
      <div className="ops-stats">
        <Stat label="With movement trace" value={`${r.completeness.with_trace} / ${r.sessions}`} tone={r.sessions && r.completeness.with_trace < r.sessions ? 'warn' : 'good'} />
        <Stat label="With stopwatch time" value={`${r.completeness.with_reference} / ${r.sessions}`} tone={r.sessions && r.completeness.with_reference < r.sessions ? 'warn' : 'good'} />
        <Stat label="App vs stopwatch bias" value={overall ? fmt(overall.bias_ms / 1000, 2, ' s') : '—'} sub={overall ? `n ${overall.n} · MAE ${fmt(overall.mae_ms / 1000, 2, ' s')}` : 'no references yet'} />
        <Stat label="Within ±0.5 s" value={overall ? pct(overall.within_500ms) : '—'} tone={overall ? (overall.within_500ms >= 0.95 ? 'good' : 'warn') : undefined} />
      </div>
      <p className="ops-muted">{r.note}</p>
    </section>
    <section className="ops-card wide">
      <h3>By test</h3>
      <div className="ops-table-wrap"><table className="ops-table">
        <thead><tr><th>Test</th><th>Sessions</th><th>People</th><th>Pass rate</th><th>Median reps</th><th>Time (median, IQR)</th><th>Pose ms</th><th>Model agrees</th><th>Traces</th><th>Refs</th><th>Bias vs stopwatch</th></tr></thead>
        <tbody>{(r.protocols as Json[]).map(p => <tr key={p.protocol}>
          <td><b>{p.protocol}</b></td><td>{p.sessions}</td><td>{p.participants}</td><td>{pct(p.pass_rate)}</td><td>{p.reps_median ?? '—'}</td>
          <td>{p.total_s ? `${fmt(p.total_s.median, 2)} s (${fmt(p.total_s.q1, 1)}–${fmt(p.total_s.q3, 1)})` : '—'}</td>
          <td>{fmt(p.inference_ms_median, 2)}</td><td>{pct(p.classifier_agreement_median)}</td><td>{p.with_trace}</td><td>{p.with_reference}</td>
          <td>{p.agreement ? `${fmt(p.agreement.bias_ms / 1000, 2)} s (n ${p.agreement.n})` : '—'}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    <section className="ops-card wide"><h3>App time against stopwatch</h3><BlandAltman pairs={r.pairs ?? []} /><p className="ops-muted">Each dot is one session with a reference time. The shaded band is ±0.5 s, the development target.</p></section>
    <section className="ops-card"><h3>Quality flags</h3><Bars data={r.flags ?? {}} /></section>
    <section className="ops-card"><h3>Sessions per hour</h3><Bars data={Object.fromEntries(Object.entries(r.per_hour ?? {}).map(([k, v]) => [k.slice(11) + ':00', v as number]))} /></section>
    <section className="ops-card"><h3>Participants</h3><Bars data={Object.fromEntries((r.by_participant ?? []).map((p: Json) => [p.participant_label, p.sessions]))} /></section>
  </div>
}

// ---- Logs ---------------------------------------------------------------------------

function Logs() {
  const [level, setLevel] = useState('info')
  const [kind, setKind] = useState('')
  const [q, setQ] = useState('')
  const [follow, setFollow] = useState(true)
  const [open, setOpen] = useState<number | null>(null)
  const query = new URLSearchParams({ level, limit: '300', ...(kind ? { kind } : {}), ...(q ? { q } : {}) }).toString()
  const { data, error } = usePoll<Json>(`/api/logs?${query}`, 3000, follow)
  const events = (data?.events ?? []) as Json[]
  return <div className="ops-logs">
    <div className="ops-filters">
      <label>Level<select value={level} onChange={e => setLevel(e.target.value)}><option value="debug">All</option><option value="info">Info and above</option><option value="warning">Warnings and errors</option><option value="error">Errors only</option></select></label>
      <label>Kind<select value={kind} onChange={e => setKind(e.target.value)}><option value="">Any</option>{Object.entries(data?.kinds ?? {}).map(([k, n]) => <option key={k} value={k}>{k} ({n as number})</option>)}</select></label>
      <label className="grow">Search<input value={q} onChange={e => setQ(e.target.value)} placeholder="session id, protocol, participant, message…" /></label>
      <label className="check"><input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} /> Live</label>
    </div>
    {error && <p className="ops-flag bad">{error}</p>}
    <div className="ops-log" role="log" aria-live="polite">
      {events.length === 0 && <p className="ops-muted">No events match.</p>}
      {events.map(e => <div key={e.id} className={`ops-event ${e.level}`} onClick={() => setOpen(open === e.id ? null : e.id)}>
        <span className="t">{new Date(e.time).toLocaleTimeString()}</span>
        <span className={`lvl ${e.level}`}>{e.level}</span>
        <span className="k">{e.kind}</span>
        <span className="m">{e.message}</span>
        {e.session_id && <button className="s" onClick={ev => { ev.stopPropagation(); setQ(e.session_id) }} title="Show this session's events">{String(e.session_id).slice(-12)}</button>}
        {open === e.id && <pre>{JSON.stringify(e.details, null, 2)}</pre>}
      </div>)}
    </div>
  </div>
}
