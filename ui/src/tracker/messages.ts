/**
 * Pure state for the tracker views: one reducer over the WebSocket messages and one
 * instruction table for the Home view. Nothing here recomputes reps or scores; counts,
 * phases, flags, and timings come from the service's `stand`, `rep_event`, `phase`, and
 * `session_summary` messages.
 */
import type {
  Baseline, PhaseMessage, PoseMessage, RepEventMessage, ResourcesMessage, SessionInfo, SessionSummary,
  StandMessage, TrackerMessage, TrialMessage, TugResultMessage,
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
}

export const initialTrackerState: TrackerState = {
  connection: 'idle', error: '', session: null, pose: null, preview: null, phase: 'idle',
  reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null,
  resources: null, lastStoredId: null, baseline: null, inferenceMs: [], hipTrace: [],
  trials: [], tugResult: null, phaseLog: [], cueMs: null,
}

const HIP_TRACE_LENGTH = 90
const INFERENCE_WINDOW = 60

function resetAttempt(state: TrackerState): TrackerState {
  return {
    ...state, phase: 'idle', reps: 0, stands: [], repEvents: [], shallowAttempts: 0, cue: '', summary: null, hipTrace: [],
    trials: [], tugResult: null, phaseLog: [], cueMs: null,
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

export function attemptComplete(state: TrackerState): boolean {
  const target = targetReps(state)
  if (state.session?.exercise === 'tug') return state.tugResult !== null
  if (state.session?.exercise === 'gait') return state.trials.length >= GAIT_TRIALS
  return target !== null && state.reps >= target
}

/** The four-metre protocol times two walks and keeps the faster one. */
export const GAIT_TRIALS = 2

export type InstructionText = 'Sit' | 'Stand up' | 'Sit down' | 'Done' | 'Stand still' | 'Walk' | 'Turn' | 'Walk back' | 'Rest'

export interface Instruction { text: InstructionText; detail: string }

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

/**
 * The walking tests replace the chair-stand entries for the phases they share and add
 * their own. Gait (`gait-4m`): stand behind the start line, walk at your normal pace to
 * the far line, then come back for the second walk. TUG (`tug`): stand up, walk to the
 * marker, turn, come back and sit; the clinician gives the spoken "Go".
 */
export const WALKING_INSTRUCTIONS: Record<string, Record<string, Instruction>> = {
  gait: {
    idle: { text: 'Stand still', detail: 'Stand with both feet at the start line. Press Start when you are ready.' },
    waiting: { text: 'Stand still', detail: 'Stand still behind the start line so the camera can see you.' },
    unseen: { text: 'Stand still', detail: 'We cannot see you. Move so your whole body is in view.' },
    ready: { text: 'Walk', detail: 'Walk at your normal pace to the line, and keep going until you are past it.' },
    walking: { text: 'Walk', detail: 'Keep walking at your normal pace, all the way past the line.' },
    finished: { text: 'Walk back', detail: 'Well done. Walk back to the start line and stand still for the second walk.' },
    done: { text: 'Done', detail: 'Both walks are done. You can rest now.' },
  },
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

function instructionTable(state: TrackerState): Record<string, Instruction> {
  const exercise = state.session?.exercise ?? ''
  return { ...INSTRUCTIONS, ...(WALKING_INSTRUCTIONS[exercise] ?? {}) }
}

export function instructionFor(state: TrackerState): Instruction {
  const table = instructionTable(state)
  if (state.summary || state.connection === 'stopped') return attemptComplete(state) || state.summary ? table.done! : table.stopped!
  if (state.connection !== 'running') return table.idle!
  if (attemptComplete(state)) return table.done!
  if (state.pose && !state.pose.keypoints) return table.unseen!
  if (state.phase === 'idle') return table.waiting!
  return table[state.phase] ?? table.waiting!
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

export function formatSeconds(ms: number | null | undefined, digits = 2): string {
  return ms == null ? '—' : `${(ms / 1000).toFixed(digits)} s`
}

export const SKELETON: [number, number][] = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12],
  [11, 13], [13, 15], [12, 14], [14, 16], [0, 1], [0, 2], [1, 3], [2, 4],
]
