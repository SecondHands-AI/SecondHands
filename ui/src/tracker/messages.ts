/**
 * Pure state for the tracker views: one reducer over the WebSocket messages and one
 * instruction table for the Home view. Nothing here recomputes reps or scores; counts,
 * phases, flags, and timings come from the service's `stand`, `rep_event`, `phase`, and
 * `session_summary` messages.
 */
import type {
  Baseline, ClassifierMessage, HoldEndMessage, HoldStartMessage, PhaseMessage, PoseMessage, RepEventMessage, ResourcesMessage,
  SessionInfo, SessionSummary, StandMessage, StepMessage, TrackerMessage, TrialMessage, TugResultMessage,
} from './types'

export type Connection = 'idle' | 'connecting' | 'running' | 'stopping' | 'stopped'

export interface TrackerState {
  connection: Connection
  error: string
  session: SessionInfo | null
  pose: PoseMessage | null
  preview: string | null
  phase: string
  reps: number
  stands: StandMessage[]
  repEvents: RepEventMessage[]
  shallowAttempts: number
  cue: string
  summary: SessionSummary | null
  resources: ResourcesMessage | null
  lastStoredId: string | null
  baseline: Baseline | null
  inferenceMs: number[]
  hipTrace: [number, number][]
  /** Walking tests: the gait trials, the TUG result, and every phase change with its time. */
  trials: TrialMessage[]
  tugResult: TugResultMessage | null
  phaseLog: PhaseMessage[]
  cueMs: number | null
  /** Two-minute step test: every knee raise (`rep` is the right-knee count). */
  steps: StepMessage[]
  /** Balance holds: the open hold, and every ended hold. */
  holdStart: HoldStartMessage | null
  holds: HoldEndMessage[]
  /** The System 1 phase classifier's latest label; display only, never a count. */
  classifier: ClassifierMessage | null
  /** Hands-free start: waiting for the raised hand, or counting down; null once the attempt runs. */
  arming: 'waiting' | 'countdown' | null
  countdown: number | null
}

export const initialTrackerState: TrackerState = {
  connection: 'idle', error: '', session: null, pose: null, preview: null, phase: 'idle',
  reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null,
  resources: null, lastStoredId: null, baseline: null, inferenceMs: [], hipTrace: [],
  trials: [], tugResult: null, phaseLog: [], cueMs: null,
  steps: [], holdStart: null, holds: [], classifier: null, arming: null, countdown: null,
}

const HIP_TRACE_LENGTH = 90
const INFERENCE_WINDOW = 60

function resetAttempt(state: TrackerState): TrackerState {
  return {
    ...state, phase: 'idle', reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null, hipTrace: [],
    trials: [], tugResult: null, phaseLog: [], cueMs: null,
    steps: [], holdStart: null, holds: [], classifier: null,
  }
}

function hipMidpoint(pose: PoseMessage): [number, number] | null {
  const points = pose.keypoints
  if (!points) return null
  const [lx, ly, lc] = points[11]!
  const [rx, ry, rc] = points[12]!
  if (lc < 0.5 || rc < 0.5) return null
  return [(lx + rx) / 2, (ly + ry) / 2]
}

