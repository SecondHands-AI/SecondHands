import { expect, test } from 'vitest'
import {
  allFlags, attemptComplete, initialTrackerState, instructionFor, qualityStatus, reduceTracker,
  repRows, totalTimeMs, type TrackerState,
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

test('squat reps come from rep_event when there are no stand events', () => {
  const squatStart = { ...started, exercise: 'squat', protocol: 'squat', target_reps: null }
  const state = run([squatStart, { ...repEvent(1), exercise: 'squat', phase: 'up', descent_ms: 900, rise_ms: undefined, sit_ms: undefined }])
  expect(state.reps).toBe(1)
  expect(repRows(state)[0]).toMatchObject({ rep: 1, sitToStandMs: 900, standToSitMs: null })
  expect(attemptComplete(state)).toBe(false)
})
