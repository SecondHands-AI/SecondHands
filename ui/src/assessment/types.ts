export type Source = 'camera' | 'replay'
export type Phase = 'seated' | 'rising' | 'standing' | 'lowering' | 'unknown'
export type Outcome = 'COMPLETE' | 'INCOMPLETE' | 'INTERRUPTED' | 'INVALID'
export type Joints = number[][]
export interface Protocol {
  id: string; name: string; version: string; draft: boolean; target_reps: number
  timing: string; instructions: string[]; thresholds: Record<string, number>
}
export interface Quality { valid: boolean; reasons: string[] }
export interface Reference {
  id: string; position: 'seated' | 'standing'; frame_id: number; captured_ms: number
  accepted: boolean; image_url: string | null; keypoints: Joints
  features: { hip_height: number; relative_hip_height?: number }; source: Source
}
export interface Pose {
  type: 'pose'; session_id: string; frame_id: number; captured_ms: number
  inference_ms: number; runtime: string; model: string; keypoints: Joints
  angles: { left_knee: number | null; right_knee: number | null; trunk_lean: number | null }
  width: number; height: number; preview: string | null; elapsed_ms: number
  phase: Phase; reps: number; quality: Quality; source: Source
  features: { hip_height: number | null; relative_hip_height: number | null }
}
export interface RepEvent {
  type: 'rep_event'; id: string; session_id: string; exercise: string; rep: number
  phase: string; duration_ms: number; rise_ms: number | null; t_ms: number
  source: 'rules'; cues: string[]
}
export interface Summary {
  session_id: string; created_at: string; participant: string; protocol_id: string
  protocol_version: string; source: Source; exercise: string; reps: number; cycles: number
  outcome: Outcome; completion_ms: number | null; elapsed_ms: number
  median_rep_ms: number | null; form_score: number | null; reasons: string[]
  quality: Quality; runtime: string; model: string; recorded: boolean
  review_status: 'pending' | 'reviewed'; baseline: boolean
}
export interface TracePoint {
  t_ms: number; frame_id: number; hip_height: number | null
  relative_hip_height: number | null; phase: string; valid: boolean; keypoints?: Joints
}
export interface Observation {
  id: string; kind: 'quality' | 'movement'; t_ms: number; end_ms: number | null
  rep: number | null; title: string; description: string
}
export interface Review {
  notes: string; decisions: Record<string, 'confirmed' | 'dismissed'>
  manual_observations: { id: string; t_ms: number; text: string }[]
}
export interface Assessment extends Summary {
  schema_version: number; protocol: Protocol; references: Reference[]
  events: RepEvent[]; trace: TracePoint[]; observations: Observation[]
  review: Review; review_history: object[]
  recording: { url: string; duration_ms: number; format?: string } | null
  baseline_summary: Summary | null
}
export interface OpenOptions { source: Source; camera_index: number; record: boolean; participant: string }
export type ConnectionState = 'idle' | 'connecting' | 'setup' | 'running' | 'finishing' | 'complete' | 'error'

export function seconds(ms: number | null | undefined): string {
  return ms == null || !Number.isFinite(ms) ? '—' : `${(ms / 1000).toFixed(1)} s`
}
export function timeLabel(ms: number): string {
  const safe = Math.max(0, ms || 0)
  return `${String(Math.floor(safe / 60000)).padStart(2, '0')}:${(safe % 60000 / 1000).toFixed(1).padStart(4, '0')}`
}
export function sourceLabel(source: Source): string { return source === 'replay' ? 'Synthetic replay' : 'Camera assessment' }
export function atTime(trace: TracePoint[], t: number, maxAge = 500): TracePoint | undefined {
  // Select the preceding observation; never interpolate through an unseen interval.
  let left = 0, right = trace.length - 1, selected = -1
  while (left <= right) {
    const mid = Math.floor((left + right) / 2)
    if (trace[mid].t_ms <= t) { selected = mid; left = mid + 1 } else right = mid - 1
  }
  return selected >= 0 && t - trace[selected].t_ms <= maxAge ? trace[selected] : undefined
}
