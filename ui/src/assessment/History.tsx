import { useEffect, useState } from 'react'
import { api } from './api'
import type { Protocol, Summary } from './types'
import { seconds, sourceLabel } from './types'
import Icon from './Icon'
import { EmptyState, ErrorNotice } from './Visuals'
import { Metric } from './Review'

export default function History({ refreshKey }: { refreshKey: string }) {
  const [sessions, setSessions] = useState<Summary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('all')
  const [participant, setParticipant] = useState('all')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    api.sessions().then(data => { if (!cancelled) setSessions(data) }).catch(reason => { if (!cancelled) setError(reason.message) }).finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [refreshKey, revision])
  const visible = sessions.filter(session => (filter === 'all' || session.source === filter) && (participant === 'all' || session.participant === participant))
  return <main id="main" className="sh-clinic-page">
    <div className="sh-page-heading"><div><p className="sh-eyebrow">YOUR LOCAL WORKSPACE</p><h1>A clearer picture, over time.</h1><p>Every attempt stays in the record. Open an assessment to review its evidence.</p></div><a className="sh-button" href="#patient"><Icon name="plus" />New check</a></div>
    <div className="sh-metric-strip"><Metric icon="file" value={sessions.length} label="saved attempts" /><Metric icon="check" value={sessions.filter(s => s.outcome === 'COMPLETE').length} label="complete attempts" /><Metric icon="person" value={new Set(sessions.map(s => s.participant)).size} label="participant labels" /><Metric icon="shield" value="Local" label="stored on this device" /></div>
    {error && <ErrorNotice message={error} />}
    <section className="sh-card sh-history-card"><div className="sh-history-toolbar"><div className="sh-filter-tabs" role="group" aria-label="Filter assessment source">{[['all', 'All assessments'], ['camera', 'Camera'], ['replay', 'Examples']].map(([value, label]) => <button key={value} aria-pressed={filter === value} className={filter === value ? 'selected' : ''} onClick={() => setFilter(value)}>{label}</button>)}</div><select aria-label="Filter participant" value={participant} onChange={event => setParticipant(event.target.value)}><option value="all">All participants</option>{[...new Set(sessions.map(s => s.participant))].sort().map(label => <option key={label}>{label}</option>)}</select><button className="sh-icon-button" aria-label="Refresh assessments" disabled={loading} onClick={() => setRevision(value => value + 1)}><Icon name="refresh" /></button></div>
      {loading ? <div className="sh-loading-line" role="status"><span className="sh-spinner" />Loading assessments…</div> : visible.length ? <div className="sh-table-wrap"><table className="sh-history-table"><thead><tr><th>Assessment</th><th>Source</th><th>Stands</th><th>Completion</th><th>Outcome</th><th>Review</th><th><span className="sh-sr-only">Open</span></th></tr></thead><tbody>{visible.map(session => <tr key={session.session_id}><td><a href={`#review/${session.session_id}`}><strong>{session.participant}</strong><small>{new Date(session.created_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</small></a>{session.baseline && <span className="sh-badge green">Baseline</span>}</td><td><span className={`sh-badge ${session.source === 'replay' ? 'amber' : ''}`}>{sourceLabel(session.source)}</span></td><td>{session.reps} / 5</td><td>{seconds(session.completion_ms)}</td><td><span className={`sh-outcome ${session.outcome === 'COMPLETE' ? 'complete' : ''}`}>{session.outcome.toLowerCase()}</span></td><td>{session.review_status === 'reviewed' ? 'Reviewed' : 'Pending'}</td><td><a className="sh-icon-button" href={`#review/${session.session_id}`} aria-label={`Review ${session.participant} from ${new Date(session.created_at).toLocaleString()}`}><Icon name="arrow" /></a></td></tr>)}</tbody></table></div> : <EmptyState title={sessions.length ? 'No assessments match these filters.' : 'Your first check starts here.'}><p>{sessions.length ? 'Choose another source or participant to see their attempts.' : 'Complete a camera check or try the synthetic example. Its measurements and review will appear here.'}</p><a href="#patient" className="sh-button secondary">Start a check<Icon name="arrow" /></a></EmptyState>}
    </section><div className="sh-history-note"><Icon name="shield" /><p>Images are retained only when recording is selected before a check. Synthetic examples are labelled throughout. Completion time is withheld for incomplete or invalid attempts.</p></div>
  </main>
}

export function ProtocolView() {
  const [protocols, setProtocols] = useState<Protocol[]>([])
  const [error, setError] = useState('')
  useEffect(() => { let cancelled = false; api.protocols().then(value => { if (!cancelled) setProtocols(value) }).catch(reason => { if (!cancelled) setError(reason.message) }); return () => { cancelled = true } }, [])
  return <main id="main" className="sh-clinic-page"><div className="sh-page-heading"><div><p className="sh-eyebrow">PROCEDURE & PROVENANCE</p><h1>A shared way to measure.</h1><p>The selected protocol is saved with every attempt.</p></div><span className="sh-badge amber">Clinical sign-off pending</span></div>
    {error && <ErrorNotice message={error} />}
    {!protocols.length && !error && <div className="sh-loading-line" role="status"><span className="sh-spinner" />Loading the active protocol…</div>}
    {protocols.map(protocol => <section className="sh-card sh-protocol-card" key={protocol.id}><div className="sh-panel-heading"><div><p className="sh-eyebrow">{protocol.id} · {protocol.version}</p><h2>{protocol.name}</h2></div><span className="sh-badge amber">{protocol.draft ? 'Draft' : 'Versioned protocol'}</span></div><div className="sh-protocol-body"><div><h3>Timing and procedure</h3><p><strong>{protocol.timing}.</strong> Count {protocol.target_reps} completed stands. Tracking loss never pauses the clock.</p><ol>{protocol.instructions.map(instruction => <li key={instruction}>{instruction}</li>)}</ol><div className="sh-notice amber"><Icon name="info" /><span>The procedure, adaptations, and clinical tolerances still need clinician approval. These settings support development and are not a clinical standard.</span></div></div><div><h3>Versioned engineering settings</h3><dl className="sh-thresholds">{Object.entries(protocol.thresholds).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value}</dd></div>)}</dl><p className="sh-small sh-muted">These are the values returned by the service. Updating a protocol requires new references for a new attempt.</p></div></div></section>)}
    <section className="sh-card sh-protocol-explanation"><h2>What each result means</h2><div className="sh-protocol-outcomes">{[['Complete', 'The fifth stand was observed with usable timing.'], ['Incomplete', 'The attempt did not reach a valid fifth stand.'], ['Interrupted', 'The check was stopped or its connection ended.'], ['Invalid', 'An observation gap or another quality issue prevents a precise completion time.']].map(([label, text]) => <div key={label}><strong>{label}</strong><p>{text}</p></div>)}</div><p className="sh-small sh-muted">Outcome, measurement quality, and clinician review are separate parts of the assessment. Editing a review does not change the original automatic result.</p></section>
  </main>
}