/** Apply one service message. Unknown types leave the state untouched. */
export function reduceTracker(state: TrackerState, message: TrackerMessage): TrackerState {
  switch (message.type) {
    case 'connecting':
      return { ...state, connection: 'connecting', error: '' }
    case 'started': {
      const session = message as unknown as SessionInfo
      return {
        ...resetAttempt(state), connection: 'running', error: '', session, pose: null, preview: null,
        baseline: session.baseline ?? null, inferenceMs: [],
        arming: session.arming === 'waiting' ? 'waiting' : null, countdown: null,
      }
    }
    case 'arming': {
      const { state: step, remaining_s: remaining } = message as unknown as { state: string; remaining_s: number }
      if (step === 'go') return { ...resetAttempt(state), arming: null, countdown: null }
      return { ...state, arming: 'countdown', countdown: remaining }
    }
    case 'pose': {
      const pose = message as unknown as PoseMessage
      if (state.session && pose.version !== state.session.version) return state
      const hip = hipMidpoint(pose)
      const hipTrace = hip ? [...state.hipTrace.slice(-(HIP_TRACE_LENGTH - 1)), hip] : state.hipTrace
      const inferenceMs = pose.inference_ms == null ? state.inferenceMs
        : [...state.inferenceMs.slice(-(INFERENCE_WINDOW - 1)), pose.inference_ms]
      return { ...state, pose, preview: pose.preview ?? state.preview, phase: pose.phase, hipTrace, inferenceMs }
    }
    case 'classifier': {
      const classifier = message as unknown as ClassifierMessage
      if (state.session && classifier.version != null && classifier.version !== state.session.version) return state
      return { ...state, classifier }
    }
    case 'phase':
      return { ...state, phase: String(message.phase), phaseLog: [...state.phaseLog, message as unknown as PhaseMessage] }
    case 'trial': {
      const trial = message as unknown as TrialMessage
      return { ...state, trials: [...state.trials, trial], reps: trial.trial, cue: trial.cues[0] ?? '' }
    }
    case 'tug_result': {
      const result = message as unknown as TugResultMessage
      return { ...state, tugResult: result, reps: 1, cue: result.cues[0] ?? '' }
    }
    case 'cue':
      return message.accepted ? { ...state, cueMs: Number(message.t_ms) } : state
    case 'stand': {
      const stand = message as unknown as StandMessage
      return { ...state, stands: [...state.stands, stand], reps: stand.rep, cue: '' }
    }
    case 'rep_event': {
      const rep = message as unknown as RepEventMessage
      const chairStand = state.session?.exercise !== 'squat'
      return {
        ...state, repEvents: [...state.repEvents, rep], reps: chairStand ? state.reps : rep.rep,
        cue: rep.cues[0] ?? '',
      }
    }
    case 'shallow_attempt':
      return { ...state, shallowAttempts: state.shallowAttempts + 1, cue: String((message.cues as string[] | undefined)?.[0] ?? '') }
    case 'step': {
      const step = message as unknown as StepMessage
      return { ...state, steps: [...state.steps, step], reps: step.rep, cue: '' }
    }
    case 'hold_start':
      return { ...state, holdStart: message as unknown as HoldStartMessage, cue: '' }
    case 'hold_end': {
      const hold = message as unknown as HoldEndMessage
      return { ...state, holds: [...state.holds, hold], holdStart: null, reps: hold.rep, cue: hold.cues[0] ?? '' }
    }
    case 'thresholds': {
      const next = message as unknown as SessionInfo
      return { ...resetAttempt(state), session: state.session ? { ...state.session, thresholds: next.thresholds, course: next.course ?? state.session.course, version: next.version } : state.session }
    }
    case 'session_summary':
      return { ...state, summary: message as unknown as SessionSummary, baseline: (message as unknown as SessionSummary).baseline ?? state.baseline }
    case 'stopped':
      return { ...state, connection: 'stopped', lastStoredId: (message.session_id as string | null) ?? state.lastStoredId, pose: null }
    case 'baseline':
      return { ...state, baseline: message as unknown as Baseline }
    case 'resources':
      return { ...state, resources: message as unknown as ResourcesMessage }
    case 'error': {
      const fatal = Boolean(message.fatal)
      return { ...state, error: String(message.message ?? 'Command rejected'), connection: fatal ? 'stopped' : state.connection === 'connecting' ? 'idle' : state.connection }
    }
    case 'disconnected':
      return { ...state, connection: state.connection === 'idle' ? 'idle' : 'stopped', pose: null, error: state.error || (state.connection === 'running' ? 'Connection to the service was lost.' : '') }
    default:
      return state
  }
}

/** Rep count the Home view shows as dots; chair stands count full stands, squats count reps. */
export function targetReps(state: TrackerState): number | null {
  return state.session?.target_reps ?? null
}

