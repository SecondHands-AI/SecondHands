import { useState } from 'react'
import CameraPreview from './CameraPreview'
import BrandLogo from '../shared/BrandLogo'
import CameraSelect from '../shared/CameraSelect'
import SignalReadings from './SignalReadings'
import MappingEditor from './MappingEditor'
import ExperimentPanel from './ExperimentPanel'
import TriggerHistory from './TriggerHistory'
import { useDashboard } from './useDashboard'

export default function RecognitionDashboard() {
  const [camera, setCamera] = useState(0)
  const { status, frame, comparison, error, connecting, connected, loadMs, start, stop, command } = useDashboard()
  return <main className="dashboard">
    <header className="header">
      <div><BrandLogo size={30} suffix="Exploration" /><h1>Movement into possibility.</h1><p>Inspect facial movements, try hand gestures, and compose a simulated command. <a href="/tracker">Open the movement tracker</a> for the Home and Clinic views.</p></div>
      <div className="controls">
        <label>Camera <CameraSelect value={camera} onChange={setCamera} disabled={connected || connecting} /></label>
        <button className="primary" disabled={connected || connecting} onClick={() => start(camera)}>{connecting ? 'Starting…' : 'Start camera'}</button>
        <button disabled={!connected && !connecting} onClick={stop}>Stop</button>
      </div>
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="grid">
      <CameraPreview frame={frame} />
      <SignalReadings frame={frame} loadMs={loadMs} />
      <MappingEditor connected={connected} calibration={status?.calibration ?? null} activeVersion={status?.mapping_version}
        onApply={(mapping, simulate) => command({ type: 'configure', mapping, simulate })} onCancel={() => command({ type: 'cancel' })} />
      <TriggerHistory status={status} frame={frame} />
      <ExperimentPanel status={status} comparison={comparison} hasFrame={!!frame}
        onCalibrate={label => command({ type: 'calibrate', label })} onCompare={() => command({ type: 'compare' })} />
    </div>
    <footer>One participant, one visible hand for command experiments. Frame observations are not proof of intent. Calibration and snapshots are cleared on session end.</footer>
  </main>
}
