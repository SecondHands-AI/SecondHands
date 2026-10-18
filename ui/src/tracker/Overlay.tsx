import { useEffect, useRef, useState } from 'react'
import { SKELETON } from './messages'
import type { PoseMessage } from './types'

interface Props {
  pose: PoseMessage | null; preview: string | null; hipTrace: [number, number][]; running: boolean
  /** Home view: mirrored like a mirror, no numbers, no toggles, a plain-words status tag. */
  compact?: boolean
  /** Camera mode on the static build: the browser camera the pose was computed from. */
  stream?: MediaStream | null
}

const MIN_CONFIDENCE = 0.5

/**
 * The live frame with the skeleton drawn from the `pose` message. The frame is the
 * service's JPEG preview when the session was started with `preview`, else the browser's
 * own camera through `getUserMedia` (same physical camera, so the keypoints line up only
 * when both see the same view), else a plain background with the skeleton alone.
 */
export default function Overlay({ pose, preview, hipTrace, running, compact = false, stream = null }: Props) {
  const [show, setShow] = useState({ skeleton: true, angles: !compact, box: false, trace: false })
  const [browserCamera, setBrowserCamera] = useState(false)
  const canvas = useRef<HTMLCanvasElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const streamVideo = useRef<HTMLVideoElement>(null)
  const [width, height] = pose?.image_size ?? [640, 480]

  useEffect(() => {
    if (!browserCamera) return
    let stream: MediaStream | null = null
    const element = video.current
    navigator.mediaDevices?.getUserMedia({ video: true, audio: false })
      .then(media => { stream = media; if (element) element.srcObject = media })
      .catch(() => setBrowserCamera(false))
    return () => { stream?.getTracks().forEach(track => track.stop()); if (element) element.srcObject = null }
  }, [browserCamera])

  useEffect(() => {
    const element = streamVideo.current
    if (!element || !stream) return
    element.srcObject = stream
    return () => { element.srcObject = null }
  }, [stream])

  useEffect(() => {
    const element = canvas.current
    const ctx = element?.getContext?.('2d')
    if (!element || !ctx) return
    element.width = width
    element.height = height
    ctx.clearRect(0, 0, width, height)
    if (!pose) return
    const stroke = Math.max(2, width / 240)
    ctx.lineWidth = stroke
    ctx.lineCap = 'round'
    ctx.font = `${Math.max(12, width / 40)}px ui-monospace, Menlo, monospace`
    if (show.trace && hipTrace.length > 1) {
      ctx.strokeStyle = '#a97e3b'
      ctx.beginPath()
      hipTrace.forEach(([x, y], i) => (i ? ctx.lineTo(x * width, y * height) : ctx.moveTo(x * width, y * height)))
      ctx.stroke()
    }
    if (show.box && pose.box) {
      const [x0, y0, x1, y1] = pose.box
      ctx.strokeStyle = '#275e50'
      ctx.setLineDash([8, 6])
      ctx.strokeRect(x0 * width, y0 * height, (x1 - x0) * width, (y1 - y0) * height)
      ctx.setLineDash([])
    }
    const points = pose.keypoints
    if (!points) return
    const px = points.map(([x, y, c]) => [x * width, y * height, c] as const)
    if (show.skeleton) {
      ctx.strokeStyle = '#a8d5a0'
      for (const [a, b] of SKELETON) {
        const p = px[a]!, q = px[b]!
        if (p[2] < MIN_CONFIDENCE || q[2] < MIN_CONFIDENCE) continue
        ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke()
      }
      ctx.fillStyle = '#ffffff'
      for (const [x, y, c] of px) {
        if (c < MIN_CONFIDENCE) continue
        ctx.beginPath(); ctx.arc(x, y, stroke * 1.5, 0, Math.PI * 2); ctx.fill()
      }
    }
    if (show.angles) {
      ctx.fillStyle = '#183e39'
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = 3
      const label = (text: string, x: number, y: number) => { ctx.strokeText(text, x, y); ctx.fillText(text, x, y) }
      const { left_knee, right_knee, trunk_lean, leg_drop } = pose.angles
      if (left_knee != null) label(`${Math.round(left_knee)}°`, px[13]![0] + 8, px[13]![1])
      if (right_knee != null) label(`${Math.round(right_knee)}°`, px[14]![0] + 8, px[14]![1])
      if (trunk_lean != null) label(`lean ${Math.round(trunk_lean)}°`, (px[5]![0] + px[6]![0]) / 2 + 8, (px[5]![1] + px[6]![1]) / 2 - 10)
      if (leg_drop != null) label(`drop ${leg_drop.toFixed(2)}`, (px[11]![0] + px[12]![0]) / 2 + 8, (px[11]![1] + px[12]![1]) / 2 + 20)
    }
  }, [pose, width, height, show, hipTrace])

  const toggle = (key: keyof typeof show) => setShow(current => ({ ...current, [key]: !current[key] }))
  const seen = Boolean(pose?.keypoints && pose.keypoints.filter(k => k[2] >= MIN_CONFIDENCE).length >= 8)
  return <div className={`overlay${compact ? ' compact' : ''}`}>
    <div className="cam" style={{ aspectRatio: `${width} / ${height}` }} role="img" aria-label="Live camera frame with keypoint overlay">
      {stream && <video ref={streamVideo} autoPlay muted playsInline />}
      {!stream && browserCamera && <video ref={video} autoPlay muted playsInline />}
      {!stream && !browserCamera && preview && <img src={preview} alt="" />}
      <canvas ref={canvas} />
      <span className="frame-corner c1" aria-hidden="true" /><span className="frame-corner c2" aria-hidden="true" />
      <span className="frame-corner c3" aria-hidden="true" /><span className="frame-corner c4" aria-hidden="true" />
      {compact
        ? <div className="tag"><span className={`pill ${seen ? '' : 'warm'}`}>{!running ? 'Camera ready' : seen ? "You're in view" : 'Step into view: head to feet'}</span></div>
        : <div className="tag">
          <span className="pill">{running ? 'LIVE' : 'STANDBY'}{pose?.lock ? ` · ${pose.lock}` : ''}</span>
          {pose && <span className="pill plain">{pose.keypoints ? `${pose.keypoints.filter(k => k[2] >= MIN_CONFIDENCE).length}/17 · ${pose.person_confidence.toFixed(2)}` : 'no person'}</span>}
        </div>}
    </div>
    {!compact && <p className="toggles muted">Overlay:
      <label><input type="checkbox" checked={show.skeleton} onChange={() => toggle('skeleton')} /> skeleton</label>
      <label><input type="checkbox" checked={show.angles} onChange={() => toggle('angles')} /> angles</label>
      <label><input type="checkbox" checked={show.box} onChange={() => toggle('box')} /> person box</label>
      <label><input type="checkbox" checked={show.trace} onChange={() => toggle('trace')} /> hip trace</label>
      <label><input type="checkbox" checked={browserCamera} onChange={e => setBrowserCamera(e.target.checked)} /> browser camera frame</label>
    </p>}
  </div>
}
