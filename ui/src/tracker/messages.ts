/**
 * Pure state for the tracker views: one reducer over the WebSocket messages and one
 * instruction table for the Home view. Nothing here recomputes reps or scores; counts,
 * phases, flags, and timings come from the service's `stand`, `rep_event`, `phase`, and
 * `session_summary` messages.
 */
import type {
  Baseline, PoseMessage, RepEventMessage, ResourcesMessage, SessionInfo, SessionSummary,
  StandMessage, TrackerMessage,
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
}

export const initialTrackerState: TrackerState = {
  connection: 'idle', error: '', session: null, pose: null, preview: null, phase: 'idle',
  reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null,
  resources: null, lastStoredId: null, baseline: null, inferenceMs: [], hipTrace: [],
}

const HIP_TRACE_LENGTH = 90
const INFERENCE_WINDOW = 60

function resetAttempt(state: TrackerState): TrackerState {
  return { ...state, phase: 'idle', reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null, hipTrace: [] }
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

export function attemptComplete(state: TrackerState): boolean {
  const target = targetReps(state)
  return target !== null && state.reps >= target
}

export interface Instruction { text: 'Sit' | 'Stand up' | 'Sit down' | 'Done'; detail: string }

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

export function instructionFor(state: TrackerState): Instruction {
  if (state.summary || state.connection === 'stopped') return attemptComplete(state) || state.summary ? INSTRUCTIONS.done! : INSTRUCTIONS.stopped!
  if (state.connection !== 'running') return INSTRUCTIONS.idle!
  if (attemptComplete(state)) return INSTRUCTIONS.done!
  if (state.pose && !state.pose.keypoints) return INSTRUCTIONS.unseen!
  if (state.phase === 'idle') return INSTRUCTIONS.waiting!
  return INSTRUCTIONS[state.phase] ?? INSTRUCTIONS.waiting!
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
