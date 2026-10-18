/**
 * Pure state for the tracker views: one reducer over the WebSocket messages and one
 * instruction table for the Home view. Nothing here recomputes reps or scores; counts,
 * phases, flags, and timings come from the service's `stand`, `rep_event`, `phase`, and
 * `session_summary` messages.
 */
import type {
  Baseline, HoldEndMessage, HoldStartMessage, PoseMessage, RepEventMessage, ResourcesMessage,
  SessionInfo, SessionSummary, StandMessage, StepMessage, TrackerMessage,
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
  /** Two-minute step test: every knee raise (`rep` is the right-knee count). */
  steps: StepMessage[]
  /** Balance holds: the open hold, and every ended hold. */
  holdStart: HoldStartMessage | null
  holds: HoldEndMessage[]
}

export const initialTrackerState: TrackerState = {
  connection: 'idle', error: '', session: null, pose: null, preview: null, phase: 'idle',
  reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null,
  resources: null, lastStoredId: null, baseline: null, inferenceMs: [], hipTrace: [],
  steps: [], holdStart: null, holds: [],
}

const HIP_TRACE_LENGTH = 90
const INFERENCE_WINDOW = 60

function resetAttempt(state: TrackerState): TrackerState {
  return {
    ...state, phase: 'idle', reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null, hipTrace: [],
    steps: [], holdStart: null, holds: [],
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
      }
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
    case 'phase':
      return { ...state, phase: String(message.phase) }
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
      return { ...resetAttempt(state), session: state.session ? { ...state.session, thresholds: next.thresholds, version: next.version } : state.session }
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
  return isTimedProtocol(state) && state.phase === 'done'
}

/** Protocols that time a window or a hold rather than counting to a target. */
export function isTimedProtocol(state: Pick<TrackerState, 'session'>): boolean {
  const exercise = state.session?.exercise
  return exercise === 'step_test' || exercise === 'balance'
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
 * Per-protocol instruction tables for the step test and the balance holds, keyed by
 * the counter's phase (`steps.py`, `balance.py`). Balance phases carry the side to lift
 * next, so the table alone tells the person which knee or leg. Missing phases fall back
 * to `INSTRUCTIONS`.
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
}

export function instructionFor(state: TrackerState, protocol?: string): Instruction {
  const table = PROTOCOL_INSTRUCTIONS[state.session?.protocol ?? protocol ?? ''] ?? {}
  const pick = (key: string) => table[key] ?? INSTRUCTIONS[key]
  if (state.summary || state.connection === 'stopped') return attemptComplete(state) || state.summary ? pick('done')! : INSTRUCTIONS.stopped!
  if (state.connection !== 'running') return pick('idle')!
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
 * The Clinic view's numbers for the step test and the balance holds: steps and steps
 * per minute; hold seconds per side. Everything comes from the service's `step`,
 * `hold_start`, `hold_end`, and `session_summary` messages.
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
  return 0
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
  const statuses = state.repEvents.map(rep => rep.quality?.status)
  if (statuses.includes('invalid')) return 'invalid'
  if (statuses.includes('review')) return 'review'
  return statuses.length ? 'pass' : 'pending'
}

export function allFlags(state: TrackerState): string[] {
  const flags = new Set<string>()
  state.stands.forEach(stand => stand.flags.forEach(flag => flags.add(flag)))
  state.repEvents.forEach(rep => rep.flags.forEach(flag => flags.add(flag)))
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

export function formatSeconds(ms: number | null | undefined, digits = 2): string {
  return ms == null ? '—' : `${(ms / 1000).toFixed(digits)} s`
}

export const SKELETON: [number, number][] = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12],
  [11, 13], [13, 15], [12, 14], [14, 16], [0, 1], [0, 2], [1, 3], [2, 4],
]
