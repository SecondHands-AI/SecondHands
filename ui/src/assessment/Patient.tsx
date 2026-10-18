import { useState } from 'react'
import type { AssessmentController } from './useAssessment'
import type { Phase, Source } from './types'
import Icon from './Icon'
import { CameraStage, ErrorNotice, ReferenceCards, SpeakButton } from './Visuals'

// Patient instructions are presentation only. The service owns phase, count and time.
export const patientCues: Record<Phase, { title: string; text: string }> = {
  seated: { title: 'Stand up when you’re ready.', text: 'Keep your arms crossed. Follow your clinician’s pace instructions.' },
  rising: { title: 'Keep coming up.', text: 'Stand as fully as you comfortably can.' },
  standing: { title: 'Now sit back down.', text: 'Keep your arms crossed as you return to the chair.' },
  lowering: { title: 'Ease back into the chair.', text: 'Then stand again when you’re ready.' },
  unknown: { title: 'Let’s get you back in view.', text: 'Make sure your whole body is visible. The check is still being timed.' },
}

export default function Patient({ controller: c }: { controller: AssessmentController }) {
  const [source, setSource] = useState<Source>('camera')
  const [record, setRecord] = useState(false)
  const [cameraIndex, setCameraIndex] = useState(0)
  const [participant, setParticipant] = useState('Participant A')
  const [hidePreview, setHidePreview] = useState(false)
  const sitting = c.references.find(r => r.position === 'seated')
  const standing = c.references.find(r => r.position === 'standing')
  const intro = c.state === 'idle' || c.state === 'error'
  const complete = c.state === 'complete'
  const ready = Boolean(sitting && standing)
  const step = complete ? 3 : c.state === 'running' || c.state === 'finishing' || ready ? 2 : c.state === 'setup' ? 1 : 0
  const cue = patientCues[c.pose?.quality.valid ? c.pose.phase : 'unknown']
  let title = 'A comfortable chair. A little space.'
  let description = 'Use a firm chair that will not move. Place your camera so your head, feet, and chair stay in view.'
  let kicker = 'LET’S GET READY'
  if (c.state === 'connecting') { title = 'Getting your check ready.'; description = 'The camera opens on this device. This may take a moment.' }
  if (c.state === 'setup' && !sitting) { title = 'Sit comfortably. Cross your arms.'; description = 'Keep your feet flat and your whole body in view. Save this as your sitting position.'; kicker = 'YOUR SITTING POSITION' }
  if (c.state === 'setup' && sitting && !standing) { title = 'Stand tall. Keep your arms crossed.'; description = 'Keep your feet in the same place. Save this as your standing position.'; kicker = 'YOUR STANDING POSITION' }
  if (c.state === 'setup' && ready) { title = 'Sit down. You’re ready to begin.'; description = 'When you start, stand up and sit down five times. The check finishes at your fifth stand.'; kicker = 'YOUR MOVEMENT CHECK' }
  if (c.state === 'running') { title = cue.title; description = cue.text; kicker = 'YOUR MOVEMENT CHECK' }
  if (c.state === 'finishing') { title = 'Saving your check.'; description = 'Your camera is being released. Your attempt will stay in your local history.' }
  if (complete) {
    title = c.summary?.outcome === 'COMPLETE' ? 'All done. Take a moment.' : 'Your attempt is saved.'
    description = c.summary?.outcome === 'COMPLETE' ? 'You’ve finished your movement check. Your clinician can now review the details on this device.' : 'This check ended without a complete measurement. You can review what was captured or start a new check.'
    kicker = 'YOUR CHECK IS SAVED'
  }
  const shownSource = c.options?.source ?? source

  return <main id="main" className="sh-patient-page">
    <section className="sh-patient-heading"><p className="sh-eyebrow">YOUR MOVEMENT CHECK</p><h1>A little movement.<br className="sh-mobile-break" /> A clearer picture.</h1><p>A simple chair-stand check, with you in control.</p></section>
    <ol className="sh-steps" aria-label="Check progress">{['Get ready', 'Your positions', 'Movement check', 'All done'].map((label, index) => <li key={label} className={index < step ? 'done' : ''} aria-current={index === step ? 'step' : undefined}><span>{index < step ? <Icon name="check" size={17} /> : index + 1}</span><strong>{label}</strong><i /></li>)}</ol>
    {c.error && <ErrorNotice message={c.error} onDismiss={c.dismissError} />}
    <div className="sh-patient-grid">
      <section className="sh-patient-camera" aria-label="Camera and privacy">
        <CameraStage pose={c.pose} active={c.active} source={shownSource} hidden={hidePreview && c.active} />
        <div className="sh-camera-caption"><Icon name="shield" size={17} /><span>{c.active ? c.options?.record ? 'Review images stay on this device until you delete this assessment.' : 'Live preview only. Your images are not being saved.' : 'Position illustration · your camera starts only when you choose.'}</span></div>
        {c.active && <div className="sh-preview-controls"><button className="sh-button quiet small" onClick={() => setHidePreview(value => !value)}><Icon name="eye" size={17} />{hidePreview ? 'Show my preview' : 'Hide my preview'}</button><span className="sh-badge">{shownSource === 'replay' ? 'Synthetic data' : c.options?.record ? 'Saving review evidence' : 'No image recording'}</span></div>}
        {!c.active && !complete && <div className="sh-setup-tip"><span className="sh-tip-icon"><Icon name="chair" size={24} /></span><div><strong>A good setup makes a difference.</strong><p>Leave room to stand. Keep the chair and camera in the same place throughout the check.</p></div></div>}
      </section>

      <section className="sh-patient-instructions" aria-labelledby="patient-instruction">
        <p className="sh-eyebrow">{kicker}</p><div className="sh-instruction-text" aria-live="polite" aria-atomic="true"><h2 id="patient-instruction">{title}</h2><p className="sh-patient-description">{description}</p></div>
        {intro && <div className="sh-intro-controls">
          <fieldset className="sh-source-choice"><legend className="sh-sr-only">Choose your source</legend>
            <label className={source === 'camera' ? 'selected' : ''}><input type="radio" name="source" checked={source === 'camera'} onChange={() => setSource('camera')} /><span><strong>Use my camera</strong><small>A real check on this device</small></span><Icon name="camera" /></label>
            <label className={source === 'replay' ? 'selected' : ''}><input type="radio" name="source" checked={source === 'replay'} onChange={() => setSource('replay')} /><span><strong>Try an example</strong><small>Generated poses, no camera</small></span><Icon name="play" /></label>
          </fieldset>
          <label className="sh-consent"><input type="checkbox" checked={record} onChange={event => setRecord(event.target.checked)} /><span>Keep images and pose data on this device for clinician review.<small>Optional. No training use or automatic sharing. Delete them from the saved assessment.</small></span></label>
          <details className="sh-capture-options"><summary>Participant and camera settings</summary><div className="sh-fields"><label className="sh-field">Participant label<select value={participant} onChange={event => setParticipant(event.target.value)}><option>Participant A</option><option>Participant B</option><option>Participant C</option></select></label>{source === 'camera' && <label className="sh-field">Camera<select value={cameraIndex} onChange={event => setCameraIndex(Number(event.target.value))}>{[0, 1, 2, 3].map(index => <option key={index} value={index}>Camera {index}{index === 0 ? ' (default)' : ''}</option>)}</select></label>}</div><p>Use the same participant label for comparisons. No name is needed.</p></details>
          <button className="sh-button patient" onClick={() => c.open({ source, record, camera_index: cameraIndex, participant })}><Icon name={source === 'camera' ? 'camera' : 'play'} />{source === 'camera' ? 'Turn on my camera' : 'Start example check'}<Icon name="arrow" /></button>
          <p className="sh-small sh-muted">Draft five-times sit-to-stand protocol. Follow your clinician’s instructions.</p>
        </div>}
        {c.state === 'connecting' && <div className="sh-loading-line" role="status"><span className="sh-spinner" />Connecting to your local service…</div>}
        {c.state === 'setup' && !ready && <div className="sh-instruction-actions"><button className="sh-button patient" disabled={c.pending || !c.pose?.quality.valid} onClick={() => c.command({ type: 'capture_reference', position: sitting ? 'standing' : 'seated' })}><Icon name="camera" />{c.pending ? 'Saving position…' : sitting ? 'Save standing position' : 'Save sitting position'}</button>{!c.pose?.quality.valid && <p className="sh-small sh-muted">The camera needs a clear, steady view before this position can be saved.</p>}</div>}
        {c.state === 'setup' && ready && <div className="sh-instruction-actions"><button className="sh-button patient" disabled={c.pending || !c.pose?.quality.valid} onClick={() => c.command({ type: 'start' })}><Icon name="play" />{c.pending ? 'Starting…' : 'Start movement check'}</button><p className="sh-small sh-muted">The timer begins when the service gives the start cue. Sit first, then begin.</p></div>}
        {c.state === 'running' && <div className="sh-stand-progress" aria-live="polite"><span><strong>{c.pose?.reps ?? 0}</strong> of 5 stands</span><div>{[1, 2, 3, 4, 5].map(n => <i key={n} className={n <= (c.pose?.reps ?? 0) ? 'done' : ''}>{n <= (c.pose?.reps ?? 0) && <Icon name="check" size={16} />}</i>)}</div></div>}
        {c.state !== 'running' && <SpeakButton text={`${title} ${description}`} />}
        {(c.state === 'setup' || c.state === 'running' || c.state === 'finishing') && <ReferenceCards references={c.references} next={!sitting ? 'seated' : !standing ? 'standing' : undefined} />}
        {complete && <div className="sh-complete-actions"><span className="sh-complete-mark"><Icon name="check" size={32} /></span>{c.summary?.source === 'replay' && <p className="sh-notice">Example complete. This result comes from generated poses, not a patient assessment.</p>}<a className="sh-button patient" href={`#review/${c.summary?.session_id}`}><Icon name="file" />Open clinician review<Icon name="arrow" /></a><button className="sh-button secondary patient" onClick={c.reset}>Start a new check</button></div>}
      </section>
    </div>
    {!c.active && <section className="sh-patient-reassurance"><Icon name="person" size={30} /><div><h3>You are in control.</h3><p>Stop whenever you need to. If you feel dizzy or unsteady, stop the check.</p></div><span><Icon name="shield" />Private, on your device</span></section>}
    <section className="sh-how" id="how-it-works"><p className="sh-eyebrow">ONE CHECK, FOUR SIMPLE STEPS</p><h2>Know what to expect.</h2><div className="sh-how-grid">{[
      ['Find your space', 'Set up your chair and camera. Keep your whole body in view.'],
      ['Save your positions', 'A sitting and a standing position give this check its personal references.'],
      ['Make your movements', 'Stand and sit five times. You can stop at any point.'],
      ['Review together', 'Your clinician can inspect the movement record, add notes, and export a report.'],
    ].map(([heading, text], index) => <article key={heading}><span>{String(index + 1).padStart(2, '0')}</span><h3>{heading}</h3><p>{text}</p></article>)}</div></section>
  </main>
}
