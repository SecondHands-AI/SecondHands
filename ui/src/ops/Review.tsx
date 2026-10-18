import { useCallback, useEffect, useRef, useState } from 'react'
import { SKELETON } from '../tracker/messages'

/**
 * Session review: list every stored session, filter it, open one to see its headline
 * numbers against the stopwatch, every repetition, its flags and a replay of the movement
 * trace, then record a decision. Rejected sessions drop out of the Analysis tab.
 */

type Json = Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
type Status = 'accepted' | 'rejected' | 'needs_review' | null

const STATUS_LABEL: Record<string, string> = { accepted: 'Accepted', rejected: 'Rejected', needs_review: 'Needs review', unreviewed: 'Unreviewed' }
const s = (ms: unknown, d = 2) => typeof ms === 'number' ? `${(ms / 1000).toFixed(d)} s` : '—'

export default function Review() {
  const [rows, setRows] = useState<Json[]>([])
  const [error, setError] = useState('')
  const [protocol, setProtocol] = useState('')
  const [quality, setQuality] = useState('')
  const [review, setReview] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const load = useCallback(() => {
    fetch('/api/sessions').then(async r => { if (!r.ok) throw new Error(); setRows(await r.json()); setError('') })
      .catch(() => setError('The service is not reachable.'))
  }, [])
  useEffect(() => { load(); const t = window.setInterval(load, 10000); return () => window.clearInterval(t) }, [load])
  const protocols = [...new Set(rows.map(r => r.protocol))].sort()
  const shown = rows.filter(r => (!protocol || r.protocol === protocol) && (!quality || r.quality === quality) && (!review || (r.review_status ?? 'unreviewed') === review))
  const counts = rows.reduce((acc: Record<string, number>, r) => { const k = r.review_status ?? 'unreviewed'; acc[k] = (acc[k] ?? 0) + 1; return acc }, {})
  return <div className="ops-review">
    <section className="ops-card">
      <div className="ops-row"><h2>Review sessions</h2><span className="ops-muted">{rows.length} stored · {Object.entries(counts).map(([k, v]) => `${STATUS_LABEL[k] ?? k} ${v}`).join(' · ')}</span></div>
      <div className="ops-filters inline">
        <label>Test<select value={protocol} onChange={e => setProtocol(e.target.value)}><option value="">All</option>{protocols.map(p => <option key={p}>{p}</option>)}</select></label>
        <label>Quality<select value={quality} onChange={e => setQuality(e.target.value)}><option value="">All</option><option value="pass">pass</option><option value="review">review</option><option value="invalid">invalid</option></select></label>
        <label>Review<select value={review} onChange={e => setReview(e.target.value)}><option value="">All</option>{Object.keys(STATUS_LABEL).map(k => <option key={k} value={k}>{STATUS_LABEL[k]}</option>)}</select></label>
      </div>
      {error && <p className="ops-flag bad">{error}</p>}
      <div className="ops-table-wrap"><table className="ops-table selectable">
        <thead><tr><th>Started</th><th>Person</th><th>Test</th><th>Reps</th><th>Time</th><th>Stopwatch</th><th>Quality</th><th>Review</th></tr></thead>
        <tbody>{shown.map(r => <tr key={r.id} className={r.id === selected ? 'on' : ''} onClick={() => setSelected(r.id)}>
          <td>{String(r.started_at).slice(11, 19)}</td><td>{r.participant_label}</td><td>{r.protocol}</td><td>{r.reps}</td>
          <td>{s(r.duration_ms, 1)}</td><td>{s(r.reference_ms)}</td>
          <td><span className={`ops-q ${r.quality}`}>{r.quality ?? '—'}</span></td>
          <td><span className={`ops-r ${r.review_status ?? 'unreviewed'}`}>{STATUS_LABEL[r.review_status ?? 'unreviewed']}</span></td>
        </tr>)}</tbody>
      </table></div>
      {!shown.length && <p className="ops-muted">No sessions match.</p>}
    </section>
    {selected ? <Detail key={selected} id={selected} onChanged={load} /> : <section className="ops-card"><p className="ops-muted">Pick a session to review it.</p></section>}
  </div>
}

