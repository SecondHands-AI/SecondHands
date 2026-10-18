/** Messages of the tracker WebSocket (`/api/tracker`), as the Python service sends them. */

export type Keypoint = [number, number, number]

export interface Angles {
  left_knee: number | null
  right_knee: number | null
  trunk_lean: number | null
  leg_drop: number | null
}

export interface PoseMessage {
  type: 'pose'
  session_id: string
  version: number
  frame_id: number
  captured_ms: number
  inference_ms: number | null
  runtime: string
  model: string
  keypoints: Keypoint[] | null
  image_size: [number, number]
  angles: Angles
  phase: string
  rep: number
  person_confidence: number
  box?: [number, number, number, number] | null
  lock?: string
  preview?: string
}

export interface PhaseMessage {
  type: 'phase'
  session_id: string
  phase: string
  t_ms: number
  rep: number
}

export interface StandMessage {
  type: 'stand'
  session_id: string
  rep: number
  t_ms: number
  rise_start_ms: number
  rise_ms: number
  flags: string[]
}

export interface RepQuality { status: 'pass' | 'review' | 'invalid'; tracked_fraction?: number; longest_gap_ms?: number }

export interface RepEventMessage {
  type: 'rep_event'
  session_id: string
  exercise: string
  rep: number
  phase: string
  duration_ms: number
  rise_ms?: number
  sit_ms?: number
  descent_ms?: number
  depth_score: number
  lean_peak_deg?: number
  quality: RepQuality
  flags: string[]
  cues: string[]
  source: string
}

export interface ShallowAttemptMessage { type: 'shallow_attempt'; rep: number; t_ms: number; cues: string[] }

/** The marked walking course: two lines on one normalised image axis and their distance. */
export interface Course { axis: 'x' | 'y'; start: number; finish: number; metres: number; band: number }

/** One timed four-metre walk (`gait-4m`): the service's `trial` event. */
export interface TrialMessage {
  type: 'trial'
  trial: number
  walk_start_ms: number
  walk_end_ms: number
  elapsed_ms: number
  elapsed_s: number
  metres: number
  speed_m_s: number | null
  status: 'completed' | 'invalid'
  quality: RepQuality
  flags: string[]
  cues: string[]
}

/** The timed up and go result: cue (or first movement) to seat contact, with phase times. */
export interface TugResultMessage {
  type: 'tug_result'
  start_ms: number
  start_rule: 'cue' | 'first_movement'
  cue_ms: number | null
  first_movement_ms: number
  seated_ms: number
  total_ms: number
  total_s: number
  phases: Record<string, number | null>
  quality: RepQuality
  flags: string[]
  cues: string[]
}

/** One qualifying knee raise of the two-minute step test; `rep` is the right-knee count. */
export interface StepMessage {
  type: 'step'
  session_id: string
  rep: number
  side: 'right' | 'left'
  side_count: number
  counted: boolean
  t_ms: number
  lift_start_ms: number
  rise_ms: number
  elapsed_ms: number | null
  flags: string[]
}

export interface HoldStartMessage {
  type: 'hold_start'
  session_id: string
  side: 'right' | 'left' | 'both'
  stance_side: string
  attempt: number
  t_ms: number
  target_ms: number
  flags: string[]
}

export interface HoldEndMessage {
  type: 'hold_end'
  session_id: string
  side: 'right' | 'left' | 'both'
  stance_side: string
  attempt: number
  rep: number
  t_ms: number
  start_ms: number
  held_ms: number
  target_ms: number
  target_reached: boolean
  reason: string
  status: string
  quality: RepQuality
  flags: string[]
  cues: string[]
}

export interface HoldResult {
  held_ms: number | null
  target_reached: boolean
  reason: string | null
  status: string
  stance_side?: string
}

export interface Baseline {
  session_id?: string
  recorded?: string
  reps?: number | null
  form_score?: number | null
  median_rep_ms?: number | null
  total_s?: number | null
}

export interface SessionInfo {
  session_id: string
  version: number
  protocol: string
  exercise: string
  participant_label: string
  target_reps: number | null
  thresholds: Record<string, number>
  course?: Course | null
  runtime: string
  model: string
  baseline: Baseline | null
  model_load_ms?: number
  variant?: string | null
  window_s?: number | null
  target_s?: number | null
  /** Hands-free start: analysis waits for a raised hand (`waiting`), then a countdown. */
  hands_free?: boolean
  arming?: 'waiting' | 'countdown' | 'go' | null
}

export interface SessionSummary {
  type: 'session_summary'
  session_id: string
  exercise: string
  protocol: string
  reps: number
  cycles: number
  median_rep_ms: number | null
  form_score: number | null
  flags: string[]
  quality: 'pass' | 'review' | 'invalid'
  duration_ms: number
  median_inference_ms: number | null
  score?: Record<string, unknown>
  baseline?: Baseline
  baseline_delta?: { reps: number; form_score: number | null }
  stored?: boolean
  runtime?: string
  model?: string
  thresholds?: Record<string, number>
  course?: Course | null
  // Two-minute step test (`steps.py`) and balance holds (`balance.py`).
  steps?: number
  left_steps?: number
  steps_per_minute?: number | null
  elapsed_ms?: number
  status?: string
  rests?: number
  variant?: string
  target_s?: number
  hold_s?: Record<string, number | null>
  holds?: Record<string, HoldResult>
  all_targets_reached?: boolean
  complete?: boolean
  // System 1 phase classifier beside the rules (chair-stand protocols, when configured).
  classifier_agreement?: number | null
  classifier_median_ms?: number | null
  classifier_model?: string
  classifier_runtime?: string
}

export interface ResourcesMessage { type: 'resources'; cpu_percent: number; process_cpu_percent: number; process_rss_mb: number }

export interface SessionRow {
  /** Stopwatch time entered after the test, for validation. */
  reference_ms?: number | null
  trace_file?: string | null
  id: string
  participant_label: string
  protocol: string
  exercise: string
  started_at: string
  ended_at: string
  reps: number
  duration_ms: number | null
  quality: string | null
  runtime: string | null
  model: string | null
  median_inference_ms: number | null
  note: string
  is_baseline: boolean
  /** System 1 phase classifier's agreement with the rules, 0 to 1, when it ran. */
  classifier_agreement?: number | null
}

/**
 * The System 1 phase classifier's latest label (`classifier`, at most about 5 Hz). It runs
 * beside the rules on the chair-stand protocols and never changes counts or times.
 */
export interface ClassifierMessage {
  type: 'classifier'
  session_id?: string
  version?: number
  t_ms: number
  label: string
  confidence: number
  rule_phase: string
  agrees: boolean
  agreement: number
  inference_ms: number | null
  runtime: string
  model: string
}

export interface ProtocolInfo {
  id: string
  exercise: string
  counter: string
  target_reps: number | null
  thresholds: Record<string, number>
  course?: Course | null
  variant?: string | null
  window_s?: number | null
  threshold_s?: number | null
}

export type TrackerMessage = Record<string, unknown> & { type: string }

export interface StartOptions {
  protocol: string
  participant_label: string
  camera_index: number
  thresholds?: Record<string, number>
  course?: Partial<Course>
  preview?: boolean
  /** Wait for a raised hand and a three-second countdown before the attempt begins. */
  hands_free?: boolean
  /** Save every frame's joints (never video) to a trace file for training and validation. */
  record_trace?: boolean
}
