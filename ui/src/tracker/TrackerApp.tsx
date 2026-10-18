import { useEffect, useState } from 'react'
import ClinicView from './ClinicView'
import HomeView from './HomeView'
import { useTrackerSession } from './useTrackerSession'
import type { ProtocolInfo, StartOptions } from './types'
import './tracker.css'
import BrandLogo from '../shared/BrandLogo'
import HardwareGauge from '../shared/HardwareGauge'
import { REPLAY } from '../replay'

type Mode = 'home' | 'clinic'

function initialMode(): Mode {
  if (location.hash === '#clinic') return 'clinic'
  if (location.hash === '#home') return 'home'
  try { return localStorage.getItem('sh-tracker-mode') === 'clinic' ? 'clinic' : 'home' } catch { return 'home' }
}

/** Mode switch between the Home view and the Clinic view; both read one session. */
export default function TrackerApp() {
  const [mode, setMode] = useState<Mode>(initialMode)
  const [options, setOptions] = useState<StartOptions>({ protocol: '5xsts', participant_label: 'P-A', camera_index: 0, preview: false })
  const [protocols, setProtocols] = useState<ProtocolInfo[]>([])
  const controls = useTrackerSession()
  useEffect(() => {
    try { localStorage.setItem('sh-tracker-mode', mode) } catch { /* optional */ }
  }, [mode])
  useEffect(() => {
    fetch(REPLAY ? 'replays/protocols.json' : '/api/protocols').then(async response => {
      if (response.ok) setProtocols(await response.json() as ProtocolInfo[])
    }).catch(() => undefined)
  }, [])
  return <div className="tracker">
    <div className="wrap">
      <header className="top">
        <span className="brand"><BrandLogo size={34} /></span>
        <div className="seg" role="group" aria-label="View">
          <button type="button" aria-pressed={mode === 'home'} onClick={() => setMode('home')}>Home</button>
          <button type="button" aria-pressed={mode === 'clinic'} onClick={() => setMode('clinic')}>Clinic</button>
        </div>
        <span className="spacer" />
        <span className="pill plain">{options.participant_label} · {options.protocol}</span>
        {!REPLAY && <a className="muted" href="/ops">Data and logs</a>}
        {!REPLAY && <a className="muted" href="/">Recognition dashboard</a>}
      </header>
      {REPLAY && <p className="flag ok" role="note">Replay: the real app and analysis engine, playing sessions recorded from simulated movement. The live version runs on the Snapdragon laptop with the camera and the NPU.</p>}
      {mode === 'home'
        ? <HomeView controls={controls} options={options} />
        : <ClinicView controls={controls} options={options} setOptions={setOptions} protocols={protocols} />}
    </div>
    {!REPLAY && <HardwareGauge />}
  </div>
}
