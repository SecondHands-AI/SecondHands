import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import type { Assessment, Review as ReviewData } from './types'
import { atTime, seconds, sourceLabel, timeLabel } from './types'
import type { AssessmentController } from './useAssessment'
import Icon from './Icon'
import { CameraStage, EmptyState, ErrorNotice, EvidencePicture, FeatureChart, ReferenceCards, Skeleton } from './Visuals'

export function LiveReview({ controller: c }: { controller: AssessmentController }) {
  const frame = c.pose
  return <main id="main" className="sh-clinic-page"><div className="sh-page-heading"><div><p className="sh-eyebrow">CURRENT ASSESSMENT</p><h1>Movement, as it happens.</h1><p>The patient view and this view share one capture session.</p></div><a className="sh-button secondary" href="#patient"><Icon name="person" />Back to patient view</a></div>
    {c.error && <ErrorNotice message={c.error} />}
    <div className="sh-metric-strip"><Metric icon="chair" value={frame?.reps ?? 0} label="completed stands" /><Metric icon="clock" value={seconds(frame?.elapsed_ms)} label="observed elapsed time" /><Metric icon="eye" value={frame?.quality.valid ? 'Visible' : 'Waiting'} label="measurement quality" /><Metric icon="chart" value={frame ? `${frame.inference_ms.toFixed(0)} ms` : '—'} label="inference time" /></div>
    <div className="sh-review-grid"><div><section className="sh-card sh-player"><CameraStage pose={frame} active={c.active} source={c.options?.source} overlay /><div className="sh-player-caption"><span className="sh-badge green">{c.state === 'running' ? frame?.phase || 'Waiting' : 'Reference setup'}</span><span>{frame?.runtime || 'Loading runtime'} · {frame?.model || 'loading model'}</span></div></section><section className="sh-card"><div className="sh-panel-heading"><h2>Hip height through the session</h2><span className="sh-small">Live measurements</span></div><FeatureChart trace={c.trace} cursor={frame?.elapsed_ms ?? 0} duration={Math.max(frame?.elapsed_ms ?? 0, 15000)} onSeek={() => {}} /></section></div><aside><section className="sh-card"><div className="sh-panel-heading"><h2>Today’s references</h2></div><ReferenceCards references={c.references} compact /></section><section className="sh-card sh-runtime-card"><p className="sh-eyebrow">MEASUREMENT SOURCE</p><h2>{c.options?.source === 'replay' ? 'Synthetic replay' : 'Local camera'}</h2><p>{c.options?.source === 'replay' ? 'Generated landmarks exercise the same backend rules. These are not patient measurements.' : 'Pose is processed by the local Python service. The browser displays its phase, counts, and timing.'}</p><dl><div><dt>Left knee</dt><dd>{frame?.angles.left_knee == null ? 'Unavailable' : `${frame.angles.left_knee.toFixed(1)}°`}</dd></div><div><dt>Right knee</dt><dd>{frame?.angles.right_knee == null ? 'Unavailable' : `${frame.angles.right_knee.toFixed(1)}°`}</dd></div><div><dt>Trunk lean</dt><dd>{frame?.angles.trunk_lean == null ? 'Unavailable' : `${frame.angles.trunk_lean.toFixed(1)}°`}</dd></div></dl><p className="sh-small sh-muted">Projected angles describe this camera view. Clinical interpretation remains with the clinician.</p></section></aside></div>
  </main>
}

export function Metric({ icon, value, label }: { icon: string; value: string | number; label: string }) {
  return <div className="sh-metric"><Icon name={icon} size={27} /><div><strong>{value}</strong><span>{label}</span></div></div>
}