/** The step test and the balance holds end on their own clock: the counter says `done`. */
export function attemptComplete(state: TrackerState): boolean {
  const target = targetReps(state)
  if (target !== null && state.reps >= target) return true
  const exercise = state.session?.exercise
  if (exercise === 'tug') return state.tugResult !== null
  if (exercise === 'gait') return state.trials.length >= GAIT_TRIALS
  return isTimedProtocol(state) && state.phase === 'done'
}

/** The four-metre protocol times two walks and keeps the faster one. */
export const GAIT_TRIALS = 2

/** Protocols that time a window or a hold rather than counting to a target. */
export function isTimedProtocol(state: Pick<TrackerState, 'session'>): boolean {
  const exercise = state.session?.exercise
  return exercise === 'step_test' || exercise === 'balance'
}

/** Protocols whose Clinic numbers come from `metricsFor` rather than the chair-stand stats. */
export function isWalkingProtocol(state: Pick<TrackerState, 'session' | 'summary'>): boolean {
  const exercise = state.session?.exercise ?? state.summary?.exercise
  return exercise === 'gait' || exercise === 'tug'
}

export interface Instruction { text: string; detail: string }

/**
 * The Home view's single instruction, from the latest phase and the session state.
 * Clinicians can read this table as the complete list of what the person is told.
 */
export const INSTRUCTIONS: Record<string, Instruction> = {
  idle: { text: 'Sit', detail: 'Sit comfortably with your feet flat on the floor. Press Start when you are ready.' },
  waiting: { text: 'Sit', detail: 'Sit still for a moment so the camera can see you.' },
  unseen: { text: 'Sit', detail: 'We cannot see you. Move so your whole body is in view.' },
  seated: { text: 'Stand up', detail: 'All the way up, then sit back down.' },
  rising: { text: 'Stand up', detail: 'Keep going, all the way up.' },
  standing: { text: 'Sit down', detail: 'Slowly, back onto the chair.' },
  sitting: { text: 'Sit down', detail: 'Gently, all the way down.' },
  down: { text: 'Sit down', detail: 'Bend your knees and lower yourself.' },
  bottom: { text: 'Stand up', detail: 'Now push back up.' },
  up: { text: 'Stand up', detail: 'All the way up.' },
  done: { text: 'Done', detail: 'Well done. You can rest now.' },
  stopped: { text: 'Done', detail: 'Saved. You can start again whenever you like.' },
}

const STAND_STILL = 'Stand still'
const HOLD_STILL = 'Hold still'
const MARCH = 'March in place'
const STAND_IDLE: Instruction = { text: STAND_STILL, detail: 'Stand facing the camera with your whole body in view. Press Start when you are ready.' }
const STAND_WAITING: Instruction = { text: STAND_STILL, detail: 'Stand still for a moment so the camera can measure you.' }
const STAND_UNSEEN: Instruction = { text: STAND_STILL, detail: 'We cannot see you. Move so your whole body is in view.' }

/**
 * Per-protocol instruction tables, keyed by protocol id and then by the counter's phase
 * (`steps.py`, `balance.py`, `gait.py`, `tug.py`). Balance phases carry the side to lift
 * next, so the table alone tells the person which knee or leg. Missing phases fall back
 * to `INSTRUCTIONS` (the chair-stand table).
 */
