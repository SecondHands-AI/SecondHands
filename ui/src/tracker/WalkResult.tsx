import { useEffect, useState } from 'react'
import { formatSeconds, walkResult, type TrackerState } from './messages'
import type { Course } from './types'

/**
 * The walking-test numbers for the Clinic view: gait trial times and speeds in m/s with
 * the selected (faster) trial, or the TUG total in seconds with its phase times. All
 * values come from `walkResult`, which reads the service's messages.
 */
export default function WalkResultCard({ state }: { state: TrackerState }) {
  const result = walkResult(state)
  if (!result) return null
  if (result.kind === 'gait') {
    return <div className="stats" aria-label="Gait speed">
      <div className="stat"><b>{result.selectedSpeedMs == null ? '—' : `${result.selectedSpeedMs.toFixed(2)} m/s`}</b>
        <span>selected speed{result.selectedTrial ? ` (trial ${result.selectedTrial}, faster)` : ''}{result.belowReference ? ' · at or below 0.8 m/s' : ''}</span></div>
      <div className="stat"><b>{result.selectedTimeS == null ? '—' : `${result.selectedTimeS.toFixed(2)} s`}</b><span>selected time over 4 m</span></div>
      {[1, 2].map(number => {
        const trial = result.trials.find(t => t.trial === number)
        return <div className="stat" key={number}>
          <b>{trial ? (trial.speedMs == null ? 'invalid' : `${trial.speedMs.toFixed(2)} m/s`) : '—'}</b>
          <span>trial {number}{trial ? ` · ${trial.elapsedS.toFixed(2)} s${trial.quality && trial.quality !== 'pass' ? ` · ${trial.quality}` : ''}` : ' · not yet'}</span>
        </div>
      })}
    </div>
  }
  return <div className="stats" aria-label="Timed up and go">
    <div className="stat"><b>{result.totalS == null ? '—' : `${result.totalS.toFixed(2)} s`}</b>
      <span>TUG total{result.startRule === 'first_movement' ? ' (from first movement, no cue)' : result.startRule === 'cue' ? ' (from the cue)' : ''}{result.aboveReference ? ' · 12 s or longer' : ''}</span></div>
    {result.phases.map(({ phase, ms }) => <div className="stat" key={phase}><b>{formatSeconds(ms)}</b><span>{phase.replace('_', ' ')}</span></div>)}
  </div>
}

const AXIS_HELP: Record<Course['axis'], string> = {
  x: 'Side view: the person walks across the frame; the lines are horizontal positions (0 = left edge, 1 = right edge).',
  y: 'Frontal view: the person walks toward the camera; the lines are the feet\'s vertical positions (0 = top, 1 = bottom).',
}

interface CourseProps { course: Course; running: boolean; onApply: (course: Course) => void }

/**
 * The marked course: start and finish lines as sliders over the normalised frame, the
 * measured distance in metres, and the camera axis. Applying while a session runs sends
 * `set_thresholds {course}` and restarts the attempt.
 */
export function CourseEditor({ course, running, onApply }: CourseProps) {
  const [draft, setDraft] = useState<Course>(course)
  useEffect(() => { setDraft(course) }, [course])
  const dirty = (Object.keys(course) as (keyof Course)[]).some(key => draft[key] !== course[key])
  const valid = Math.abs(draft.finish - draft.start) > 2 * draft.band && draft.metres > 0
  return <form className="thresholds course" onSubmit={event => { event.preventDefault(); if (valid) onApply(draft) }}>
    <h4>Course lines (marked on the floor, placed in the frame)</h4>
    <div className="fields2">
      <label>Camera axis<select value={draft.axis} onChange={e => setDraft({ ...draft, axis: e.target.value as Course['axis'] })}>
        <option value="x">x · side view</option>
        <option value="y">y · frontal view</option>
      </select></label>
      <label>Measured distance between the lines (m)<input type="number" step="0.01" min="0.5" value={draft.metres}
        onChange={e => setDraft({ ...draft, metres: Number(e.target.value) })} /></label>
      <label>Start line · {draft.start.toFixed(2)}<input type="range" min="0" max="1" step="0.01" value={draft.start}
        onChange={e => setDraft({ ...draft, start: Number(e.target.value) })} /></label>
      <label>Finish line · {draft.finish.toFixed(2)}<input type="range" min="0" max="1" step="0.01" value={draft.finish}
        onChange={e => setDraft({ ...draft, finish: Number(e.target.value) })} /></label>
    </div>
    <p className="muted">{AXIS_HELP[draft.axis]} Walking direction is from the start line to the finish line.</p>
    <div className="row">
      <button type="submit" className="primary" disabled={!dirty || !valid}>{running ? 'Apply course and restart attempt' : 'Use course for next session'}</button>
      <span className="muted">{valid ? 'No metres without the marked course: the speed is the measured distance divided by the timed crossing.' : 'The lines must be further apart than twice the band.'}</span>
    </div>
  </form>
}
