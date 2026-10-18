import { describe, expect, it } from 'vitest'
import { COCO_JOINTS, MEDIAPIPE_TO_COCO, boxOf, legDrop, toCoco, type Joint, type Landmark } from './coco'
import { traceRecord } from './cameraSocket'

// MediaPipe Pose landmark names, index 0..32 (developers.google.com/mediapipe pose landmarker).
const MEDIAPIPE_NAMES = [
  'nose', 'left_eye_inner', 'left_eye', 'left_eye_outer', 'right_eye_inner', 'right_eye', 'right_eye_outer',
  'left_ear', 'right_ear', 'mouth_left', 'mouth_right', 'left_shoulder', 'right_shoulder', 'left_elbow',
  'right_elbow', 'left_wrist', 'right_wrist', 'left_pinky', 'right_pinky', 'left_index', 'right_index',
  'left_thumb', 'right_thumb', 'left_hip', 'right_hip', 'left_knee', 'right_knee', 'left_ankle',
  'right_ankle', 'left_heel', 'right_heel', 'left_foot_index', 'right_foot_index',
]

const landmarks = (): Landmark[] => MEDIAPIPE_NAMES.map((_, i) => ({ x: i / 40, y: 1 - i / 40, z: 0, visibility: 0.9 }))

describe('MediaPipe to COCO-17', () => {
  it('picks the same-named landmark for every COCO joint', () => {
    expect(MEDIAPIPE_TO_COCO).toHaveLength(17)
    COCO_JOINTS.forEach((name, i) => expect(MEDIAPIPE_NAMES[MEDIAPIPE_TO_COCO[i]!]).toBe(name))
  })

  it('keeps coordinates and uses visibility as confidence', () => {
    const joints = toCoco(landmarks())
    expect(joints).toHaveLength(17)
    expect(joints[11]).toEqual([23 / 40, 1 - 23 / 40, 0.9]) // left_hip
    expect(joints[16]).toEqual([28 / 40, 1 - 28 / 40, 0.9]) // right_ankle
  })

  it('clamps out-of-frame points to [0, 1] as Keypoints requires', () => {
    const points = landmarks()
    points[27] = { x: -0.2, y: 1.3, visibility: 1.2 }
    expect(toCoco(points)[15]).toEqual([0, 1, 1])
  })

  it('rejects a short landmark list', () => {
    expect(() => toCoco(landmarks().slice(0, 17))).toThrow()
  })

  it('boxes only confident joints', () => {
    const joints: Joint[] = Array.from({ length: 17 }, (_, i) => [0.4 + i / 100, 0.2 + i / 50, i === 0 ? 0.1 : 0.9])
    boxOf(joints)!.forEach((v, i) => expect(v).toBeCloseTo([0.41, 0.22, 0.56, 0.52][i]!))
  })
})

/** A frontal person: shoulders at 0.3, hips at 0.5, knees at `kneeY`. */
function person(kneeY: number, confidence = 0.9): Joint[] {
  const joints: Joint[] = Array.from({ length: 17 }, () => [0.5, 0.2, confidence])
  joints[5] = [0.45, 0.3, confidence]; joints[6] = [0.55, 0.3, confidence]
  joints[11] = [0.46, 0.5, confidence]; joints[12] = [0.54, 0.5, confidence]
  joints[13] = [0.45, kneeY, confidence]; joints[14] = [0.55, kneeY, confidence]
  return joints
}

describe('legDrop', () => {
  it('measures knee below hip in torso lengths, like angles.leg_drop', () => {
    expect(legDrop(person(0.56))).toBeCloseTo(0.3)
    expect(legDrop(person(0.7))).toBeCloseTo(1.0)
  })
  it('needs confident shoulders, hips and a knee', () => {
    expect(legDrop(person(0.7, 0.3))).toBeNull()
  })
})

describe('trace records', () => {
  it('match the service JSONL schema and mark the browser source', () => {
    const record = traceRecord(person(0.7), 33.4, [640, 480], 12.345)
    expect(Object.keys(record).sort()).toEqual([
      'box', 'candidates', 'captured_ms', 'image_size', 'inference_ms', 'keypoints', 'lock', 'model',
      'person_confidence', 'runtime', 'source', 'version',
    ])
    expect(record).toMatchObject({ captured_ms: 33, version: 1, image_size: [640, 480], inference_ms: 12.35, runtime: 'browser-mediapipe', source: 'browser/mediapipe' })
    expect(record.keypoints).toHaveLength(17)
  })
  it('writes a null frame when nobody is seen', () => {
    expect(traceRecord(null, 10, [640, 480], 5)).toEqual({ captured_ms: 10, version: 1, keypoints: null, source: 'browser/mediapipe' })
  })
})