export const PROTOCOL_INSTRUCTIONS: Record<string, Record<string, Instruction>> = {
  'step-2min': {
    idle: STAND_IDLE, waiting: STAND_WAITING, unseen: STAND_UNSEEN,
    ready: { text: MARCH, detail: 'Start with your right leg. Lift each knee to the marker, one after the other.' },
    stepping: { text: MARCH, detail: 'Keep lifting each knee to the marker. You may rest; the clock keeps going.' },
    resting: { text: MARCH, detail: 'Carry on when you are ready. The clock keeps going.' },
    done: { text: 'Done', detail: 'Time is up. Walk slowly for a minute to cool down.' },
  },
  'balance-sbs': {
    idle: { text: STAND_STILL, detail: 'Stand with your feet together, side by side. Press Start when you are ready.' },
    waiting: STAND_WAITING, unseen: STAND_UNSEEN,
    ready: { text: HOLD_STILL, detail: 'Feet together, side by side. Hold still until we say stop.' },
    holding: { text: HOLD_STILL, detail: 'Keep your feet together and stand as still as you can.' },
    recover: { text: 'Done', detail: 'You can relax now.' },
    done: { text: 'Done', detail: 'Well done. You can relax now.' },
  },
  'balance-knee-lift': {
    idle: STAND_IDLE, waiting: STAND_WAITING, unseen: STAND_UNSEEN,
    ready_right: { text: 'Lift your right knee', detail: 'Bend your hip and knee so your right foot leaves the floor. Balance on your left leg.' },
    holding_right: { text: HOLD_STILL, detail: 'Keep your right foot up and balance on your left leg.' },
    recover_right: { text: 'Lower your foot', detail: 'Put your right foot down and steady yourself.' },
    ready_left: { text: 'Lift your left knee', detail: 'Bend your hip and knee so your left foot leaves the floor. Balance on your right leg.' },
    holding_left: { text: HOLD_STILL, detail: 'Keep your left foot up and balance on your right leg.' },
    recover_left: { text: 'Lower your foot', detail: 'Put your left foot down and steady yourself.' },
    done: { text: 'Done', detail: 'Well done. Stand on both feet and relax.' },
  },
  'balance-side-leg': {
    idle: { text: STAND_STILL, detail: 'Stand with your feet together and heels touching. Press Start when you are ready.' },
    waiting: STAND_WAITING, unseen: STAND_UNSEEN,
    ready_right: { text: 'Lift your right leg', detail: 'A little out to the side, knee comfortably straight. Just clear the floor.' },
    holding_right: { text: HOLD_STILL, detail: 'Keep your right foot off the floor and balance on your left leg.' },
    recover_right: { text: 'Lower your foot', detail: 'Bring your right foot back beside your left and steady yourself.' },
    ready_left: { text: 'Lift your left leg', detail: 'A little out to the side, knee comfortably straight. Just clear the floor.' },
    holding_left: { text: HOLD_STILL, detail: 'Keep your left foot off the floor and balance on your right leg.' },
    recover_left: { text: 'Lower your foot', detail: 'Bring your left foot back beside your right and steady yourself.' },
    done: { text: 'Done', detail: 'Well done. Stand on both feet and relax.' },
  },
  // Four-metre gait speed (`gait-4m`): stand behind the start line, walk at your normal
  // pace to the far line, then come back for the second walk.
  'gait-4m': {
    idle: { text: STAND_STILL, detail: 'Stand with both feet at the start line. Press Start when you are ready.' },
    waiting: { text: STAND_STILL, detail: 'Stand still behind the start line so the camera can see you.' },
    unseen: STAND_UNSEEN,
    ready: { text: 'Walk', detail: 'Walk at your normal pace to the line, and keep going until you are past it.' },
    walking: { text: 'Walk', detail: 'Keep walking at your normal pace, all the way past the line.' },
    finished: { text: 'Walk back', detail: 'Well done. Walk back to the start line and stand still for the second walk.' },
    done: { text: 'Done', detail: 'Both walks are done. You can rest now.' },
  },
  // Timed up and go (`tug`): stand up, walk to the marker, turn, come back and sit; the
  // clinician gives the spoken "Go".
  tug: {
    idle: { text: 'Sit', detail: 'Sit back in the chair with your feet on the floor. Press Start when you are ready.' },
    waiting: { text: 'Sit', detail: 'Sit still for a moment so the camera can see you.' },
    unseen: { text: 'Sit', detail: 'We cannot see you. Move so your whole body is in view.' },
    seated: { text: 'Sit', detail: 'When you hear "Go": stand up, walk to the marker, turn, come back and sit.' },
    rising: { text: 'Stand up', detail: 'Stand up, walk to the marker, turn, come back and sit.' },
    standing: { text: 'Walk', detail: 'Walk at your usual pace to the marker.' },
    walking_out: { text: 'Walk', detail: 'Walk at your usual pace to the marker, then turn around.' },
    turn: { text: 'Turn', detail: 'Turn around and walk back to the chair.' },
    walking_back: { text: 'Walk back', detail: 'Walk back to the chair and sit down.' },
    sitting: { text: 'Sit down', detail: 'Gently, all the way down.' },
    done: { text: 'Done', detail: 'Well done. You can rest now.' },
  },
}

