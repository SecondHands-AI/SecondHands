import { useEffect, useState, useSyncExternalStore } from 'react'
import ClinicView from './ClinicView'
import HomeView from './HomeView'
import { useTrackerSession } from './useTrackerSession'
import type { ProtocolInfo, StartOptions } from './types'
import './tracker.css'
import BrandLogo from '../shared/BrandLogo'
import HardwareGauge from '../shared/HardwareGauge'
import { LINKS, REPLAY } from '../replay'
import { fetchCameras, pickCamera, savedCameraName } from '../shared/CameraSelect'
import { cameraSocketFactory, cameraStore, warmUp } from '../camera/cameraSocket'
import CameraPanel from '../camera/CameraPanel'

type Mode = 'home' | 'clinic'
/** Static build only: the person's own camera with the engine in the browser, or recorded sessions. */
type Source = 'replay' | 'camera'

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
  const [source, setSource] = useState<Source>(() => location.hash === '#replay' ? 'replay' : 'camera')
  useEffect(() => {
    try { localStorage.setItem('sh-tracker-mode', mode) } catch { /* optional */ }
  }, [mode])
  useEffect(() => {
    // Start on this browser's last camera or the service's preferred one, not index 0:
    // with a second camera plugged in, index 0 may be a sensor that gives no picture.
    fetchCameras().then(list => {
      const index = pickCamera(list, savedCameraName())
      if (index !== null) setOptions(o => ({ ...o, camera_index: index }))
    }).catch(() => undefined)
  }, [])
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
        <a className="muted" href={LINKS.ops}>Data and logs</a>
        {!REPLAY && <a className="muted" href="/">Recognition dashboard</a>}
      </header>
      {REPLAY && <div className="seg source-switch" role="group" aria-label="Source">
        <button type="button" aria-pressed={source === 'camera'} onClick={() => setSource('camera')}>My camera</button>
        <button type="button" aria-pressed={source === 'replay'} onClick={() => setSource('replay')}>Replay (no camera)</button>
      </div>}
      {REPLAY && source === 'replay' && <p className="flag ok" role="note">Replay: sessions recorded from the analysis engine with simulated movement, played back without a camera. Replays are not saved. Switch to My camera to run a test yourself.</p>}
      {/* Keyed by source: switching closes one stand-in socket and opens the other. */}
      <Screens key={source} mode={mode} source={source} options={options} setOptions={setOptions} protocols={protocols} />
    </div>
    {!REPLAY && <HardwareGauge />}
  </div>
}

interface ScreensProps {
  mode: Mode; source: Source; options: StartOptions
  setOptions: React.Dispatch<React.SetStateAction<StartOptions>>; protocols: ProtocolInfo[]
}

function Screens({ mode, source, options, setOptions, protocols }: ScreensProps) {
  const controls = useTrackerSession(source === 'camera' ? cameraSocketFactory : undefined)
  const camera = source === 'camera'
  const running = ['running', 'connecting', 'stopping'].includes(controls.state.connection)
  const stream = useSyncExternalStore(cameraStore.subscribe, () => cameraStore.get().stream)
  useEffect(() => { if (camera) warmUp() }, [camera])
  return <>
    {camera && <CameraPanel label={options.participant_label} running={running}
      setLabel={label => setOptions(current => ({ ...current, participant_label: label }))}
      cameraIndex={options.camera_index} setCameraIndex={index => setOptions(current => ({ ...current, camera_index: index }))} />}
    {mode === 'home'
      ? <HomeView controls={controls} options={options} cameraMode={camera} />
      : <ClinicView controls={controls} options={options} setOptions={setOptions} protocols={protocols} stream={camera ? stream : null} />}
  </>
}
