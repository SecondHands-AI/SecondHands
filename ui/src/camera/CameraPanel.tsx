import { useState, useSyncExternalStore } from 'react'
import { cameraStore } from './cameraSocket'
import { downloadText, fileStem } from './download'
import { engineStatus } from '../browser/engine'
import CameraSelect from '../shared/CameraSelect'

interface Props {
  label: string
  setLabel: (label: string) => void
  cameraIndex: number
  setCameraIndex: (index: number) => void
  running: boolean
}

/** Browser-camera controls: what runs where, role label, camera choice, and the downloads. */
export default function CameraPanel({ label, setLabel, cameraIndex, setCameraIndex, running }: Props) {
  const camera = useSyncExternalStore(cameraStore.subscribe, cameraStore.get)
  const loading = useSyncExternalStore(engineStatus.subscribe, engineStatus.get)
  const [stopwatch, setStopwatch] = useState('')
  const [saved, setSaved] = useState('')
  const result = camera.result
  const stem = result ? fileStem(result.protocol, result.participantLabel, result.startedAt) : ''
  const stopwatchS = stopwatch.trim() === '' ? null : Number(stopwatch)
  const stopwatchValid = stopwatchS === null || (Number.isFinite(stopwatchS) && stopwatchS > 0)

  const saveSummary = async () => {
    if (!result) return
    if (stopwatchValid && stopwatchS !== null) {
      // The same reference time Clinic's "Save reference" stores.
      await fetch(`/api/sessions/${result.sessionId}/reference`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ seconds: stopwatchS }) })
    }
    const summary = { ...result.summary, stopwatch_s: stopwatchValid ? stopwatchS : null, trace_file: `${stem}.trace.jsonl` }
    downloadText(`${stem}.summary.json`, JSON.stringify(summary, null, 2) + '\n', 'application/json')
  }
  const saveTrace = async () => {
    if (!result) return
    const response = await fetch(`/api/sessions/${result.sessionId}/trace.jsonl`)
    if (!response.ok) { setSaved('No trace was recorded for this session.'); return }
    downloadText(`${stem}.trace.jsonl`, await response.text(), 'application/x-ndjson')
  }

  return <section className="card camera-panel" aria-label="This browser">
    <p className="flag ok" role="note"><b>Runs in this browser.</b> Pose comes from MediaPipe in the browser instead of RTMPose on the Snapdragon NPU; counting, timing, scoring and storage are the same Python analysis engine as the laptop, running in WebAssembly. No video is kept and nothing is uploaded: sessions are saved in this browser only, under Clinic and Data and logs.</p>
    {(camera.status || loading) && <p className="flag" role="status">{camera.status || loading}</p>}
    <div className="camera-fields">
      <label>Role label <input value={label} disabled={running} maxLength={12} placeholder="P-B" onChange={e => setLabel(e.target.value)} /></label>
      <label>Camera <CameraSelect value={cameraIndex} disabled={running} onChange={setCameraIndex} /></label>
    </div>
    <p className="sub small">Place the device so your whole body, head to feet, is in view, as the test asks (from the front for the chair and balance tests, from the side for walking). Use role labels only, never names.</p>
    {result && !running && <div className="camera-result">
      <p><b>Session saved:</b> {result.protocol}, {String(result.summary.reps ?? 0)} counted, {result.frames} frames{result.summary.score && (result.summary.score as { total_s?: number | null }).total_s != null ? `, ${(result.summary.score as { total_s: number }).total_s} s` : ''}.</p>
      <label>Stopwatch time in seconds (optional) <input inputMode="decimal" value={stopwatch} placeholder="e.g. 11.4" onChange={e => setStopwatch(e.target.value)} aria-invalid={!stopwatchValid} /></label>
      <div className="home-actions">
        <button type="button" className="primary" onClick={() => void saveTrace()}>Download trace (.jsonl)</button>
        <button type="button" onClick={() => void saveSummary()} disabled={!stopwatchValid}>Download summary (.json)</button>
      </div>
      {saved && <p className="flag" role="status">{saved}</p>}
      <p className="sub small">To add this session to the team dataset, send both files. File names: <code>{stem}.trace.jsonl</code> and <code>{stem}.summary.json</code>.</p>
    </div>}
  </section>
}