/** The countdown is spoken and shown as words: the Home view shows no numbers. */
const COUNTDOWN_WORDS: Record<number, string> = { 3: 'Three', 2: 'Two', 1: 'One' }

export function instructionFor(state: TrackerState, protocol?: string): Instruction {
  const table = PROTOCOL_INSTRUCTIONS[state.session?.protocol ?? protocol ?? ''] ?? {}
  const pick = (key: string) => table[key] ?? INSTRUCTIONS[key]
  if (state.summary || state.connection === 'stopped') return attemptComplete(state) || state.summary ? pick('done')! : INSTRUCTIONS.stopped!
  if (state.connection !== 'running') return pick('idle')!
  if (state.arming) {
    if (state.pose && !state.pose.keypoints) return pick('unseen')!
    const seatedStart = pick('idle')!.text === 'Sit'
    if (state.arming === 'waiting') return {
      text: 'Raise your hand',
      detail: `${seatedStart ? 'Sit' : 'Stand'} ready, then raise one hand above your head for a moment to begin.`,
    }
    return { text: COUNTDOWN_WORDS[state.countdown ?? 0] ?? 'Get ready', detail: 'Lower your hand and get ready.' }
  }
  if (attemptComplete(state)) return pick('done')!
  if (state.pose && !state.pose.keypoints) return pick('unseen')!
  if (state.phase === 'idle') return pick('waiting')!
  return pick(state.phase) ?? pick('waiting')!
}

export interface Metric { label: string; value: string }

function holdLabel(side: string): string {
  return side === 'both' ? 'feet together' : `${side} lifted`
}

/**
 * The Clinic view's numbers for the protocols that do not count chair stands: steps and
 * steps per minute; hold seconds per side; gait trial times and speeds in m/s with the
 * selected (faster) trial; the TUG total in seconds with its phase times. Everything
 * comes from the service's `step`, `hold_start`, `hold_end`, `trial`, `tug_result`, and
 * `session_summary` messages (via `walkResult` for the walking tests).
 */
