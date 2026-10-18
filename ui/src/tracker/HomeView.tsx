import { useEffect, useState, useSyncExternalStore } from 'react'
import { cameraStore } from '../camera/cameraSocket'
import DemoFigure from './DemoFigure'
import Overlay from './Overlay'
import { attemptComplete, instructionFor, isTimedProtocol, progressFor, targetReps } from './messages'
import type { TrackerControls } from './useTrackerSession'
import type { StartOptions } from './types'

interface Props {
  controls: TrackerControls; options: StartOptions
  /** Static build, camera mode: the browser's own camera behind the skeleton, no hands-free gestures. */
  cameraMode?: boolean
}

function readPreference(key: string, fallback = false): boolean {
  try {
    const value = localStorage.getItem(key)
    return value === null ? fallback : value === 'true'
  } catch { return fallback }
}

/**
 * The view for the person exercising: one instruction at a time, progress as dots, no
 * numbers. Every instruction comes from `instructionFor`, the mapping table in
 * `messages.ts`; the view never recomputes anything from keypoints.
 */
export default function HomeView({ controls, options, cameraMode = false }: Props) {
  const { state, start, stop } = controls
  const instruction = instructionFor(state, options.protocol)
  const [bigText, setBigText] = useState(() => readPreference('sh-tracker-big-text'))
  const [readAloud, setReadAloud] = useState(() => readPreference('sh-tracker-read-aloud'))
  const [contrast, setContrast] = useState(() => readPreference('sh-tracker-contrast'))
  // On by default: a person testing alone cannot press Start and already be in position.
  const [handsFreePreference, setHandsFree] = useState(() => readPreference('sh-tracker-hands-free', true))
  // Camera mode has no gesture start: the counter simply waits for the first time you sit.
  const handsFree = handsFreePreference && !cameraMode
  const cameraStream = useSyncExternalStore(cameraStore.subscribe, () => cameraStore.get().stream)
  // On by default: seeing yourself with the skeleton drawn on is the best feedback that the camera sees you.
  const [showCamera, setShowCamera] = useState(() => readPreference('sh-tracker-show-camera', true))
  useEffect(() => {
    try {
      localStorage.setItem('sh-tracker-big-text', String(bigText))
      localStorage.setItem('sh-tracker-read-aloud', String(readAloud))
      localStorage.setItem('sh-tracker-contrast', String(contrast))
      localStorage.setItem('sh-tracker-hands-free', String(handsFreePreference))
      localStorage.setItem('sh-tracker-show-camera', String(showCamera))
    } catch { /* preferences are a convenience only */ }
  }, [bigText, readAloud, contrast, handsFreePreference, showCamera])
  useEffect(() => {
    if (!readAloud || typeof window === 'undefined' || !('speechSynthesis' in window)) return
    try {
      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(instruction.text)
      utterance.rate = 0.9
      window.speechSynthesis.speak(utterance)
    } catch { /* speech is optional */ }
  }, [instruction.text, readAloud])

  const running = state.connection === 'running' || state.connection === 'connecting'
  const target = targetReps(state)
  const dots = target ?? Math.max(state.reps, 0)
  const complete = attemptComplete(state)
  const timed = isTimedProtocol(state)
  const protocolId = state.session?.protocol ?? options.protocol
  // Seated tests start and stop from the chair; standing tests from where the person stands.
  const seatedStart = ['5xsts', 'cs-30', 'tug'].includes(protocolId)
  // Gesture hints: before a hands-free start, and during a hands-free session once it runs.
  const gestureHints = running ? Boolean(state.session?.hands_free) && state.arming !== 'countdown' : handsFree
  return <section className={`home${contrast ? ' contrast' : ''}`} style={{ '--home-scale': bigText ? 1.25 : 1 } as React.CSSProperties}>
    <div className="home-stage card">
      <p className="eyebrow-home">{state.arming === 'waiting' ? 'Waiting for your signal' : state.arming === 'countdown' ? 'Get ready' : running ? 'We can see you' : 'Ready when you are'}</p>
      <h1 className="say" aria-live="assertive">{instruction.text}</h1>
      <p className="sub" aria-live="polite">{state.cue && running && !complete ? state.cue : instruction.detail}</p>
      {!complete && running && showCamera
        ? <div className="home-cam"><Overlay compact pose={state.pose} preview={state.preview} stream={cameraMode ? cameraStream : null} hipTrace={state.hipTrace} running={running} />
          {state.arming !== 'waiting' && <DemoFigure protocol={protocolId} phase={state.phase} className="inset" />}</div>
        : !complete && (state.arming === 'waiting'
          ? <DemoFigure protocol={protocolId} gesture={{ kind: 'start', seated: seatedStart }} />
          : <DemoFigure protocol={protocolId} phase={state.phase} />)}
      {gestureHints && !complete && <div className="gesture-hints">
        {(!running || state.arming === 'waiting') && <div className="gesture-hint"><DemoFigure protocol={protocolId} gesture={{ kind: 'start', seated: seatedStart }} className="mini" at={1500} /><span><b>To start</b> raise one hand</span></div>}
        <div className="gesture-hint"><DemoFigure protocol={protocolId} gesture={{ kind: 'stop', seated: seatedStart }} className="mini" at={1700} /><span><b>To stop</b> raise both hands</span></div>
      </div>}
      {timed
        ? <div className="timebar" role="img" aria-label={complete ? 'Finished' : 'Time so far'}><i style={{ width: `${Math.round(progressFor(state) * 100)}%` }} /></div>
        : <div className="dots" role="img" aria-label={complete ? 'All stands done' : 'Progress through the stands'}>
          {Array.from({ length: dots }, (_, i) => <i key={i} className={i < state.reps ? 'done' : ''} />)}
          {target === null && running && <i className={state.phase === 'rising' || state.phase === 'standing' ? 'active' : ''} />}
        </div>}
      {state.error && <p className="flag bad" role="alert">{state.error}</p>}
      {!running && controls.inUse && <p className="flag" role="status">Someone else is using the laptop camera right now. Start becomes available as soon as their session ends.</p>}
      {!running && <div className="home-actions">
        <button type="button" className="big primary" disabled={controls.inUse} onClick={() => start({ ...options, hands_free: handsFree, preview: showCamera || options.preview })}>{state.connection === 'stopped' ? 'Start again' : 'Start'}</button>
      </div>}
    </div>
    <div className="control-bar card">
      <p className="sub small">If you feel dizzy or unsteady, sit down and press <b>I need a break</b>. Nothing is recorded or sent anywhere.</p>
      {running && <div className="home-actions">
        <button type="button" className="big" onClick={stop}>I need a break</button>
        <button type="button" className="big danger" onClick={stop}>Stop for today</button>
      </div>}
    </div>
    <div className="prefs">
      <button type="button" aria-pressed={bigText} onClick={() => setBigText(!bigText)}>Bigger text</button>
      <button type="button" aria-pressed={readAloud} onClick={() => setReadAloud(!readAloud)}>Read aloud</button>
      <button type="button" aria-pressed={contrast} onClick={() => setContrast(!contrast)}>More contrast</button>
      {!cameraMode && <button type="button" aria-pressed={handsFree} disabled={running} onClick={() => setHandsFree(!handsFree)}>Hands-free start</button>}
      <button type="button" aria-pressed={showCamera} disabled={running} onClick={() => setShowCamera(!showCamera)}>Show camera</button>
    </div>
    <p className="sub small">Your clinician sees the details in the Clinic view. You only see what to do next.</p>
  </section>
}
