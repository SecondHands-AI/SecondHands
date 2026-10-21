import { useEffect, useState } from 'react'
import CameraSelect from '../shared/CameraSelect'
import { REPLAY } from '../replay'
import ClassifierPanel from './ClassifierPanel'
import Overlay from './Overlay'
import RepTable from './RepTable'
import SessionList from './SessionList'
import ThresholdEditor from './ThresholdEditor'
import { CourseEditor } from './WalkResult'
import { allFlags, formatSeconds, isTimedProtocol, isWalkingProtocol, median, metricsFor, qualityStatus, repRows, targetReps, totalTimeMs } from './messages'
import type { TrackerControls } from './useTrackerSession'
import type { ProtocolInfo, StartOptions } from './types'

interface Props {
  controls: TrackerControls
  options: StartOptions
  setOptions: (options: StartOptions) => void
  protocols: ProtocolInfo[]
  /** Static build: the browser camera the pose comes from, behind the skeleton. */
  stream?: MediaStream | null
}

const PHASES: Record<string, string[]> = {
  chair_stand: ['seated', 'rising', 'standing', 'sitting'],
  squat: ['standing', 'down', 'bottom', 'up'],
  gait: ['ready', 'walking', 'finished'],
  tug: ['seated', 'rising', 'walking_out', 'turn', 'walking_back', 'sitting'],
  step_test: ['ready', 'stepping', 'resting', 'done'],
  'balance-sbs': ['ready', 'holding', 'done'],
  balance: ['ready_right', 'holding_right', 'ready_left', 'holding_left', 'done'],
}