export function metricsFor(state: TrackerState): Metric[] {
  const exercise = state.session?.exercise ?? state.summary?.exercise
  const summary = state.summary
  if (exercise === 'step_test') {
    const lastStep = state.steps.at(-1)
    const elapsedMs = summary?.elapsed_ms ?? lastStep?.elapsed_ms ?? null
    const steps = summary?.steps ?? state.reps
    const perMinute = summary?.steps_per_minute ?? (elapsedMs ? steps / (elapsedMs / 60000) : null)
    const windowS = state.session?.window_s ?? 120
    return [
      { label: 'right-knee raises', value: String(steps) },
      { label: 'left raises', value: String(summary?.left_steps ?? state.steps.filter(s => s.side === 'left').length) },
      { label: 'steps per minute', value: perMinute == null ? '—' : perMinute.toFixed(1) },
      { label: `elapsed of ${windowS} s`, value: formatSeconds(elapsedMs, 0) },
      { label: 'status', value: summary?.status ?? (state.phase === 'done' ? 'completed' : state.phase) },
    ]
  }
  if (exercise === 'balance') {
    const sides = state.session?.variant === 'side-by-side' ? ['both'] : ['right', 'left']
    const byEvent = new Map<string, HoldEndMessage>()
    state.holds.forEach(hold => { if (!byEvent.has(hold.side)) byEvent.set(hold.side, hold) })
    const metrics: Metric[] = sides.map(side => {
      const result = summary?.holds?.[side]
      const held = result ? result.held_ms : byEvent.get(side)?.held_ms ?? null
      const reached = result ? result.target_reached : byEvent.get(side)?.target_reached ?? false
      const reason = result ? result.reason : byEvent.get(side)?.reason ?? null
      const live = !result && !byEvent.has(side) && state.holdStart?.side === side && state.pose
        ? Math.max(state.pose.captured_ms - state.holdStart.t_ms, 0) : null
      const value = live != null ? `${formatSeconds(live, 1)} …` : held == null ? '—'
        : `${formatSeconds(held, 2)}${reached ? ' ✓' : reason ? ` (${reason})` : ''}`
      return { label: `${holdLabel(side)} hold`, value }
    })
    const target = state.session?.target_s ?? summary?.target_s
    metrics.push({ label: 'target per hold', value: target == null ? '—' : `${target} s` })
    return metrics
  }
  const walk = walkResult(state)
  if (walk?.kind === 'gait') {
    const selected = walk.selectedTrial ? ` (trial ${walk.selectedTrial}, faster)` : ''
    const reference = walk.belowReference ? ` · at or below ${walk.referenceSpeedMs} m/s` : ''
    const metrics: Metric[] = [
      { label: `selected speed${selected}${reference}`, value: walk.selectedSpeedMs == null ? '—' : `${walk.selectedSpeedMs.toFixed(2)} m/s` },
      { label: 'selected time over 4 m', value: walk.selectedTimeS == null ? '—' : `${walk.selectedTimeS.toFixed(2)} s` },
    ]
    for (let number = 1; number <= GAIT_TRIALS; number++) {
      const trial = walk.trials.find(t => t.trial === number)
      const detail = trial ? ` · ${trial.elapsedS.toFixed(2)} s${trial.quality && trial.quality !== 'pass' ? ` · ${trial.quality}` : ''}` : ' · not yet'
      metrics.push({ label: `trial ${number}${detail}`, value: trial ? (trial.speedMs == null ? 'invalid' : `${trial.speedMs.toFixed(2)} m/s`) : '—' })
    }
    return metrics
  }
  if (walk?.kind === 'tug') {
    const start = walk.startRule === 'first_movement' ? ' (from first movement, no cue)' : walk.startRule === 'cue' ? ' (from the cue)' : ''
    const reference = walk.aboveReference ? ` · ${walk.referenceS} s or longer` : ''
    return [
      { label: `TUG total${start}${reference}`, value: walk.totalS == null ? '—' : `${walk.totalS.toFixed(2)} s` },
      ...walk.phases.map(({ phase, ms }) => ({ label: phase.replace('_', ' '), value: formatSeconds(ms) })),
    ]
  }
  return []
}

/** Progress through the attempt, 0 to 1, for the Home view's bar on timed protocols. */
export function progressFor(state: TrackerState): number {
  const exercise = state.session?.exercise
  if (state.summary || state.phase === 'done') return 1
  if (exercise === 'step_test') {
    const windowMs = (state.session?.window_s ?? 120) * 1000
    const elapsed = state.steps.at(-1)?.elapsed_ms ?? 0
    return Math.min(Math.max(elapsed / windowMs, 0), 1)
  }
  if (exercise === 'balance') {
    const sides = state.session?.variant === 'side-by-side' ? 1 : 2
    const done = new Set(state.holds.map(hold => hold.side)).size
    const targetMs = (state.session?.target_s ?? 5) * 1000
    const live = state.holdStart && state.pose ? Math.min(Math.max(state.pose.captured_ms - state.holdStart.t_ms, 0) / targetMs, 1) : 0
    return Math.min((done + live) / sides, 1)
  }
  if (exercise === 'gait') {
    const walking = state.phase === 'walking' ? 0.5 : 0
    return Math.min((state.trials.length + walking) / GAIT_TRIALS, 1)
  }
  if (exercise === 'tug') {
    if (state.tugResult) return 1
    const index = TUG_PHASES.indexOf(state.phase)
    return index < 0 ? 0 : (index + 1) / (TUG_PHASES.length + 1)
  }
  return 0
}

