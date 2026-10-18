import { expect, test } from 'vitest'
import {
  allFlags, attemptComplete, classifierView, initialTrackerState, instructionFor, metricsFor, progressFor, qualityStatus,
  reduceTracker, repRows, totalTimeMs, walkResult, type TrackerState,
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

test('classifier messages are kept for display and never change reps or phase', () => {
  const classifier = (overrides: Record<string, unknown> = {}): TrackerMessage => ({
    type: 'classifier', session_id: 's-1', version: 1, t_ms: 1200, label: 'standing', confidence: .9,
    rule_phase: 'rising', agrees: false, agreement: .75, inference_ms: .4, runtime: 'executorch-xnnpack', model: 'phase-mlp', ...overrides,
  })
  let state = run([started, pose(), stand(1, 1500)])
  expect(classifierView(state)).toBeNull()
  state = run([classifier()], state)
  expect(state.classifier?.label).toBe('standing')
  expect(state.reps).toBe(1)
  expect(state.phase).toBe('seated')
  expect(classifierView(state)).toEqual({ label: 'standing', confidencePct: 90, agreementPct: 75, device: 'CPU', runtime: 'executorch-xnnpack', ms: .4 })
  // A label from an older attempt version is ignored; a reset clears the label.
  state = run([classifier({ version: 0, label: 'seated' })], state)
  expect(state.classifier?.label).toBe('standing')
  state = run([classifier({ runtime: 'executorch-qnn-htp' })], state)
  expect(classifierView(state)?.device).toBe('NPU')
  state = run([{ ...started, type: 'thresholds', version: 2 }], state)
  expect(state.classifier).toBeNull()
})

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
  expect(metricsFor(state).slice(0, 3)).toEqual([
    { label: 'selected speed (trial 1, faster) · at or below 0.8 m/s', value: '0.77 m/s' },
    { label: 'selected time over 4 m', value: '5.20 s' },
    { label: 'trial 1 · 5.20 s', value: '0.77 m/s' },
  ])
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
  expect(metricsFor(state).slice(0, 2)).toEqual([
    { label: 'TUG total (from the cue) · 12 s or longer', value: '12.50 s' },
    { label: 'rising', value: '0.50 s' },
  ])
  expect(progressFor(state)).toBe(1)
  expect(qualityStatus(state)).toBe('pass')
  state = run([{ type: 'thresholds', attempt_reset: true, version: 2, thresholds: { turn_band: .08 }, course: { axis: 'x', start: .25, finish: .8, metres: 3, band: .02 } }], state)
  expect(state.tugResult).toBeNull()
  expect(state.cueMs).toBeNull()
  expect(state.session?.course?.start).toBe(.25)
})

const stepStart: TrackerMessage = {
  ...started, protocol: 'step-2min', exercise: 'step_test', target_reps: null, variant: null, window_s: 120, target_s: null,
  thresholds: { target_lift: .5, low_lift: .15, window_s: 120 },
}
function step(rep: number, side: 'right' | 'left', t: number, sideCount = rep): TrackerMessage {
  return {
    type: 'step', session_id: 's-1', rep, side, side_count: sideCount, counted: side === 'right', t_ms: t,
    lift_start_ms: t - 300, rise_ms: 300, elapsed_ms: t - 500, flags: [],
  }
}

test('the step test: Home says march in place, Clinic shows steps and steps per minute', () => {
  let state = run([stepStart])
  expect(instructionFor(state).text).toBe('Stand still')
  state = run([{ type: 'phase', phase: 'ready', t_ms: 500, rep: 0 }], state)
  expect(instructionFor(state).text).toBe('March in place')
  expect(instructionFor(state).detail).toMatch(/right leg/)
  state = run([{ type: 'phase', phase: 'stepping', t_ms: 800, rep: 0 }, step(1, 'right', 1100), step(1, 'left', 2200, 1)], state)
  expect(state.reps).toBe(1)
  expect(state.steps).toHaveLength(2)
  state = run([{ type: 'phase', phase: 'resting', t_ms: 6000, rep: 1 }], state)
  expect(instructionFor(state).text).toBe('March in place')
  state = run([step(2, 'right', 30500)], state)
  expect(metricsFor(state)).toEqual([
    { label: 'right-knee raises', value: '2' },
    { label: 'left raises', value: '1' },
    { label: 'steps per minute', value: '4.0' },
    { label: 'elapsed of 120 s', value: '30 s' },
    { label: 'status', value: 'resting' },
  ])
  expect(progressFor(state)).toBeCloseTo(0.25)
  expect(attemptComplete(state)).toBe(false)
  state = run([{ type: 'phase', phase: 'done', t_ms: 120500, rep: 2 }], state)
  expect(attemptComplete(state)).toBe(true)
  expect(instructionFor(state).text).toBe('Done')
  expect(progressFor(state)).toBe(1)
  const summary = {
    type: 'session_summary', session_id: 's-1', exercise: 'step_test', protocol: 'step-2min', reps: 2, cycles: 2,
    median_rep_ms: 800, form_score: null, flags: [], quality: 'pass', duration_ms: 121000, median_inference_ms: 40,
    steps: 2, left_steps: 1, steps_per_minute: 1, elapsed_ms: 120000, status: 'completed_with_rests', rests: 1,
  }
  state = run([summary], state)
  expect(metricsFor(state)[0]).toEqual({ label: 'right-knee raises', value: '2' })
  expect(metricsFor(state)[2]).toEqual({ label: 'steps per minute', value: '1.0' })
  expect(metricsFor(state)[4]).toEqual({ label: 'status', value: 'completed_with_rests' })
  // The Home view never needs a number: every instruction text is free of digits.
  expect(instructionFor(state).text).not.toMatch(/\d/)
})

