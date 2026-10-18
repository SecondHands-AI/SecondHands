import { useState, useSyncExternalStore } from 'react'
import { cameraStore } from './cameraSocket'
import { downloadText, fileStem } from './download'

interface Props {
  label: string
  setLabel: (label: string) => void
  running: boolean
}

/** Camera-mode controls: privacy note, role label, camera choice, and the downloads. */
export default function CameraPanel({ label, setLabel, running }: Props) {
  const camera = useSyncExternalStore(cameraStore.subscribe, cameraStore.get)
  const [stopwatch, setStopwatch] = useState('')
  const result = camera.result
  const stem = result ? fileStem(result.protocol, result.participantLabel, result.startedAt) : ''
  const stopwatchS = stopwatch.trim() === '' ? null : Number(stopwatch)
  const stopwatchValid = stopwatchS === null || (Number.isFinite(stopwatchS) && stopwatchS > 0)

  const saveSummary = () => {
    if (!result) return
    const summary = { ...result.summary, stopwatch_s: stopwatchValid ? stopwatchS : null, trace_file: `${stem}.trace.jsonl` }
    downloadText(`${stem}.summary.json`, JSON.stringify(summary, null, 2) + '\n', 'application/json')
  }
  const saveTrace = () => {
    if (result) downloadText(`${stem}.trace.jsonl`, result.trace, 'application/x-ndjson')
  }

  return <section className="card camera-panel" aria-label="Camera mode">
    <p className="flag ok" role="note"><b>Camera mode (beta).</b> Pose estimation runs entirely in this browser. No video, keypoints or results are uploaded anywhere; you choose what to download and share. Supports the 5x sit-to-stand test.</p>
    {camera.status && <p className="flag" role="status">{camera.status}</p>}
    <div className="camera-fields">
      <label>Role label <input value={label} disabled={running} maxLength={12} placeholder="P-B" onChange={e => setLabel(e.target.value)} /></label>
      <label>Camera <select value={camera.facing} disabled={running} onChange={e => cameraStore.setFacing(e.target.value as 'user' | 'environment')}>
        <option value="user">Front (selfie)</option>
        <option value="environment">Back</option>
      </select></label>
    </div>
    <p className="sub small">Place the device so your whole body, head to feet, is in view from the front, with the chair facing the camera. Use role labels only, never names.</p>
    {result && !running && <div className="camera-result">
      <p><b>Session finished:</b> {String(result.summary.reps)} stands, {result.frames} frames{result.summary.score && (result.summary.score as { total_s?: number | null }).total_s != null ? `, ${(result.summary.score as { total_s: number }).total_s} s for five stands` : ''}.</p>
      <label>Stopwatch time in seconds (optional) <input inputMode="decimal" value={stopwatch} placeholder="e.g. 11.4" onChange={e => setStopwatch(e.target.value)} aria-invalid={!stopwatchValid} /></label>
      <div className="home-actions">
        <button type="button" className="primary" onClick={saveTrace} disabled={!result.trace}>Download trace (.jsonl)</button>
        <button type="button" onClick={saveSummary} disabled={!stopwatchValid}>Download summary (.json)</button>
      </div>
      <p className="sub small">Send this file to the team to add to the dataset (both files if you can). File names: <code>{stem}.trace.jsonl</code> and <code>{stem}.summary.json</code>.</p>
    </div>}
  </section>
}