export interface GaitResult {
  kind: 'gait'
  trials: { trial: number; elapsedS: number; speedMs: number | null; status: string; quality: string | null; flags: string[] }[]
  selectedTrial: number | null
  selectedSpeedMs: number | null
  selectedTimeS: number | null
  belowReference: boolean
  referenceSpeedMs: number
}

export interface TugResult {
  kind: 'tug'
  totalS: number | null
  startRule: string | null
  phases: { phase: string; ms: number | null }[]
  aboveReference: boolean
  referenceS: number
  flags: string[]
}

export const TUG_PHASES = ['rising', 'walking_out', 'turn', 'walking_back', 'sitting']
const GAIT_REFERENCE_M_S = 0.8
const TUG_REFERENCE_S = 12

/**
 * The walking-test result for the Clinic view: speeds in m/s for the gait trials, the
 * TUG total in seconds with its phase times. Numbers come from the service's `trial`,
 * `tug_result`, and `session_summary` messages; nothing is recomputed from poses.
 */
export function walkResult(state: TrackerState): GaitResult | TugResult | null {
  const exercise = state.session?.exercise ?? state.summary?.exercise
  const score = (state.summary?.score ?? {}) as Record<string, unknown>
  if (exercise === 'gait') {
    const trials = state.trials.map(t => ({
      trial: t.trial, elapsedS: t.elapsed_s, speedMs: t.speed_m_s, status: t.status, quality: t.quality?.status ?? null, flags: t.flags,
    }))
    const valid = trials.filter(t => t.status === 'completed' && t.speedMs !== null)
    const fastest = valid.length ? valid.reduce((a, b) => (b.speedMs! > a.speedMs! ? b : a)) : null
    const selectedSpeed = (score.selected_speed_m_s as number | null | undefined) ?? fastest?.speedMs ?? null
    return {
      kind: 'gait', trials,
      selectedTrial: (score.selected_trial as number | null | undefined) ?? fastest?.trial ?? null,
      selectedSpeedMs: selectedSpeed,
      selectedTimeS: (score.selected_time_s as number | null | undefined) ?? fastest?.elapsedS ?? null,
      belowReference: selectedSpeed !== null && selectedSpeed <= GAIT_REFERENCE_M_S,
      referenceSpeedMs: GAIT_REFERENCE_M_S,
    }
  }
  if (exercise === 'tug') {
    const result = state.tugResult
    const phases = (result?.phases ?? score.phases ?? {}) as Record<string, number | null>
    const totalS = result?.total_s ?? (score.total_s as number | null | undefined) ?? null
    return {
      kind: 'tug', totalS,
      startRule: result?.start_rule ?? (score.start_rule as string | null | undefined) ?? null,
      phases: TUG_PHASES.map(phase => ({ phase, ms: phases[phase] ?? null })),
      aboveReference: totalS !== null && totalS >= TUG_REFERENCE_S,
      referenceS: TUG_REFERENCE_S,
      flags: result?.flags ?? (score.flags as string[] | undefined) ?? [],
    }
  }
  return null
}

export interface RepRow {
  rep: number
  sitToStandMs: number | null
  standToSitMs: number | null
  durationMs: number | null
  leanPeakDeg: number | null
  depthScore: number | null
  quality: string | null
  flags: string[]
}