function Detail({ id, onChanged }: { id: string; onChanged: () => void }) {
  const [record, setRecord] = useState<Json | null>(null)
  const [note, setNote] = useState('')
  const [saved, setSaved] = useState('')
  useEffect(() => {
    fetch(`/api/sessions/${id}/export`).then(r => r.json()).then((r: Json) => { setRecord(r); setNote(r.review_note ?? '') }).catch(() => setRecord(null))
  }, [id])
  const decide = (status: Status) => {
    fetch(`/api/sessions/${id}/review`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ status, note }) })
      .then(r => { if (!r.ok) throw new Error(); setSaved(status ? `Saved: ${STATUS_LABEL[status]}` : 'Review cleared'); setRecord(c => c ? { ...c, review_status: status, review_note: note } : c); onChanged() })
      .catch(() => setSaved('Could not save the review.'))
  }
  if (!record) return <section className="ops-card"><p className="ops-muted">Loading session…</p></section>
  const visible = record.frames ? record.frames_with_person / record.frames : null
  const diff = record.difference_from_reference_ms
  return <section className="ops-card ops-detail">
    <div className="ops-row"><h2>{record.protocol} · {record.participant_label}</h2><span className="ops-muted">{record.session_id} · {String(record.started_at).replace('T', ' ').slice(0, 19)}</span></div>
    <div className="ops-stats">
      <div className="ops-stat"><span className="ops-label">Reps</span><b>{record.reps}</b></div>
      <div className="ops-stat"><span className="ops-label">App time</span><b>{s(record.total_time_ms)}</b></div>
      <div className="ops-stat"><span className="ops-label">Stopwatch</span><b>{s(record.reference_time_ms)}</b></div>
      <div className={`ops-stat ${typeof diff === 'number' ? (Math.abs(diff) <= 500 ? 'good' : 'warn') : ''}`}><span className="ops-label">Difference</span><b>{typeof diff === 'number' ? `${diff >= 0 ? '+' : ''}${(diff / 1000).toFixed(2)} s` : '—'}</b></div>
      <div className={`ops-stat ${record.quality === 'pass' ? 'good' : record.quality === 'invalid' ? 'bad' : 'warn'}`}><span className="ops-label">Quality</span><b>{record.quality ?? '—'}</b></div>
      <div className={`ops-stat ${visible == null ? '' : visible >= 0.9 ? 'good' : visible >= 0.6 ? 'warn' : 'bad'}`}><span className="ops-label">Person visible</span><b>{visible == null ? '—' : `${Math.round(visible * 100)}%`}</b></div>
      <div className="ops-stat"><span className="ops-label">Pose ms</span><b>{record.median_inference_ms ?? '—'}</b></div>
      <div className="ops-stat"><span className="ops-label">Model agrees</span><b>{record.classifier_agreement == null ? '—' : `${Math.round(record.classifier_agreement * 100)}%`}</b></div>
    </div>
    {record.flags?.length ? <p className="ops-flag warn">Flags: {record.flags.join(', ')}</p> : <p className="ops-muted">No quality flags.</p>}
    <h3>Repetitions</h3>
    {record.transitions?.length ? <div className="ops-table-wrap"><table className="ops-table">
      <thead><tr><th>Rep</th><th>Sit to stand</th><th>Stand to sit</th><th>Rep time</th><th>Quality</th><th>Flags</th></tr></thead>
      <tbody>{record.transitions.map((t: Json) => <tr key={t.rep}><td>{t.rep}</td><td>{s(t.sit_to_stand_ms)}</td><td>{s(t.stand_to_sit_ms)}</td><td>{s(t.duration_ms)}</td><td><span className={`ops-q ${t.quality}`}>{t.quality ?? '—'}</span></td><td>{(t.flags ?? []).join(', ') || '—'}</td></tr>)}</tbody>
    </table></div> : <p className="ops-muted">No repetitions recorded for this test.</p>}
    <h3>Movement replay</h3>
    {record.trace_file ? <Replay id={id} /> : <p className="ops-muted">No movement trace was saved for this session.</p>}
    <h3>Decision</h3>
    <textarea className="ops-note" rows={2} value={note} onChange={e => setNote(e.target.value)} placeholder="Why: clean run, person left frame, chair with arms, wrong protocol…" />
    <div className="ops-actions wrap">
      <button className={`ok ${record.review_status === 'accepted' ? 'on' : ''}`} onClick={() => decide('accepted')}>Accept</button>
      <button className={`warn ${record.review_status === 'needs_review' ? 'on' : ''}`} onClick={() => decide('needs_review')}>Needs review</button>
      <button className={`bad ${record.review_status === 'rejected' ? 'on' : ''}`} onClick={() => decide('rejected')}>Reject</button>
      <button onClick={() => decide(null)}>Clear</button>
      <a className="ops-button ghost" href={`/api/sessions/${id}/export`} download={`${id}.json`}>Export JSON</a>
      {saved && <span className="ops-muted" role="status">{saved}</span>}
    </div>
    <p className="ops-muted">Rejected sessions are left out of the Analysis tab and the stopwatch comparison.</p>
  </section>
}