const kneeLiftStart: TrackerMessage = {
  ...started, protocol: 'balance-knee-lift', exercise: 'balance', target_reps: null, variant: 'forward-knee-lift',
  window_s: null, target_s: 5, thresholds: { target_s: 5, knee_lift: .2 },
}
function holdStart(side: 'right' | 'left' | 'both', t: number): TrackerMessage {
  return { type: 'hold_start', session_id: 's-1', side, stance_side: side === 'right' ? 'left' : 'right', attempt: 1, t_ms: t, target_ms: 5000, flags: [] }
}
function holdEnd(side: 'right' | 'left' | 'both', start: number, held: number, reason: string, rep: number): TrackerMessage {
  return {
    type: 'hold_end', session_id: 's-1', side, stance_side: side === 'right' ? 'left' : 'right', attempt: 1, rep, t_ms: start + held,
    start_ms: start, held_ms: held, target_ms: 5000, target_reached: reason === 'target', reason,
    status: reason === 'target' ? 'completed' : 'ended_early', quality: { status: 'pass' }, flags: reason === 'target' ? [] : [reason],
    cues: reason === 'foot_down' ? ['Try to keep your foot up a little longer.'] : [],
  }
}

test('the knee-lift balance: Home names the knee to lift, Clinic shows hold seconds per side', () => {
  let state = run([kneeLiftStart, { type: 'phase', phase: 'ready_right', t_ms: 500, rep: 0 }])
  expect(instructionFor(state).text).toBe('Lift your right knee')
  state = run([{ type: 'phase', phase: 'holding_right', t_ms: 1000, rep: 0 }, holdStart('right', 1000), pose({ captured_ms: 3000, phase: 'holding_right' })], state)
  expect(instructionFor(state).text).toBe('Hold still')
  expect(metricsFor(state)[0]).toEqual({ label: 'right lifted hold', value: '2.0 s …' })
  expect(progressFor(state)).toBeCloseTo(0.2)
  state = run([{ type: 'phase', phase: 'recover_right', t_ms: 6000, rep: 0 }, holdEnd('right', 1000, 5000, 'target', 1)], state)
  expect(instructionFor(state).text).toBe('Lower your foot')
  expect(state.reps).toBe(1)
  state = run([{ type: 'phase', phase: 'ready_left', t_ms: 7000, rep: 1 }], state)
  expect(instructionFor(state).text).toBe('Lift your left knee')
  state = run([holdStart('left', 8000), { type: 'phase', phase: 'holding_left', t_ms: 8000, rep: 1 }, holdEnd('left', 8000, 2200, 'foot_down', 2)], state)
  expect(state.cue).toMatch(/foot up/)
  expect(metricsFor(state)).toEqual([
    { label: 'right lifted hold', value: '5.00 s ✓' },
    { label: 'left lifted hold', value: '2.20 s (foot_down)' },
    { label: 'target per hold', value: '5 s' },
  ])
  expect(progressFor(state)).toBe(1)
  state = run([{ type: 'phase', phase: 'done', t_ms: 10500, rep: 2 }], state)
  expect(attemptComplete(state)).toBe(true)
  expect(instructionFor(state).text).toBe('Done')
  const summary = {
    type: 'session_summary', session_id: 's-1', exercise: 'balance', protocol: 'balance-knee-lift', reps: 2, cycles: 0,
    median_rep_ms: null, form_score: null, flags: ['foot_down'], quality: 'pass', duration_ms: 11000, median_inference_ms: 40,
    variant: 'forward-knee-lift', target_s: 5, hold_s: { right: 5, left: 2.2 },
    holds: { right: { held_ms: 5000, target_reached: true, reason: 'target', status: 'completed' }, left: { held_ms: 2200, target_reached: false, reason: 'foot_down', status: 'ended_early' } },
  }
  state = run([summary], state)
  expect(metricsFor(state)[1]).toEqual({ label: 'left lifted hold', value: '2.20 s (foot_down)' })
  expect(qualityStatus(state)).toBe('pass')
})