/** One row per counted rep: the stand gives the rise, the completed cycle gives the sit. */
export function repRows(state: Pick<TrackerState, 'stands' | 'repEvents'>): RepRow[] {
  const cycles = new Map(state.repEvents.map(rep => [rep.rep, rep]))
  if (state.stands.length === 0) {
    return state.repEvents.map(rep => ({
      rep: rep.rep, sitToStandMs: rep.rise_ms ?? rep.descent_ms ?? null, standToSitMs: rep.sit_ms ?? null,
      durationMs: rep.duration_ms, leanPeakDeg: rep.lean_peak_deg ?? null, depthScore: rep.depth_score,
      quality: rep.quality?.status ?? null, flags: rep.flags,
    }))
  }
  return state.stands.map(stand => {
    const cycle = cycles.get(stand.rep)
    return {
      rep: stand.rep, sitToStandMs: stand.rise_ms, standToSitMs: cycle?.sit_ms ?? null,
      durationMs: cycle?.duration_ms ?? null, leanPeakDeg: cycle?.lean_peak_deg ?? null,
      depthScore: cycle?.depth_score ?? null, quality: cycle?.quality?.status ?? null,
      flags: Array.from(new Set([...stand.flags, ...(cycle?.flags ?? [])])),
    }
  })
}

/** Quality of the attempt so far: the worst rep status, or the summary once it exists. */
export function qualityStatus(state: TrackerState): 'pass' | 'review' | 'invalid' | 'pending' {
  if (state.summary) return state.summary.quality
  const statuses = [...state.repEvents, ...state.trials, ...(state.tugResult ? [state.tugResult] : [])].map(item => item.quality?.status)
  if (statuses.includes('invalid')) return 'invalid'
  if (statuses.includes('review')) return 'review'
  return statuses.length ? 'pass' : 'pending'
}

export function allFlags(state: TrackerState): string[] {
  const flags = new Set<string>()
  state.stands.forEach(stand => stand.flags.forEach(flag => flags.add(flag)))
  state.repEvents.forEach(rep => rep.flags.forEach(flag => flags.add(flag)))
  state.trials.forEach(trial => trial.flags.forEach(flag => flags.add(flag)))
  state.tugResult?.flags.forEach(flag => flags.add(flag))
  state.summary?.flags.forEach(flag => flags.add(flag))
  return Array.from(flags).sort()
}

/**
 * Total time in milliseconds: from the first seat-off to the target stand once reached
 * (the 5xSTS clock), else to the latest frame.
 */
export function totalTimeMs(state: TrackerState): number | null {
  const first = state.stands[0]
  if (!first) return null
  const target = targetReps(state)
  if (target !== null && state.stands.length >= target) return state.stands[target - 1]!.t_ms - first.rise_start_ms
  const now = state.pose?.captured_ms ?? state.stands.at(-1)!.t_ms
  return Math.max(now - first.rise_start_ms, 0)
}

export function median(values: number[]): number | null {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2
}

export interface ClassifierView {
  label: string | null
  confidencePct: number | null
  agreementPct: number | null
  /** `NPU` for the QNN HTP runtime, `CPU` otherwise. */
  device: 'NPU' | 'CPU'
  runtime: string
  ms: number | null
}

/**
 * The Clinic panel for the System 1 phase classifier: the live label while a session
 * runs, then the stored agreement from the summary. `null` when the model did not run.
 */
export function classifierView(state: Pick<TrackerState, 'classifier' | 'summary'>): ClassifierView | null {
  const live = state.classifier
  const summary = state.summary
  const stored = summary?.classifier_model ? summary : null
  if (!live && !stored) return null
  const runtime = live?.runtime ?? stored?.classifier_runtime ?? 'executorch-xnnpack'
  const agreement = stored?.classifier_agreement ?? live?.agreement ?? null
  return {
    label: live?.label ?? null,
    confidencePct: live ? Math.round(live.confidence * 100) : null,
    agreementPct: agreement == null ? null : Math.round(agreement * 100),
    device: runtime.includes('qnn') ? 'NPU' : 'CPU',
    runtime,
    ms: stored?.classifier_median_ms ?? live?.inference_ms ?? null,
  }
}

export function formatSeconds(ms: number | null | undefined, digits = 2): string {
  return ms == null ? '—' : `${(ms / 1000).toFixed(digits)} s`
}

export const SKELETON: [number, number][] = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12],
  [11, 13], [13, 15], [12, 14], [14, 16], [0, 1], [0, 2], [1, 3], [2, 4],
]
