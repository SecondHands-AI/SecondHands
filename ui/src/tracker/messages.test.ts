import { expect, test } from 'vitest'
import {
  allFlags, attemptComplete, initialTrackerState, instructionFor, qualityStatus, reduceTracker,
  repRows, totalTimeMs, walkResult, type TrackerState,
} from './messages'
import type { TrackerMessage } from './types'

const started: TrackerMessage = {
  type: 'started', session_id: 's-1', version: 1, protocol: '5xsts', exercise: 'chair_stand',
  participant_label: 'P-A', target_reps: 5, thresholds: { seated_drop: .5, standing_drop: .75, rise_s: 2 },
  runtime: 'fake', model: 'synthetic-pose', baseline: null, model_load_ms: 3,
}
const keypoints = Array.from({ length: 17 }, (_, i) => [.5, .1 + i * .05, .9] as [number, number, number])
function pose(overrides: Record<string, unknown> = {}): TrackerMessage {
  return {
    type: 'pose', session_id: 's-1', version: 1, frame_id: 1, captured_ms: 1000, inference_ms: 40,
    runtime: 'fake', model: 'synthetic-pose', keypoints, image_size: [640, 480],
    angles: { left_knee: 170, right_knee: 171, trunk_lean: 5, leg_drop: .4 }, phase: 'seated', rep: 0,
    person_confidence: .95, ...overrides,
  }
}
function stand(rep: number, t: number, flags: string[] = []): TrackerMessage {
  return { type: 'stand', session_id: 's-1', rep, t_ms: t, rise_start_ms: t - 500, rise_ms: 500, flags }
}
function repEvent(rep: number, flags: string[] = [], status = 'pass'): TrackerMessage {
  return {
    type: 'rep_event', session_id: 's-1', exercise: 'chair_stand', rep, phase: 'seated', duration_ms: 2000,
    rise_ms: 500, sit_ms: 700, depth_score: 1, lean_peak_deg: 12, quality: { status }, flags,
    cues: flags.length ? ['Try to stand up a little quicker.'] : [], source: 'rules',
  }
}
function run(messages: TrackerMessage[], from: TrackerState = initialTrackerState) {
  return messages.reduce(reduceTracker, from)
}

test('messages map to state: started, pose, phases, stands, reps, summary, stopped', () => {
  let state = run([{ type: 'connecting' }])
  expect(state.connection).toBe('connecting')
  state = run([started], state)
  expect(state.connection).toBe('running')
  expect(state.session?.thresholds.rise_s).toBe(2)
  state = run([pose(), { type: 'phase', phase: 'rising', t_ms: 1200, rep: 0 }], state)
  expect(state.pose?.frame_id).toBe(1)
  expect(state.phase).toBe('rising')
  expect(state.inferenceMs).toEqual([40])
  expect(state.hipTrace).toHaveLength(1)
  // A pose from an older attempt version is ignored.
  state = run([pose({ version: 0, frame_id: 2 })], state)
  expect(state.pose?.frame_id).toBe(1)
  state = run([stand(1, 1500), repEvent(1), stand(2, 4500), repEvent(2, ['slow_rise'], 'review')], state)
  expect(state.reps).toBe(2)
  expect(state.cue).toBe('Try to stand up a little quicker.')
  expect(qualityStatus(state)).toBe('review')
  expect(allFlags(state)).toEqual(['slow_rise'])
  expect(repRows(state)).toEqual([
    { rep: 1, sitToStandMs: 500, standToSitMs: 700, durationMs: 2000, leanPeakDeg: 12, depthScore: 1, quality: 'pass', flags: [] },
    { rep: 2, sitToStandMs: 500, standToSitMs: 700, durationMs: 2000, leanPeakDeg: 12, depthScore: 1, quality: 'review', flags: ['slow_rise'] },
  ])
  state = run([pose({ captured_ms: 6000, frame_id: 3 })], state)
  expect(totalTimeMs(state)).toBe(5000)
  // The stand after the last rep_event appears as a row with no sit yet.
  state = run([stand(3, 7500)], state)
  expect(repRows(state).at(-1)).toMatchObject({ rep: 3, sitToStandMs: 500, standToSitMs: null })
  const summary = { type: 'session_summary', session_id: 's-1', exercise: 'chair_stand', protocol: '5xsts', reps: 3, cycles: 2,
    median_rep_ms: 2000, form_score: .9, flags: ['slow_rise'], quality: 'review', duration_ms: 9000, median_inference_ms: 40,
    baseline: { reps: 5, recorded: '2026-10-17' }, baseline_delta: { reps: -2, form_score: null } }
  state = run([summary, { type: 'stopped', session_id: 's-1' }], state)
  expect(state.summary?.reps).toBe(3)
  expect(state.baseline?.reps).toBe(5)
  expect(state.connection).toBe('stopped')
  expect(state.lastStoredId).toBe('s-1')
  expect(qualityStatus(state)).toBe('review')
})