function Replay({ id }: { id: string }) {
  const [trace, setTrace] = useState<Json | null>(null)
  const [error, setError] = useState('')
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    fetch(`/api/sessions/${id}/trace?max_frames=1500`).then(async r => { if (!r.ok) throw new Error(); setTrace(await r.json()) }).catch(() => setError('The trace could not be loaded.'))
  }, [id])
  const frames = (trace?.frames ?? []) as Json[]
  useEffect(() => {
    if (!playing || !frames.length) return
    const t = window.setInterval(() => setIndex(i => (i + 1 >= frames.length ? (setPlaying(false), i) : i + 1)), 66)
    return () => window.clearInterval(t)
  }, [playing, frames.length])
  useEffect(() => {
    const el = canvas.current, ctx = el?.getContext?.('2d')
    const frame = frames[index]
    if (!el || !ctx || !frame) return
    const [w, h] = frame.size ?? [640, 480]
    el.width = w; el.height = h
    ctx.fillStyle = '#10201c'; ctx.fillRect(0, 0, w, h)
    if (!frame.k) { ctx.fillStyle = '#e3b77a'; ctx.font = `${w / 22}px system-ui`; ctx.fillText('No person in this frame', w * 0.06, h * 0.12); return }
    const p = (frame.k as number[][]).map(([x, y, c]) => [x! * w, y! * h, c!])
    ctx.lineWidth = Math.max(3, w / 160); ctx.lineCap = 'round'; ctx.strokeStyle = '#7fc9ad'
    for (const [a, b] of SKELETON) { const u = p[a]!, v = p[b]!; if (u[2]! < 0.4 || v[2]! < 0.4) continue; ctx.beginPath(); ctx.moveTo(u[0]!, u[1]!); ctx.lineTo(v[0]!, v[1]!); ctx.stroke() }
    ctx.fillStyle = '#f0a37f'
    for (const [x, y, c] of p) { if (c! < 0.4) continue; ctx.beginPath(); ctx.arc(x!, y!, Math.max(3, w / 140), 0, Math.PI * 2); ctx.fill() }
    if (frame.arming) { ctx.fillStyle = '#e3b77a'; ctx.font = `${w / 26}px system-ui`; ctx.fillText(frame.arming === 'waiting' ? 'Waiting for the raised hand' : 'Countdown', w * 0.05, h * 0.1) }
  }, [frames, index])
  if (error) return <p className="ops-flag bad">{error}</p>
  if (!trace) return <p className="ops-muted">Loading the trace…</p>
  const t0 = frames[0]?.t ?? 0, t = frames[index]?.t ?? 0
  return <div className="ops-replay">
    <canvas ref={canvas} aria-label="Skeleton replay of the session" />
    <div className="ops-actions">
      <button onClick={() => { if (index >= frames.length - 1) setIndex(0); setPlaying(p => !p) }}>{playing ? 'Pause' : 'Play'}</button>
      <input type="range" min={0} max={Math.max(0, frames.length - 1)} value={index} onChange={e => { setPlaying(false); setIndex(Number(e.target.value)) }} aria-label="Replay position" />
      <span className="ops-muted">{((t - t0) / 1000).toFixed(1)} s · frame {index + 1}/{frames.length}{trace.step > 1 ? ` (every ${trace.step})` : ''}</span>
    </div>
  </div>
}