test('the side-by-side balance: Home says hold still, one hold for both feet', () => {
  const sbsStart = { ...kneeLiftStart, protocol: 'balance-sbs', variant: 'side-by-side', target_s: 10, thresholds: { target_s: 10 } }
  let state = run([sbsStart as TrackerMessage, { type: 'phase', phase: 'ready', t_ms: 500, rep: 0 }])
  expect(instructionFor(state).text).toBe('Hold still')
  state = run([{ type: 'phase', phase: 'holding', t_ms: 500, rep: 0 }, holdStart('both', 500), { ...holdEnd('both', 500, 6000, 'step', 1), target_ms: 10000 }], state)
  expect(metricsFor(state)).toEqual([
    { label: 'feet together hold', value: '6.00 s (step)' },
    { label: 'target per hold', value: '10 s' },
  ])
  expect(progressFor(state)).toBe(1)
  const sideLeg = run([{ ...kneeLiftStart, protocol: 'balance-side-leg', variant: 'side-leg-lift' } as TrackerMessage, { type: 'phase', phase: 'ready_right', t_ms: 0, rep: 0 }])
  expect(instructionFor(sideLeg).text).toBe('Lift your right leg')
  // A thresholds change clears the holds and steps with the rest of the attempt.
  state = run([{ type: 'thresholds', attempt_reset: true, version: 2, thresholds: { target_s: 10 } }], state)
  expect(state.holds).toEqual([])
  expect(state.steps).toEqual([])
})

test('squat reps come from rep_event when there are no stand events', () => {
  const squatStart = { ...started, exercise: 'squat', protocol: 'squat', target_reps: null }
  const state = run([squatStart, { ...repEvent(1), exercise: 'squat', phase: 'up', descent_ms: 900, rise_ms: undefined, sit_ms: undefined }])
  expect(state.reps).toBe(1)
  expect(repRows(state)[0]).toMatchObject({ rep: 1, sitToStandMs: 900, standToSitMs: null })
  expect(attemptComplete(state)).toBe(false)
})

test('hands-free start: raise a hand, count down in words, then the attempt begins', () => {
  const started = {
    type: 'started', session_id: 's-h', version: 1, protocol: '5xsts', exercise: 'chair_stand', participant_label: 'P-A',
    target_reps: 5, thresholds: {}, runtime: 'fake', model: 'fake', baseline: null, hands_free: true, arming: 'waiting',
  }
  const pose = { type: 'pose', session_id: 's-h', version: 1, frame_id: 1, captured_ms: 0, inference_ms: 1, runtime: 'fake', model: 'fake',
    keypoints: Array.from({ length: 17 }, () => [0.5, 0.5, 0.9]), image_size: [640, 480], angles: {}, phase: 'idle', rep: 0, person_confidence: 0.9 }
  let state = [started, pose].reduce(reduceTracker, initialTrackerState)
  expect(state.arming).toBe('waiting')
  expect(instructionFor(state)).toEqual({ text: 'Raise your hand', detail: 'Sit ready, then raise one hand above your head for a moment to begin.' })
  state = reduceTracker(state, { type: 'arming', state: 'countdown', remaining_s: 3 })
  expect(instructionFor(state).text).toBe('Three')
  state = reduceTracker(state, { type: 'arming', state: 'countdown', remaining_s: 1 })
  expect(instructionFor(state).text).toBe('One')
  state = reduceTracker(state, { type: 'arming', state: 'go', remaining_s: 0 })
  expect(state.arming).toBeNull()
  expect(instructionFor(state).text).toBe('Sit')  // waiting for the first movement, as without hands-free
  const standing = reduceTracker({ ...initialTrackerState }, { ...started, protocol: 'balance-sbs', arming: 'waiting' })
  expect(instructionFor({ ...standing, pose: pose as never }).detail).toMatch(/^Stand ready/)
  const normal = reduceTracker(initialTrackerState, { ...started, hands_free: false, arming: null })
  expect(normal.arming).toBeNull()
})
