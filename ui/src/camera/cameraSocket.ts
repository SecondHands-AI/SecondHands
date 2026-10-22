/**
 * The static (GitHub Pages) build's tracker: the person's own camera and the laptop's
 * analysis engine, both in the browser.
 *
 * A stand-in for the tracker WebSocket, like `replay.ts`. On `start` it opens the camera
 * picked in Clinic (or the front camera), loads MediaPipe Pose Landmarker (lite) from a
 * pinned CDN version in place of the laptop's RTMPose on the Snapdragon NPU, and loads the
 * analysis engine (`browser/engine.ts`: the `secondhands` Python package under Pyodide).
 * Every frame's 33 landmarks go to the engine, which answers with exactly the messages the
 * laptop service sends: all eight protocols, hands-free start and stop, the phase
 * classifier, thresholds, the TUG cue, baselines and notes. Sessions and keypoint traces are
 * stored in this browser (IndexedDB); nothing is uploaded.
 */
import { engineCommand, engineFrame, loadEngine } from '../browser/engine'
import { cameraConstraints, camerasChanged, fallbackConstraints } from '../browser/serverless'
import type { TrackerMessage } from '../tracker/types'

export const MEDIAPIPE_VERSION = '0.10.14'
const TASKS_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}`
const MODEL_URL = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task'
export const RUNTIME = 'browser-mediapipe'
export const MODEL = 'pose_landmarker_lite'

export interface CameraResult {
  sessionId: string
  protocol: string
  participantLabel: string
  startedAt: Date
  frames: number
  summary: Record<string, unknown>
}

export interface CameraStore {
  stream: MediaStream | null
  status: string
  result: CameraResult | null
}

let store: CameraStore = { stream: null, status: '', result: null }
const listeners = new Set<() => void>()
function update(patch: Partial<CameraStore>) {
  store = { ...store, ...patch }
  listeners.forEach(listener => listener())
}
export const cameraStore = {
  get: () => store,
  subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener) } },
}

interface Landmark { x: number; y: number; visibility?: number }
interface PoseLandmarkerLike {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => { landmarks: Landmark[][] }
  close: () => void
}

let landmarkerPromise: Promise<PoseLandmarkerLike> | null = null

function loadLandmarker(): Promise<PoseLandmarkerLike> {
  landmarkerPromise ??= (async () => {
    const vision = await import(/* @vite-ignore */ `${TASKS_URL}/vision_bundle.mjs`)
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

/** Start loading the pose model and the engine before the first Start press. */
export function warmUp() {
  void loadLandmarker().catch(() => undefined)
  void loadEngine().catch(() => undefined)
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

interface Capture { stop: () => void; frames: () => number }

export function cameraSocketFactory(): WebSocket {
  let capture: Capture | null = null
  // Bumped by every start and stop, so a start that finishes loading after a stop ends at once.
  let attempt = 0
  let starting = false
  let started: { protocol: string; label: string; at: Date } | null = null
  // Engine calls run one at a time, in the order the UI sent them.
  let queue: Promise<unknown> = Promise.resolve()
  const enqueue = (work: () => Promise<void>) => { queue = queue.then(work, work) }

  const emit = (payload: object) => socket.onmessage?.({ data: JSON.stringify(payload) } as MessageEvent)
  const emitAll = (messages: TrackerMessage[]) => messages.forEach(emit)
  const fail = (message: string, status = 503) => emit({ type: 'error', fatal: true, status, message })

  async function stopSession() {
    attempt += 1
    const frames = capture?.frames() ?? 0
    capture?.stop()
    capture = null
    const messages = await engineCommand({ type: 'stop' }).catch(() => [] as TrackerMessage[])
    const summary = messages.find(m => m.type === 'session_summary')
    if (summary && started) {
      update({ result: { sessionId: String(summary.session_id), protocol: started.protocol, participantLabel: started.label, startedAt: started.at, frames, summary } })
    }
    started = null
    emitAll(messages)
  }

  const socket: StandInSocket = {
    readyState: 0, onopen: null, onmessage: null, onclose: null, onerror: null,
    send(data: string) {
      const message = JSON.parse(data) as { type: string; protocol?: string; participant_label?: string; camera_index?: number }
      if (message.type === 'start') {
        if (capture || starting) { emit({ type: 'error', fatal: false, status: 409, message: 'Camera busy: another session is running.' }); return }
        const mine = ++attempt
        starting = true
        void begin(message, mine).finally(() => { starting = false })
      } else if (message.type === 'stop') {
        enqueue(stopSession)
      } else {
        enqueue(async () => { emitAll(await engineCommand(message).catch(error => [{ type: 'error', fatal: false, message: String(error) }])) })
      }
    },
    close() {
      if (capture || started) enqueue(stopSession)
      socket.readyState = 3
    },
  }

  async function begin(message: { protocol?: string; participant_label?: string; camera_index?: number }, mine: number) {
    if (!navigator.mediaDevices?.getUserMedia) {
      fail('This browser cannot open a camera here. If the link opened inside another app, open it in Safari or Chrome instead.')
      return
    }
    update({ status: 'Opening the camera…', result: null })
    let stream: MediaStream
    try {
      const video = await cameraConstraints(message.camera_index ?? 0)
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video, audio: false })
      } catch (error) {
        // A remembered camera that is gone, or a facing the device lacks: take any camera.
        if (!['OverconstrainedError', 'NotFoundError'].includes((error as Error).name)) throw error
        stream = await navigator.mediaDevices.getUserMedia({ video: fallbackConstraints, audio: false })
      }
    } catch (error) {
      update({ status: '' })
      fail(`Camera not available: ${(error as Error).name || 'permission denied'}. Allow camera access, or pick another camera in Clinic, and try again.`)
      return
    }
    camerasChanged()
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
    const loadStart = performance.now()
    try {
      await video.play()
      update({ stream, status: 'Loading the pose model and the analysis engine…' })
      ;[landmarker] = await Promise.all([loadLandmarker(), loadEngine()])
    } catch (error) {
      release()
      update({ status: '' })
      fail(`Could not start: ${(error as Error).message || error}. Check the connection and reload.`)
      return
    }
    update({ status: '' })
    if (mine !== attempt) { release(); return }
    const replies = await engineCommand(message, { runtime: RUNTIME, model: MODEL, model_load_ms: performance.now() - loadStart })
    emitAll(replies)
    if (replies[0]?.type !== 'started' || mine !== attempt) {
      release()
      if (replies[0]?.type === 'started') await engineCommand({ type: 'stop' })
      return
    }
    started = { protocol: String(replies[0].protocol), label: String(replies[0].participant_label), at: new Date() }

    let stopped = false
    let inFlight = false
    let lastVideoTime = -1
    let frames = 0
    let raf = 0
    const t0 = performance.now()
    const tick = () => {
      if (stopped) return
      raf = requestAnimationFrame(tick)
      // One frame in flight, as the laptop's single perception thread: never queue frames.
      if (inFlight || video.readyState < 2 || !video.videoWidth || video.currentTime === lastVideoTime) return
      lastVideoTime = video.currentTime
      const now = performance.now()
      let result: { landmarks: Landmark[][] }
      try { result = landmarker.detectForVideo(video, now) } catch { return }
      const inferenceMs = performance.now() - now
      const first = result.landmarks?.[0]
      const landmarks = first && first.length >= 33 ? first.map(p => [p.x, p.y, p.visibility ?? 0]) : null
      frames += 1
      inFlight = true
      engineFrame(landmarks, Math.round(now - t0), [video.videoWidth, video.videoHeight], inferenceMs)
        .then(messages => { if (!stopped) emitAll(messages) })
        .catch(() => undefined)
        .finally(() => { inFlight = false })
    }
    raf = requestAnimationFrame(tick)
    capture = {
      stop() { stopped = true; cancelAnimationFrame(raf); release() },
      frames: () => frames,
    }
  }

  window.setTimeout(() => { socket.readyState = 1; socket.onopen?.(new Event('open')) }, 0)
  return socket as unknown as WebSocket
}