test('a thresholds message restarts the attempt and raises the version', () => {
  let state = run([started, stand(1, 1500), repEvent(1), { type: 'phase', phase: 'rising', t_ms: 1600, rep: 1 }])
  state = run([{ type: 'thresholds', attempt_reset: true, version: 2, thresholds: { seated_drop: .45, standing_drop: .75, rise_s: 1.5 } }], state)
  expect(state.reps).toBe(0)
  expect(state.stands).toEqual([])
  expect(state.repEvents).toEqual([])
  expect(state.phase).toBe('idle')
  expect(state.session?.version).toBe(2)
  expect(state.session?.thresholds.rise_s).toBe(1.5)
  state = run([pose({ version: 1 })], state)
  expect(state.pose).toBeNull()
  state = run([pose({ version: 2 })], state)
  expect(state.pose?.version).toBe(2)
})

test('the Home instruction follows the phase and never needs a number', () => {
  expect(instructionFor(initialTrackerState).text).toBe('Sit')
  let state = run([started])
  expect(instructionFor(state).text).toBe('Sit')
  expect(instructionFor(state).detail).toMatch(/camera can see you/)
  state = run([pose({ keypoints: null, person_confidence: 0 })], state)
  expect(instructionFor(state).detail).toMatch(/cannot see you/)
  state = run([pose({ phase: 'seated' })], state)
  expect(instructionFor(state).text).toBe('Stand up')
  for (const [phase, text] of [['rising', 'Stand up'], ['standing', 'Sit down'], ['sitting', 'Sit down'], ['seated', 'Stand up']] as const) {
    state = run([{ type: 'phase', phase, t_ms: 0, rep: 0 }], state)
    expect(instructionFor(state).text).toBe(text)
  }
  state = run([1, 2, 3, 4, 5].map(rep => stand(rep, rep * 3000)), state)
  expect(attemptComplete(state)).toBe(true)
  expect(instructionFor(state).text).toBe('Done')
  expect(totalTimeMs(state)).toBe(15000 - 2500)
  state = run([{ type: 'stopped', session_id: 's-1' }], state)
  expect(instructionFor(state).text).toBe('Done')
  const stoppedEarly = run([started, stand(1, 1000), { type: 'stopped', session_id: 's-1' }])
  expect(instructionFor(stoppedEarly)).toMatchObject({ text: 'Done', detail: expect.stringMatching(/Saved/) })
})

test('errors and disconnects are reported without losing the stored session id', () => {
  let state = run([{ type: 'connecting' }, { type: 'error', fatal: false, status: 409, message: 'Camera busy: another session is running.' }])
  expect(state.connection).toBe('idle')
  expect(state.error).toMatch(/busy/)
  state = run([started, { type: 'stopped', session_id: 's-9' }, { type: 'disconnected' }], state)
  expect(state.connection).toBe('stopped')
  expect(state.lastStoredId).toBe('s-9')
  const lost = run([started, pose(), { type: 'disconnected' }])
  expect(lost.error).toMatch(/lost/)
  expect(lost.pose).toBeNull()
  const resources = run([started, { type: 'resources', cpu_percent: 12, process_cpu_percent: 30, process_rss_mb: 410 }])
  expect(resources.resources?.process_rss_mb).toBe(410)
})