export default function Review({ id, onDeleted, onDirty }: { id: string; onDeleted: () => void; onDirty: (dirty: boolean) => void }) {
  const [record, setRecord] = useState<Assessment | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let cancelled = false
    setLoading(true); setError(''); setRecord(null)
    api.session(id).then(data => { if (!cancelled) setRecord(data) }).catch(reason => { if (!cancelled) setError(reason.message) }).finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [id])
  if (loading) return <main id="main" className="sh-clinic-page"><div className="sh-loading-line" role="status"><span className="sh-spinner" />Loading your local assessment…</div></main>
  if (!record) return <main id="main" className="sh-clinic-page">{error && <ErrorNotice message={error} />}<EmptyState title="This assessment could not be opened."><p>It may have been deleted, or the local service may be unavailable.</p><a className="sh-button secondary" href="#history">Back to assessments</a></EmptyState></main>
  return <ReviewRecord key={record.session_id} record={record} onUpdate={setRecord} onDeleted={onDeleted} onDirty={onDirty} />
}

function ReviewRecord({ record, onUpdate, onDeleted, onDirty }: { record: Assessment; onUpdate: (record: Assessment) => void; onDeleted: () => void; onDirty: (dirty: boolean) => void }) {
  const [cursor, setCursor] = useState(record.trace[0]?.t_ms ?? 0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [overlay, setOverlay] = useState(true)
  const [review, setReview] = useState<ReviewData>(record.review)
  const [dirty, setDirty] = useState(false)
  const editRevision = useRef(0)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [manual, setManual] = useState('')
  const [addingManual, setAddingManual] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const duration = Math.max(record.elapsed_ms, record.trace.at(-1)?.t_ms ?? 0, 1)
  const maxGap = record.protocol.thresholds.max_gap_ms ?? 500
  const point = atTime(record.trace, cursor, maxGap)
  const stands = record.events.filter(event => event.phase === 'standing')
  const qualityEvents = record.observations.filter(event => event.kind === 'quality')
  const pendingCount = record.observations.filter(event => !review.decisions[event.id]).length
  const currentRep = [...stands].reverse().find(event => event.t_ms <= cursor)?.rep ?? 0
  const frames = record.recording?.format === 'frames'
  const hasVideo = Boolean(record.recording && !frames)
  const retainedReferences = record.references.some(reference => Boolean(reference.image_url))
  const pendingManual = addingManual && Boolean(manual.trim())
  useEffect(() => { onDirty(dirty || pendingManual); return () => onDirty(false) }, [dirty, pendingManual, onDirty])
  const seek = (t: number) => {
    const next = Math.max(0, Math.min(duration, t)); setCursor(next)
    if (video.current && Math.abs(video.current.currentTime * 1000 - next) > 100) video.current.currentTime = next / 1000
  }
  useEffect(() => {
    if (!playing || hasVideo) return
    let handle: number
    let last = performance.now()
    const tick = (now: number) => {
      const delta = (now - last) * speed; last = now
      setCursor(previous => Math.min(duration, previous + delta))
      handle = requestAnimationFrame(tick)
    }
    handle = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(handle)
  }, [playing, speed, duration, hasVideo])
  useEffect(() => { if (cursor >= duration) setPlaying(false) }, [cursor, duration])
  useEffect(() => {
    if (!video.current) return
    video.current.playbackRate = speed
    if (playing) video.current.play().catch(() => { setPlaying(false); setError('Playback could not start. Try playing again.') })
    else video.current.pause()
  }, [playing, speed])
  useEffect(() => {
    if (!dirty && !pendingManual) return
    const prevent = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', prevent)
    return () => window.removeEventListener('beforeunload', prevent)
  }, [dirty, pendingManual])
  const edit = (next: ReviewData) => { editRevision.current++; setReview(next); setDirty(true); setMessage('') }
  const save = async () => {
    if (pendingManual) { setError('Add or cancel the observation you are writing before saving the review.'); return }
    const revision = editRevision.current
    setSaving(true); setError(''); setMessage('')
    try {
      const next = await api.review(record.session_id, review); onUpdate(next)
      const unchanged = revision === editRevision.current
      setDirty(!unchanged); setMessage(unchanged ? 'Review saved on this device.' : 'Earlier changes saved. Your newer edits are still unsaved.')
    }
    catch (reason) { setError((reason as Error).message) } finally { setSaving(false) }
  }
  const exportReport = async () => {
    if (pendingManual) { setError('Add or cancel the observation you are writing before exporting the review.'); return }
    const revision = editRevision.current
    setError(''); setSaving(true)
    try {
      if (dirty) { const next = await api.review(record.session_id, review); onUpdate(next); setDirty(revision !== editRevision.current) }
      await api.export(record.session_id); setMessage('Report downloaded. Images are not included.')
    } catch (reason) { setError((reason as Error).message) } finally { setSaving(false) }
  }
  const markBaseline = async () => {
    setError('')
    try { await api.baseline(record.session_id); onUpdate(await api.session(record.session_id)); setMessage('Baseline saved for this participant and protocol.') }
    catch (reason) { setError((reason as Error).message) }
  }
  const remove = async () => {
    setDeleting(true); setError('')
    try { await api.remove(record.session_id); deleteDialog.current?.close(); onDeleted() }
    catch (reason) { setError((reason as Error).message); deleteDialog.current?.close() } finally { setDeleting(false) }
  }
  const baselineDelta = record.baseline_summary?.completion_ms != null && record.completion_ms != null
    ? record.completion_ms - record.baseline_summary.completion_ms : null

  return <main id="main" className="sh-clinic-page">
    <div className="sh-breadcrumbs"><a href="#history">Assessments</a><span>/</span><span>{record.participant}</span><span>/</span><span>Movement review</span></div>
    <div className="sh-page-heading"><div><p className="sh-eyebrow">FIVE-TIMES SIT-TO-STAND</p><h1>Every movement, in context.</h1><p>{new Date(record.created_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}<span className="sh-dot-separator">·</span>{record.protocol.timing}<span className="sh-dot-separator">·</span><a href="#protocol">Draft protocol</a></p></div><button className="sh-button secondary" disabled={saving} onClick={exportReport}><Icon name="download" />Export review</button></div>
    {record.source === 'replay' && <div className="sh-notice amber"><Icon name="info" /><span><strong>Synthetic replay.</strong> These measurements test the application. They are not a patient result.</span></div>}
    {error && <ErrorNotice message={error} onDismiss={() => setError('')} />}
    <div className="sh-review-status"><span className={`sh-badge ${record.outcome === 'COMPLETE' ? 'green' : 'amber'}`}>{record.outcome.toLowerCase()}</span><span className="sh-badge">{sourceLabel(record.source)}</span><span className="sh-small sh-muted">{record.runtime} · {record.model}</span><span className="sh-badge sh-ml-auto">{dirty ? 'Unsaved changes' : record.review_status === 'reviewed' ? 'Review saved' : 'Awaiting review'}</span></div>
    <div className="sh-metric-strip"><Metric icon="chair" value={record.reps} label="completed stands" /><Metric icon="clock" value={seconds(record.completion_ms)} label={record.completion_ms == null ? 'completion time unavailable' : 'cue to fifth stand'} /><Metric icon="file" value={pendingCount} label="observations to review" /><Metric icon="eye" value={qualityEvents.length} label="quality observations" /></div>
    {record.outcome !== 'COMPLETE' && record.reasons.length > 0 && <div className="sh-notice amber"><Icon name="alert" /><span>{record.reasons.join(' ')}<br /><small>Observed elapsed time: {seconds(record.elapsed_ms)}. This is separate from a valid completion time.</small></span></div>}
    <div className="sh-review-grid"><div className="sh-review-primary">
      <section className="sh-card sh-player" aria-label="Synchronized assessment playback">
        <div className="sh-player-heading"><h2>Movement playback</h2><label className="sh-inline-toggle"><input type="checkbox" checked={overlay} onChange={event => setOverlay(event.target.checked)} />Pose overlay</label></div>
        <div className="sh-review-stage">
          <div className="sh-view-label"><span>{frames ? 'Recorded frame sequence' : hasVideo ? 'Recorded assessment' : record.source === 'replay' ? 'Synthetic pose evidence' : retainedReferences ? 'Reference images only' : 'No imagery retained'}</span><span className="sh-badge">{point?.phase ?? 'Before first observation'}</span></div>
          {frames ? point ? <EvidencePicture frameId={point.frame_id} src={`/api/sessions/${encodeURIComponent(record.session_id)}/frame?t_ms=${point.t_ms}`} joints={point.keypoints ?? []} overlay={overlay} label={`Recorded evidence at ${seconds(point.t_ms)}`} /> : <div className="sh-camera-message"><Icon name="eye" size={38} /><h3>No observation at this time.</h3><p>The recording has no current measurement here. Move the playback cursor to an observed frame.</p></div>
            : hasVideo ? <div className="sh-review-image"><video ref={video} src={record.recording!.url} playsInline onTimeUpdate={event => setCursor(event.currentTarget.currentTime * 1000)} onEnded={() => setPlaying(false)} />{overlay && point?.keypoints && <Skeleton joints={point.keypoints} />}</div>
              : point?.keypoints?.length ? <div className="sh-replay-stage"><div className="sh-replay-grid" /><div className="sh-frame" style={{ aspectRatio: '4 / 3' }}><Skeleton joints={point.keypoints} /></div></div>
                : <div className="sh-camera-message"><Icon name="shield" size={38} /><h3>{record.source === 'replay' ? 'Generated movement record' : retainedReferences ? 'No timed frames were recorded.' : 'Images were not saved.'}</h3><p>{record.source === 'replay' ? 'Inspect the derived trace and repetition events below.' : retainedReferences ? 'The attempt ended before timed frames were saved. Its accepted reference images remain available alongside this view.' : 'The derived measurements remain available below. Image retention requires consent before a check.'}</p></div>}
          {point && !point.valid && <div className="sh-quality-message"><Icon name="eye" />Measurement unavailable at this moment</div>}
        </div>
        <div className="sh-player-controls"><button className="sh-icon-button solid" aria-label={playing ? 'Pause playback' : 'Play assessment'} onClick={() => { if (cursor >= duration) seek(0); setPlaying(value => !value) }}><Icon name={playing ? 'pause' : 'play'} /></button><span className="sh-time">{timeLabel(cursor)} <span>/ {timeLabel(duration)}</span></span><input type="range" aria-label="Playback time" min={0} max={duration} step={50} value={cursor} onChange={event => seek(Number(event.target.value))} /><select aria-label="Playback speed" value={speed} onChange={event => setSpeed(Number(event.target.value))}><option value={.5}>0.5×</option><option value={1}>1×</option><option value={1.5}>1.5×</option><option value={2}>2×</option></select></div>
        <div className="sh-rep-segments">{stands.length ? stands.map(event => <button key={event.id} className={currentRep === event.rep ? 'selected' : ''} onClick={() => seek(event.t_ms)}>Stand {event.rep}<small>{seconds(event.t_ms)}</small></button>) : <p className="sh-small sh-muted">No completed stands detected in this attempt.</p>}</div>
        <p className="sh-player-footnote">One cursor links the source evidence, feature trace, and repetition events. Gaps remain unavailable.</p>
      </section>
      <section className="sh-card"><div className="sh-panel-heading"><div><h2>Hip height through the session</h2><p>Relative to today’s accepted positions</p></div><span className="sh-badge">{point?.valid && point.relative_hip_height != null ? `${point.relative_hip_height.toFixed(2)} rel.` : 'Unavailable'}</span></div><FeatureChart maxGap={maxGap} trace={record.trace} duration={duration} cursor={cursor} onSeek={seek} /><div className="sh-event-lanes">{(['movement', 'quality'] as const).map(kind => <div key={kind}><span>{kind === 'movement' ? 'Movement' : 'Visibility'}</span><div className="sh-event-lane">{record.observations.filter(event => event.kind === kind).map(event => <button key={event.id} title={`${event.title} at ${seconds(event.t_ms)}`} aria-label={`Seek to ${event.title} at ${seconds(event.t_ms)}`} style={{ left: `${Math.min(98, event.t_ms / duration * 100)}%`, width: `${Math.max(1.5, ((event.end_ms ?? event.t_ms) - event.t_ms) / duration * 100)}%` }} onClick={() => seek(event.t_ms)} />)}</div></div>)}</div></section>
      <section className="sh-card"><div className="sh-panel-heading"><h2>Repetition details</h2><span className="sh-small sh-muted">Automatic rules · seconds</span></div><div className="sh-table-wrap"><table><thead><tr><th>Stand</th><th>Endpoint</th><th>Rise</th><th>Return</th><th>Source</th></tr></thead><tbody>{stands.map(event => {
        const returned = record.events.find(item => item.phase === 'seated' && item.rep === event.rep && item.t_ms > event.t_ms)
        return <tr key={event.id} className={currentRep === event.rep ? 'selected' : ''}><td><button className="sh-table-link" onClick={() => seek(event.t_ms)}>Stand {event.rep}</button></td><td>{seconds(event.t_ms)}</td><td>{seconds(event.rise_ms)}</td><td>{returned ? seconds(returned.duration_ms) : '—'}</td><td><span className="sh-small">Rules</span></td></tr>
      })}</tbody></table>{!stands.length && <p className="sh-table-empty">No completed stands. The attempt remains in the record.</p>}</div></section>
      {record.baseline_summary && <section className="sh-card sh-baseline"><Icon name="chart" size={28} /><div><h2>Compared with the baseline</h2><p>{baselineDelta == null ? 'Both attempts need a valid completion time to compare.' : `${seconds(Math.abs(baselineDelta))} ${baselineDelta > 0 ? 'longer' : baselineDelta < 0 ? 'shorter' : 'difference'} than the baseline for this participant.`}</p><small>This is a descriptive comparison, not a clinical interpretation.</small></div><a className="sh-button secondary small" href={`#review/${record.baseline_summary.session_id}`}>View baseline</a></section>}
    </div><aside className="sh-review-detail">
      <section className="sh-card"><div className="sh-panel-heading"><h2>Today’s references</h2><span className="sh-small sh-muted">Same setup</span></div><ReferenceCards references={record.references} compact /><p className="sh-card-note">Compare sitting endpoints with the sitting reference, and standing endpoints with the standing reference.</p></section>
      <section className="sh-card"><div className="sh-panel-heading"><h2>Observations</h2><span className={`sh-badge ${pendingCount ? 'amber' : ''}`}>{pendingCount} pending</span></div><div className="sh-observations">{record.observations.map(event => <article key={event.id} className={`sh-observation ${event.kind}`}><button className="sh-observation-seek" onClick={() => seek(event.t_ms)}><Icon name={event.kind === 'quality' ? 'eye' : 'alert'} /><span><strong>{event.title}</strong><small>{seconds(event.t_ms)}{event.rep ? ` · Stand ${event.rep}` : ''} · {event.kind === 'quality' ? 'Measurement quality' : 'Movement'}</small></span><Icon name="arrow" size={15} /></button><p>{event.description}</p><div className="sh-observation-actions">{(['confirmed', 'dismissed'] as const).map(decision => <button key={decision} className={`sh-button small ${review.decisions[event.id] === decision ? '' : 'secondary'}`} aria-pressed={review.decisions[event.id] === decision} onClick={() => { const decisions = { ...review.decisions }; if (decisions[event.id] === decision) delete decisions[event.id]; else decisions[event.id] = decision; edit({ ...review, decisions }) }}>{decision === 'confirmed' ? 'Confirm' : 'Dismiss'}</button>)}</div></article>)}
        {!record.observations.length && <div className="sh-no-observations"><Icon name="check" /><p>No automatic observations were raised.</p><small>This does not establish normal movement.</small></div>}
        {review.manual_observations.map(observation => <article className="sh-observation manual" key={observation.id}><button className="sh-observation-seek" onClick={() => seek(observation.t_ms)}><Icon name="file" /><span><strong>Manual observation</strong><small>{seconds(observation.t_ms)} · Clinician note</small></span></button><p>{observation.text}</p><button className="sh-button quiet small" onClick={() => edit({ ...review, manual_observations: review.manual_observations.filter(item => item.id !== observation.id) })}>Remove note</button></article>)}
        {addingManual ? <form className="sh-manual-form" onSubmit={event => { event.preventDefault(); if (!manual.trim()) return; edit({ ...review, manual_observations: [...review.manual_observations, { id: crypto.randomUUID(), t_ms: cursor, text: manual.trim() }] }); setManual(''); setAddingManual(false) }}><label className="sh-field">Observation at {seconds(cursor)}<textarea autoFocus maxLength={400} rows={3} value={manual} onChange={event => setManual(event.target.value)} placeholder="Describe what you can observe…" required /></label><div className="sh-row"><button className="sh-button small" type="submit">Add observation</button><button className="sh-button quiet small" type="button" onClick={() => setAddingManual(false)}>Cancel</button></div></form> : <button className="sh-button secondary sh-wide small" onClick={() => setAddingManual(true)}><Icon name="plus" size={16} />Add an observation at {seconds(cursor)}</button>}
      </div></section>
      <section className="sh-card sh-notes"><h2>Clinician notes</h2><label className="sh-field"><span>Context, limitations, and follow-up</span><textarea rows={5} maxLength={2000} value={review.notes} onChange={event => edit({ ...review, notes: event.target.value })} placeholder="Add your observations about this attempt…" /></label><div className="sh-row"><span className="sh-small sh-muted">{dirty ? 'Unsaved changes' : record.review_status === 'reviewed' ? 'Saved locally' : 'No review saved'}</span><button className="sh-button small" disabled={saving} onClick={save}>{saving ? 'Saving…' : 'Save review'}</button></div><p className="sh-small sh-muted">Review edits are kept separately from the original measurements.</p></section>
      <p className="sh-clinical-note">Observations describe movement and visibility. They are not a diagnosis. The protocol and interpretation remain clinician owned.</p>
    </aside></div>
    <div className="sh-record-actions"><button className="sh-button secondary small" disabled={record.outcome !== 'COMPLETE' || !record.quality.valid || record.baseline} onClick={markBaseline}><Icon name="chart" size={16} />{record.baseline ? 'Current baseline' : 'Use as baseline'}</button><button className="sh-button danger small" onClick={() => deleteDialog.current?.showModal()}><Icon name="trash" size={16} />Delete assessment</button><span className="sh-small sh-muted">Exports contain measurements and review notes. Imagery stays on this device.</span></div>
    {message && <div className="sh-toast" role="status"><Icon name="check" />{message}<button className="sh-icon-button" aria-label="Dismiss notification" onClick={() => setMessage('')}><Icon name="close" /></button></div>}
    <dialog ref={deleteDialog} className="sh-dialog"><p className="sh-eyebrow">DELETE LOCAL ASSESSMENT</p><h2>Remove this assessment?</h2><p>This deletes the saved attempt, its review, and its linked images from this device. Downloaded exports are separate files.</p><div className="sh-row"><button className="sh-button secondary" disabled={deleting} onClick={() => deleteDialog.current?.close()}>Keep assessment</button><button className="sh-button danger" disabled={deleting} onClick={remove}>{deleting ? 'Deleting…' : 'Delete assessment'}</button></div></dialog>
  </main>
}
