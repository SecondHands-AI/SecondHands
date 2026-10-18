/**
 * MediaPipe Pose (33 landmarks) to COCO-17, the joint order the service's pose models
 * (RTMPose, YOLO-pose) produce and `secondhands.perception.base.Keypoints` expects, so a
 * browser trace can be read by the same tools as a laptop trace.
 */

export type Joint = [number, number, number]

export const COCO_JOINTS = [
  'nose', 'left_eye', 'right_eye', 'left_ear', 'right_ear',
  'left_shoulder', 'right_shoulder', 'left_elbow', 'right_elbow', 'left_wrist', 'right_wrist',
  'left_hip', 'right_hip', 'left_knee', 'right_knee', 'left_ankle', 'right_ankle',
] as const

/** MediaPipe landmark index for each COCO joint, in COCO order. */
export const MEDIAPIPE_TO_COCO: readonly number[] = [0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]

export interface Landmark { x: number; y: number; z?: number; visibility?: number }

const clamp01 = (value: number) => (Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0)

/**
 * 17 `[x, y, confidence]` joints in COCO order, normalized to the unmirrored image.
 * MediaPipe's per-landmark `visibility` is the confidence. Coordinates of joints outside
 * the frame are clamped to [0, 1], which `Keypoints` requires; their visibility is low.
 */
export function toCoco(landmarks: readonly Landmark[]): Joint[] {
  if (landmarks.length < 33) throw new Error(`Expected 33 MediaPipe landmarks, got ${landmarks.length}`)
  return MEDIAPIPE_TO_COCO.map(index => {
    const point = landmarks[index]!
    return [clamp01(point.x), clamp01(point.y), clamp01(point.visibility ?? 0)]
  })
}

/** Bounding box of the confident joints, normalized `[x0, y0, x1, y1]`, or `null`. */
export function boxOf(joints: readonly Joint[], minConfidence = 0.5): [number, number, number, number] | null {
  const seen = joints.filter(([, , c]) => c >= minConfidence)
  if (!seen.length) return null
  const xs = seen.map(([x]) => x)
  const ys = seen.map(([, y]) => y)
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
}

const MIN_TORSO_LENGTH = 0.02

const mid = (a: Joint | null, b: Joint | null): [number, number] | null =>
  a && b ? [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] : null

function picker(joints: readonly Joint[], minConfidence: number) {
  return (i: number): Joint | null => (joints[i] && joints[i]![2] >= minConfidence ? joints[i]! : null)
}

/**
 * Knee midpoint below the hip midpoint in torso lengths, as `angles.leg_drop` in the
 * service: about 0.3 seated, about 1 standing. Needs both shoulders, both hips and a knee.
 */
export function legDrop(joints: readonly Joint[], minConfidence = 0.5): number | null {
  const p = picker(joints, minConfidence)
  const shoulders = mid(p(5), p(6))
  const hips = mid(p(11), p(12))
  if (!shoulders || !hips) return null
  const torso = Math.hypot(shoulders[0] - hips[0], shoulders[1] - hips[1])
  if (torso < MIN_TORSO_LENGTH) return null
  const knees = [p(13), p(14)].filter((k): k is Joint => k !== null)
  if (!knees.length) return null
  const kneeY = knees.reduce((sum, k) => sum + k[1], 0) / knees.length
  return (kneeY - hips[1]) / torso
}

/** Trunk lean from vertical in degrees, as `angles.trunk_lean`. */
export function trunkLean(joints: readonly Joint[], minConfidence = 0.5): number | null {
  const p = picker(joints, minConfidence)
  const shoulders = mid(p(5), p(6))
  const hips = mid(p(11), p(12))
  if (!shoulders || !hips) return null
  if (Math.hypot(shoulders[0] - hips[0], shoulders[1] - hips[1]) < MIN_TORSO_LENGTH) return null
  return Math.abs(Math.atan2(shoulders[0] - hips[0], hips[1] - shoulders[1]) * 180 / Math.PI)
}