test('gait trials map to speeds in m/s and the walking instructions follow the phases', () => {
  const gaitStart = { ...started, exercise: 'gait', protocol: 'gait-4m', target_reps: null, course: { axis: 'x', start: .2, finish: .8, metres: 4, band: .02 } }
  let state = run([gaitStart])
  expect(instructionFor(state)).toMatchObject({ text: 'Stand still', detail: expect.stringMatching(/start line/) })
  state = run([{ type: 'phase', phase: 'ready', t_ms: 1000, rep: 0 }], state)
  expect(instructionFor(state)).toMatchObject({ text: 'Walk', detail: 'Walk at your normal pace to the line, and keep going until you are past it.' })
  const trial = (n: number, elapsed: number, speed: number, flags: string[] = []) => ({
    type: 'trial', trial: n, walk_start_ms: 1000, walk_end_ms: 1000 + elapsed, elapsed_ms: elapsed, elapsed_s: elapsed / 1000,
    metres: 4, speed_m_s: speed, status: 'completed', quality: { status: flags.length ? 'review' : 'pass' }, flags, cues: [],
  })
  state = run([{ type: 'walk_start', trial: 1, t_ms: 1000 }, { type: 'phase', phase: 'walking', t_ms: 1000, rep: 0 }, trial(1, 5200, .769)], state)
  expect(attemptComplete(state)).toBe(false)
  expect(instructionFor(state).text).toBe('Walk')
  state = run([{ type: 'phase', phase: 'finished', t_ms: 6200, rep: 1 }], state)
  expect(instructionFor(state).text).toBe('Walk back')
  state = run([trial(2, 4000, 1.0, ['tracking_review'])], state)
  expect(attemptComplete(state)).toBe(true)
  expect(instructionFor(state).text).toBe('Done')
  expect(qualityStatus(state)).toBe('review')
  expect(allFlags(state)).toEqual(['tracking_review'])
  const live = walkResult(state)
  expect(live).toMatchObject({ kind: 'gait', selectedTrial: 2, selectedSpeedMs: 1.0, selectedTimeS: 4.0, belowReference: false })
  const summary = { type: 'session_summary', session_id: 's-1', exercise: 'gait', protocol: 'gait-4m', reps: 2, cycles: 2, median_rep_ms: null,
    form_score: null, flags: ['below_reference'], quality: 'pass', duration_ms: 20000, median_inference_ms: 40,
    score: { selected_trial: 1, selected_speed_m_s: .769, selected_time_s: 5.2, below_reference: true } }
  state = run([summary], state)
  expect(walkResult(state)).toMatchObject({ kind: 'gait', selectedTrial: 1, selectedSpeedMs: .769, belowReference: true })
})

test('the TUG result maps to a total and phase times, with the cue in the instructions', () => {
  const tugStart = { ...started, exercise: 'tug', protocol: 'tug', target_reps: null, course: { axis: 'x', start: .3, finish: .8, metres: 3, band: .02 } }
  let state = run([tugStart, { type: 'phase', phase: 'seated', t_ms: 0, rep: 0 }])
  expect(instructionFor(state)).toMatchObject({ text: 'Sit', detail: expect.stringMatching(/"Go"/) })
  state = run([{ type: 'cue', t_ms: 1000, accepted: true }], state)
  expect(state.cueMs).toBe(1000)
  for (const [phase, text] of [['rising', 'Stand up'], ['walking_out', 'Walk'], ['turn', 'Turn'], ['walking_back', 'Walk back'], ['sitting', 'Sit down']] as const) {
    state = run([{ type: 'phase', phase, t_ms: 0, rep: 0 }], state)
    expect(instructionFor(state).text).toBe(text)
  }
  expect(walkResult(state)).toMatchObject({ kind: 'tug', totalS: null, phases: [{ phase: 'rising', ms: null }, { phase: 'walking_out', ms: null }, { phase: 'turn', ms: null }, { phase: 'walking_back', ms: null }, { phase: 'sitting', ms: null }] })
  state = run([{
    type: 'tug_result', start_ms: 1000, start_rule: 'cue', cue_ms: 1000, first_movement_ms: 1500, seated_ms: 13500, total_ms: 12500, total_s: 12.5,
    phases: { rising: 500, walking_out: 3300, turn: 700, walking_back: 3000, sitting: 750 }, quality: { status: 'pass' }, flags: [], cues: [],
  }], state)
  expect(attemptComplete(state)).toBe(true)
  expect(instructionFor(state).text).toBe('Done')
  expect(walkResult(state)).toMatchObject({ kind: 'tug', totalS: 12.5, startRule: 'cue', aboveReference: true, phases: [{ phase: 'rising', ms: 500 }, { phase: 'walking_out', ms: 3300 }, { phase: 'turn', ms: 700 }, { phase: 'walking_back', ms: 3000 }, { phase: 'sitting', ms: 750 }] })
  expect(qualityStatus(state)).toBe('pass')
  state = run([{ type: 'thresholds', attempt_reset: true, version: 2, thresholds: { turn_band: .08 }, course: { axis: 'x', start: .25, finish: .8, metres: 3, band: .02 } }], state)
  expect(state.tugResult).toBeNull()
  expect(state.cueMs).toBeNull()
  expect(state.session?.course?.start).toBe(.25)
})

test('squat reps come from rep_event when there are no stand events', () => {
  const squatStart = { ...started, exercise: 'squat', protocol: 'squat', target_reps: null }
  const state = run([squatStart, { ...repEvent(1), exercise: 'squat', phase: 'up', descent_ms: 900, rise_ms: undefined, sit_ms: undefined }])
  expect(state.reps).toBe(1)
  expect(repRows(state)[0]).toMatchObject({ rep: 1, sitToStandMs: 900, standToSitMs: null })
  expect(attemptComplete(state)).toBe(false)
})