/** The clinician's view: overlay, measurements, per-rep table, flags, thresholds, baseline, notes, sessions. */
export default function ClinicView({ controls, options, setOptions, protocols, stream = null }: Props) {
  const { state, start, stop, setThresholds, cue, markBaseline, note } = controls
  const running = state.connection === 'running'
  const busy = running || state.connection === 'connecting' || state.connection === 'stopping'
  const protocol = protocols.find(p => p.id === options.protocol) ?? null
  const thresholds = state.session?.thresholds ?? options.thresholds ?? protocol?.thresholds ?? null
  const exercise = state.session?.exercise ?? protocol?.exercise ?? 'chair_stand'
  const walking = isWalkingProtocol(state) || exercise === 'gait' || exercise === 'tug'
  const baseCourse = state.session?.course ?? protocol?.course ?? null
  const course = baseCourse ? { ...baseCourse, ...(state.session ? {} : options.course ?? {}) } : null
  const rows = repRows(state)
  const quality = qualityStatus(state)
  const flags = allFlags(state)
  const target = targetReps(state) ?? protocol?.target_reps ?? null
  const liveMedian = median(state.inferenceMs)
  const [noteText, setNoteText] = useState('')
  const [noteSaved, setNoteSaved] = useState('')
  const [referenceText, setReferenceText] = useState('')
  const [referenceSaved, setReferenceSaved] = useState('')
  useEffect(() => { setNoteText(''); setNoteSaved(''); setReferenceText(''); setReferenceSaved('') }, [state.lastStoredId])
  const summaryTotal = state.summary?.score?.total_s
  const liveTotalMs = totalTimeMs(state)
  const appTotalS = typeof summaryTotal === 'number' ? summaryTotal : liveTotalMs == null ? null : liveTotalMs / 1000
  const saveReference = () => {
    const seconds = Number(referenceText)
    if (!state.lastStoredId) { setReferenceSaved(REPLAY ? 'Replays are not saved; run a test with My camera first.' : 'Stop and save a session first.'); return }
    if (!state.lastStoredId || !Number.isFinite(seconds) || seconds <= 0) { setReferenceSaved('Enter the stopwatch time in seconds.'); return }
    fetch(`/api/sessions/${state.lastStoredId}/reference`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ seconds }) })
      .then(response => {
        if (!response.ok) { setReferenceSaved('Reference not saved.'); return }
        const diff = appTotalS == null ? '' : ` App ${appTotalS.toFixed(2)} s, difference ${(appTotalS - seconds >= 0 ? '+' : '')}${(appTotalS - seconds).toFixed(2)} s.`
        setReferenceSaved(`Saved ${seconds.toFixed(2)} s.${diff}`)
      })
      .catch(() => setReferenceSaved('Reference not saved; is the service running?'))
  }
  const saveNote = () => {
    if (!state.lastStoredId) return
    note(noteText)
    fetch(`/api/sessions/${state.lastStoredId}/note`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ note: noteText }) })
      .then(response => setNoteSaved(response.ok ? 'Note saved.' : 'Note not saved.'))
      .catch(() => setNoteSaved('Note sent over the session socket.'))
  }
  const baseline = state.summary?.baseline ?? state.baseline
  const delta = state.summary?.baseline_delta
  const score = state.summary?.score as Record<string, unknown> | undefined
  // Protocols whose numbers are a generic metrics list rather than the chair-stand stats.
  const timed = walking || isTimedProtocol(state) || protocol?.exercise === 'step_test' || protocol?.exercise === 'balance'
  const metrics = timed ? metricsFor(state) : []
  const phaseKey = exercise === 'balance' && (state.session?.variant ?? protocol?.variant) === 'side-by-side' ? 'balance-sbs' : exercise

  return <section className="clinic">
    <div className="card controls-card">
      <div className="fields2">
        <label>Participant (role label)<input value={options.participant_label} disabled={busy} maxLength={32}
          onChange={e => setOptions({ ...options, participant_label: e.target.value })} /></label>
        <label>Protocol<select value={options.protocol} disabled={busy} onChange={e => setOptions({ ...options, protocol: e.target.value, thresholds: undefined, course: undefined })}>
          {(protocols.length ? protocols : [{ id: options.protocol, exercise: '', counter: '', target_reps: null, thresholds: {} }]).map(p => <option key={p.id} value={p.id}>{p.id}{p.target_reps ? ` · ${p.target_reps} stands` : p.window_s && p.exercise === 'step_test' ? ` · ${p.window_s} s` : p.threshold_s && p.exercise === 'balance' ? ` · hold ${p.threshold_s} s` : ''}</option>)}
        </select></label>
        <label>Camera<CameraSelect value={options.camera_index} disabled={busy}
          onChange={index => setOptions({ ...options, camera_index: index })} /></label>
        {!REPLAY && <label className="check-inline"><input type="checkbox" checked={Boolean(options.preview)} disabled={busy}
          onChange={e => setOptions({ ...options, preview: e.target.checked })} /> Stream service frames (slower)</label>}
        {REPLAY
          ? <label className="check-inline" title="The browser build keeps the 17 body points of every frame for the dataset download. Never video."><input type="checkbox" checked disabled /> Save movement trace (always on here; joints only, no video)</label>
          : <label className="check-inline" title="Saves the 17 body points of every frame to a trace file beside the database. Never video."><input type="checkbox" checked={Boolean(options.record_trace)} disabled={busy}
          onChange={e => setOptions({ ...options, record_trace: e.target.checked })} /> Save movement trace (joints only, no video)</label>}
      </div>
      <div className="row">
        <div className="actions">
          <button type="button" className="primary" disabled={busy || controls.inUse} title={controls.inUse ? 'The camera is in use by another session' : undefined} onClick={() => start(options)}>{state.connection === 'connecting' ? 'Starting…' : 'Start'}</button>
          {controls.inUse && !busy && <span className="pill warm">In use by someone else</span>}
          <button type="button" disabled={!running} onClick={stop}>Stop and save</button>
          {exercise === 'tug' && <button type="button" className="primary" disabled={!running || state.cueMs !== null || state.tugResult !== null} onClick={cue}>
            {state.cueMs !== null ? 'Go given' : 'Go (start cue)'}
          </button>}
          <button type="button" disabled={!state.lastStoredId || running} onClick={markBaseline}>Mark last session as baseline</button>
        </div>
        <RuntimeBadge state={state} liveMedian={liveMedian} />
      </div>
      {state.error && <p className="flag bad" role="alert">{state.error}</p>}
    </div>

    <div className="review-grid">
      <div className="main-column">
        <div className="card player">
          <Overlay pose={state.pose} preview={state.preview} stream={stream} hipTrace={state.hipTrace} running={running} />
        </div>
        <div className="card">
          <h3>Per-rep detail</h3>
          <RepTable rows={rows} />
        </div>
      </div>
      <div className="detail-column">
        <div className="card measurements">
          <div className="row"><h3>{options.protocol} · {exercise.replace('_', ' ')}{state.session ? ` · ${state.session.participant_label}` : ''}</h3>
            <span className={`pill ${quality === 'pass' ? '' : quality === 'pending' ? 'plain' : 'warm'}`}>quality: {quality}</span></div>
          {timed
            ? <div className="stats" aria-label="Measurements">
              {metrics.map(metric => <div className="stat" key={metric.label}><b>{metric.value}</b><span>{metric.label}</span></div>)}
              <div className="stat"><b>{state.pose?.angles.trunk_lean == null ? '—' : `${Math.round(state.pose.angles.trunk_lean)}°`}</b><span>trunk lean</span></div>
            </div>
            : <div className="stats">
              <div className="stat"><b>{state.reps}{target ? <small> / {target}</small> : null}</b><span>stands counted</span></div>
              <div className="stat"><b>{formatSeconds(totalTimeMs(state))}</b><span>{target ? 'first seat-off to last stand' : 'elapsed'}</span></div>
              <div className="stat"><b>{state.pose?.angles.leg_drop == null ? '—' : state.pose.angles.leg_drop.toFixed(2)}</b><span>leg drop (torso lengths)</span></div>
              <div className="stat"><b>{state.pose?.angles.trunk_lean == null ? '—' : `${Math.round(state.pose.angles.trunk_lean)}°`}</b><span>trunk lean</span></div>
              <div className="stat"><b>{state.pose?.angles.left_knee == null ? '—' : `${Math.round(state.pose.angles.left_knee)}°`}</b><span>left knee</span></div>
              <div className="stat"><b>{state.pose?.angles.right_knee == null ? '—' : `${Math.round(state.pose.angles.right_knee)}°`}</b><span>right knee</span></div>
            </div>}
          <div className="phases" aria-label="Phase">
            {(PHASES[phaseKey] ?? PHASES.chair_stand)!.map(phase => <span key={phase} className={state.phase === phase ? 'on' : ''}>{phase.replace('_', ' ')}</span>)}
          </div>
          <ClassifierPanel state={state} />
          <p className={`flag ${flags.length ? '' : 'ok'}`}>
            <b>{flags.length ? `Flags: ${flags.join(', ')}` : running ? 'No flags so far' : 'Waiting to start.'}</b>
            {' '}{state.cue || (state.shallowAttempts ? `${state.shallowAttempts} shallow attempt(s) not counted.` : '')}
          </p>
          {state.summary && timed && <p className="muted">
            Summary: {metrics.map(metric => `${metric.label} ${metric.value}`).join(', ')}, quality {state.summary.quality}.
            {score && 'reference' in score ? ` Reference: ${String((score.reference as Record<string, unknown>).comparison ?? (score.reference as Record<string, unknown>).classification)}.` : ''}
          </p>}
          {state.summary && !timed && <p className="muted">
            Summary: {state.summary.reps} reps, median cycle {formatSeconds(state.summary.median_rep_ms)}, form {state.summary.form_score ?? '—'},
            {score && 'total_s' in score ? ` 5xSTS total ${String(score.total_s)} s${score.above_threshold ? ' (above threshold)' : ''},` : ''}
            {score && 'window_s' in score ? ` CS-30 stands in window ${String(score.reps)},` : ''} quality {state.summary.quality}.
          </p>}
          <h3>Against baseline{baseline?.recorded ? ` · ${baseline.recorded}` : ''}</h3>
          {baseline ? <div className="stats">
            <div className="stat"><b>{baseline.reps ?? '—'} → {state.summary?.reps ?? state.reps}</b><span>reps{delta ? ` (${delta.reps >= 0 ? '+' : ''}${delta.reps})` : ''}</span></div>
            <div className="stat"><b>{baseline.total_s ?? '—'} → {score && 'total_s' in score ? String(score.total_s) : '—'}</b><span>total s</span></div>
            <div className="stat"><b>{baseline.form_score ?? '—'} → {state.summary?.form_score ?? '—'}</b><span>form score</span></div>
          </div> : <p className="muted">No baseline for this participant and protocol yet. Stop a session, then mark it as the baseline.</p>}
        </div>
        <div className="card">
          <h3>Thresholds · {options.protocol}</h3>
          {course && <CourseEditor course={course} running={running}
            onApply={next => running ? setThresholds(thresholds ?? {}, next) : setOptions({ ...options, course: next })} />}
          <ThresholdEditor thresholds={thresholds} running={running}
            onApply={values => running ? setThresholds(values) : setOptions({ ...options, thresholds: values })} />
        </div>
        <div className="card">
          <h3>Reference time</h3>
          <p className="muted">Time the test with a stopwatch, then enter it here. Each entry becomes a validation point in the export.</p>
          <div className="row">
            <label>Stopwatch time (s)<input type="number" inputMode="decimal" min={0} step={0.01} value={referenceText} disabled={!state.lastStoredId || running}
              onChange={e => setReferenceText(e.target.value)} placeholder="e.g. 9.75" /></label>
            <button type="button" disabled={!state.lastStoredId || running || !referenceText} onClick={saveReference}>Save reference</button>
          </div>
          <span className="muted">{referenceSaved || (state.lastStoredId ? `For session ${state.lastStoredId}` : 'Stop a session to add its reference time.')}</span>
        </div>
        <div className="card">
          <h3>Clinician note</h3>
          <textarea rows={4} value={noteText} onChange={e => setNoteText(e.target.value)} placeholder="Chair with arms, hands on lap, adapted reps…" disabled={!state.lastStoredId} />
          <div className="row">
            <button type="button" disabled={!state.lastStoredId} onClick={saveNote}>Save note to last session</button>
            <span className="muted">{noteSaved || (state.lastStoredId ? `Session ${state.lastStoredId}` : 'Stop a session to attach a note.')}</span>
          </div>
        </div>
      </div>
    </div>

    <div className="card">
      <SessionList refreshKey={state.lastStoredId ?? ''} highlight={state.lastStoredId} />
    </div>
  </section>
}

function RuntimeBadge({ state, liveMedian }: { state: TrackerControls['state']; liveMedian: number | null }) {
  const runtime = state.session?.runtime ?? state.summary?.runtime ?? 'service idle'
  const model = state.session?.model ?? state.summary?.model ?? ''
  const medianMs = state.summary?.median_inference_ms ?? liveMedian
  return <span className="runtime" aria-label="Runtime">
    <span className="pill">{runtime}{model ? ` · ${model}` : ''}</span>
    <span className="pill plain">{medianMs == null ? 'inference — ms' : `inference ${medianMs.toFixed(1)} ms median`}</span>
    {state.resources && <span className="pill plain" title="Process CPU and resident memory">
      cpu {Math.round(state.resources.process_cpu_percent)}% · {Math.round(state.resources.process_rss_mb)} MB
    </span>}
  </span>
}
