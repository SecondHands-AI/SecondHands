/**
 * Camera mode for the static (GitHub Pages) build: the person's own browser camera, pose
 * estimation in the browser with MediaPipe PoseLandmarker (lite), and a TypeScript
 * sit-to-stand counter. Like `replay.ts` it is a stand-in socket: it answers the tracker's
 * `start` and `stop` with the same messages the Python service sends, so the views are
 * unchanged. Nothing leaves the browser; the keypoint trace and a summary are offered as
 * downloads at the end.
 *
 * MediaPipe is loaded at run time from a pinned CDN version, not bundled, so the replay
 * build stays small and has no extra npm dependency.
 */
import { boxOf, legDrop, toCoco, trunkLean, type Joint, type Landmark } from './coco'
import { FIVE_XSTS_THRESHOLDS, SitToStandCounter } from './sitToStand'

export const MEDIAPIPE_VERSION = '0.10.14'
const TASKS_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}`
const MODEL_URL = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task'
export const RUNTIME = 'browser-mediapipe'
export const MODEL = 'pose_landmarker_lite'
export const SOURCE = 'browser/mediapipe'
const POSE_INTERVAL_MS = 66
const TARGET_REPS = 5

export interface CameraResult {
  protocol: string
  participantLabel: string
  startedAt: Date
  trace: string
  frames: number
  summary: Record<string, unknown>
}

export interface CameraStore {
  stream: MediaStream | null
  status: string
  result: CameraResult | null
  facing: 'user' | 'environment'
}

let store: CameraStore = { stream: null, status: '', result: null, facing: 'user' }
const listeners = new Set<() => void>()
function update(patch: Partial<CameraStore>) {
  store = { ...store, ...patch }
  listeners.forEach(listener => listener())
}
export const cameraStore = {
  get: () => store,
  subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener) } },
  setFacing(facing: CameraStore['facing']) { update({ facing }) },
}

interface PoseLandmarkerLike {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => { landmarks: Landmark[][] }
  close: () => void
}

let landmarkerPromise: Promise<PoseLandmarkerLike> | null = null

function loadLandmarker(): Promise<PoseLandmarkerLike> {
  landmarkerPromise ??= (async () => {
    const url = `${TASKS_URL}/vision_bundle.mjs`
    const vision = await import(/* @vite-ignore */ url)
    const fileset = await vision.FilesetResolver.forVisionTasks(`${TASKS_URL}/wasm`)
    const options = (delegate: 'GPU' | 'CPU') => ({
      baseOptions: { modelAssetPath: MODEL_URL, delegate }, runningMode: 'VIDEO', numPoses: 1,
    })
    try {
      return await vision.PoseLandmarker.createFromOptions(fileset, options('GPU')) as PoseLandmarkerLike
    } catch {
      return await vision.PoseLandmarker.createFromOptions(fileset, options('CPU')) as PoseLandmarkerLike
    }
  })()
  landmarkerPromise.catch(() => { landmarkerPromise = null })
  return landmarkerPromise
}

const round = (value: number, digits: number) => Number(value.toFixed(digits))
const median = (values: number[]) => {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid]! : (sorted[mid - 1]! + sorted[mid]!) / 2
}

/** One JSONL trace line in the service's format (`TrackerSession._write_trace`). */
export function traceRecord(joints: Joint[] | null, capturedMs: number, imageSize: [number, number], inferenceMs: number): Record<string, unknown> {
  const record: Record<string, unknown> = { captured_ms: Math.round(capturedMs), version: 1 }
  if (!joints) return { ...record, keypoints: null, source: SOURCE }
  const box = boxOf(joints)
  return {
    ...record,
    keypoints: joints.map(([x, y, c]) => [round(x, 5), round(y, 5), round(c, 4)]),
    image_size: imageSize,
    inference_ms: round(inferenceMs, 2),
    runtime: RUNTIME,
    model: MODEL,
    person_confidence: round(joints.reduce((sum, [, , c]) => sum + c, 0) / joints.length, 4),
    box: box ? box.map(v => round(v, 4)) : null,
    candidates: 1,
    lock: 'acquired',
    source: SOURCE,
  }
}

function sessionId(now: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `b-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`
}

type Handler<E> = ((event: E) => void) | null
interface StandInSocket {
  readyState: number
  onopen: Handler<Event>
  onmessage: Handler<MessageEvent>
  onclose: Handler<CloseEvent>
  onerror: Handler<Event>
  send: (data: string) => void
  close: () => void
}

export function cameraSocketFactory(): WebSocket {
  let session: { stop: () => void } | null = null
  // Bumped by every start and stop, so a session that finishes loading after a stop ends at once.
  let attempt = 0
  const socket: StandInSocket = {
    readyState: 0, onopen: null, onmessage: null, onclose: null, onerror: null,
    send(data: string) {
      const message = JSON.parse(data) as { type: string; protocol?: string; participant_label?: string }
      if (message.type === 'start') {
        session?.stop()
        session = null
        const protocol = message.protocol ?? '5xsts'
        if (protocol !== '5xsts') {
          emit({ type: 'error', fatal: true, message: 'Camera mode supports the 5x sit-to-stand test only. Pick 5xSTS, or switch back to the replay.' })
          return
        }
        const mine = ++attempt
        void begin(protocol, message.participant_label || 'P-A').then(running => {
          if (mine === attempt) session = running
          else running?.stop()
        })
      } else if (message.type === 'stop') { attempt += 1; session?.stop(); session = null }
      else if (message.type === 'ping') emit({ type: 'pong' })
      else if (message.type === 'mark_baseline' || message.type === 'note') emit({ type: 'error', fatal: false, message: 'Camera mode stores nothing; download the files instead.' })
    },
    close() { attempt += 1; session?.stop(); session = null; socket.readyState = 3 },
  }
  const emit = (payload: object) => socket.onmessage?.({ data: JSON.stringify(payload) } as MessageEvent)

  async function begin(protocol: string, label: string) {
    if (!navigator.mediaDevices?.getUserMedia) {
      emit({ type: 'error', fatal: true, message: 'This browser cannot open a camera here. Use a recent Chrome, Edge, Safari or Firefox over https.' })
      return null
    }
    update({ status: 'Opening the camera…', result: null })
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: store.facing, width: { ideal: 640 }, height: { ideal: 480 } }, audio: false,
      })
    } catch (error) {
      update({ status: '' })
      emit({ type: 'error', fatal: true, message: `Camera not available: ${(error as Error).name || 'permission denied'}. Allow camera access and try again.` })
      return null
    }
    const video = document.createElement('video')
    video.muted = true
    video.playsInline = true
    video.setAttribute('playsinline', '')
    video.style.cssText = 'position:fixed;left:0;top:0;width:1px;height:1px;opacity:0;pointer-events:none'
    document.body.appendChild(video)
    video.srcObject = stream
    const release = () => {
      stream.getTracks().forEach(track => track.stop())
      video.srcObject = null
      video.remove()
      update({ stream: null })
    }
    let landmarker: PoseLandmarkerLike
    try {
      await video.play()
      update({ stream, status: 'Loading the pose model (about 6 MB, first time only)…' })
      landmarker = await loadLandmarker()
    } catch (error) {
      release()
      update({ status: '' })
      emit({ type: 'error', fatal: true, message: `Could not start pose estimation: ${(error as Error).message || error}` })
      return null
    }
    update({ status: '' })

    const startedAt = new Date()
    const id = sessionId(startedAt)
    const counter = new SitToStandCounter(id, FIVE_XSTS_THRESHOLDS)
    const lines: string[] = []
    const inference: number[] = []
    let frames = 0
    let withPerson = 0
    let lastPose = -Infinity
    let lastVideoTime = -1
    let frame = 0
    let stopped = false
    const t0 = performance.now()
    emit({
      type: 'started', model_load_ms: 0, session_id: id, version: 1, protocol, exercise: 'chair_stand', variant: null,
      participant_label: label, target_reps: TARGET_REPS, window_s: null, target_s: 15.0,
      thresholds: { ...FIVE_XSTS_THRESHOLDS }, course: null, runtime: RUNTIME, model: MODEL,
      baseline: null, hands_free: false, arming: null,
    })

    const tick = () => {
      if (stopped) return
      frame = requestAnimationFrame(tick)
      if (video.readyState < 2 || !video.videoWidth || video.currentTime === lastVideoTime) return
      lastVideoTime = video.currentTime
      const now = performance.now()
      const t = now - t0
      let result: { landmarks: Landmark[][] }
      try { result = landmarker.detectForVideo(video, now) } catch { return }
      const inferenceMs = performance.now() - now
      inference.push(inferenceMs)
      frames += 1
      const imageSize: [number, number] = [video.videoWidth || 640, video.videoHeight || 480]
      const first = result.landmarks?.[0]
      const joints = first && first.length >= 33 ? toCoco(first) : null
      if (joints) withPerson += 1
      lines.push(JSON.stringify(traceRecord(joints, t, imageSize, inferenceMs)))
      const drop = joints ? legDrop(joints) : null
      const events = counter.push(drop, t)
      if (t - lastPose >= POSE_INTERVAL_MS) {
        lastPose = t
        const lean = joints ? trunkLean(joints) : null
        emit({
          type: 'pose', session_id: id, version: 1, frame_id: frames, captured_ms: Math.round(t),
          inference_ms: round(inferenceMs, 1), runtime: RUNTIME, model: MODEL,
          keypoints: joints ? joints.map(([x, y, c]) => [round(x, 4), round(y, 4), round(c, 3)]) : null,
          image_size: imageSize,
          angles: { left_knee: null, right_knee: null, trunk_lean: lean == null ? null : round(lean, 1), leg_drop: drop == null ? null : round(drop, 3) },
          phase: counter.state, rep: counter.stands,
          person_confidence: joints ? round(joints.reduce((s, [, , c]) => s + c, 0) / joints.length, 3) : 0,
          box: joints ? boxOf(joints) : null, lock: 'acquired',
        })
      }
      for (const event of events) emit(event)
    }
    frame = requestAnimationFrame(tick)

    return {
      stop() {
        if (stopped) return
        stopped = true
        cancelAnimationFrame(frame)
        release()
        const durationMs = Math.round(performance.now() - t0)
        const totalS = counter.totalSeconds(TARGET_REPS)
        const summary: Record<string, unknown> = {
          type: 'session_summary', session_id: id, exercise: 'chair_stand', protocol,
          reps: counter.stands, cycles: counter.repDurations.length,
          median_rep_ms: median(counter.repDurations), form_score: null, flags: [],
          quality: counter.stands >= TARGET_REPS ? 'pass' : 'review',
          shallow_attempts: counter.shallow, frames, frames_with_person: withPerson, duration_ms: durationMs,
          median_inference_ms: (() => { const m = median(inference); return m == null ? null : round(m, 1) })(),
          source: SOURCE,
          score: {
            protocol, reps: counter.stands, complete: counter.stands >= TARGET_REPS, total_s: totalS,
            threshold_s: 15.0, above_threshold: totalS == null ? null : totalS > 15.0, transitions: counter.transitions,
          },
          participant_label: label, runtime: RUNTIME, model: MODEL, thresholds: { ...FIVE_XSTS_THRESHOLDS },
          course: null, version: 1, stored: false,
          started_at: startedAt.toISOString(), mediapipe_version: MEDIAPIPE_VERSION,
        }
        const trace = lines.length ? lines.join('\n') + '\n' : ''
        update({ result: { protocol, participantLabel: label, startedAt, trace, frames, summary } })
        emit(summary)
        emit({ type: 'stopped', session_id: null })
      },
    }
  }

  window.setTimeout(() => { socket.readyState = 1; socket.onopen?.(new Event('open')) }, 0)
  return socket as unknown as WebSocket
}
