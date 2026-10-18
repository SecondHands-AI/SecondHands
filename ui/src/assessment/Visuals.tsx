import { useEffect, useState } from 'react'
import type { Joints, Pose, Reference, TracePoint } from './types'
import { seconds } from './types'
import Icon from './Icon'
import referenceIllustration from '../../../docs/5xsts/assets/reference-illustrations.png'

const bones = [[5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16]]
export function Skeleton({ joints, className = '' }: { joints: Joints; className?: string }) {
  return <svg className={`sh-skeleton ${className}`} viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label="Observed pose landmarks" role="img"><PoseBones joints={joints} /></svg>
}
function PoseBones({ joints }: { joints: Joints }) {
  const valid = (index: number) => joints[index]?.length >= 3 && joints[index][2] >= .5 && joints[index].slice(0, 2).every(Number.isFinite)
  return <>
    {bones.filter(([a, b]) => valid(a) && valid(b)).map(([a, b]) => <line key={`${a}-${b}`} x1={joints[a][0] * 1000} y1={joints[a][1] * 1000} x2={joints[b][0] * 1000} y2={joints[b][1] * 1000} />)}
    {joints.map((joint, index) => valid(index) && <circle key={index} cx={joint[0] * 1000} cy={joint[1] * 1000} r={index < 5 ? 4 : 7} />)}
  </>
}
export function Illustration({ standing = false, className = '' }: { standing?: boolean; className?: string }) {
  return <div className={`sh-illustration ${standing ? 'is-standing' : ''} ${className}`} style={{ backgroundImage: `url(${referenceIllustration})` }} role="img" aria-label={`Illustration of a person ${standing ? 'standing' : 'sitting'} with arms crossed`} />
}
export function PosePicture({ src, joints, width, height, overlay = true, label }: { src: string; joints: Joints; width: number; height: number; overlay?: boolean; label: string }) {
  // A single SVG viewport letterboxes both the source image and its landmarks together.
  return <svg className="sh-pose-picture" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label={label}><image href={src} width={width} height={height} />{overlay && <g className="sh-pose-bones" transform={`scale(${width / 1000} ${height / 1000})`}><PoseBones joints={joints} /></g>}</svg>
}
export function EvidencePicture({ src, joints, overlay, label, frameId }: { src: string; joints: Joints; overlay: boolean; label: string; frameId: number }) {
  return <LoadedEvidence key={src} src={src} joints={joints} overlay={overlay} label={label} frameId={frameId} />
}
function LoadedEvidence({ src, joints, overlay, label, frameId }: { src: string; joints: Joints; overlay: boolean; label: string; frameId: number }) {
  const [size, setSize] = useState<[number, number] | null>(null)
  const [image, setImage] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl = ''
    fetch(src, { signal: controller.signal }).then(async response => {
      if (!response.ok || response.headers.get('X-Frame-Id') !== String(frameId)) throw new Error('Frame unavailable')
      const blob = await response.blob()
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob); setImage(objectUrl)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [src, frameId])
  return <div className="sh-review-image">{failed ? <div className="sh-camera-message"><Icon name="eye" size={32} /><p>No recorded frame matches this observation.</p></div> : image ? <><img className={size ? 'sh-sizing-image' : ''} src={image} alt={label} onError={() => setFailed(true)} onLoad={event => setSize([event.currentTarget.naturalWidth, event.currentTarget.naturalHeight])} />{size && <PosePicture src={image} joints={joints} width={size[0]} height={size[1]} overlay={overlay} label={label} />}</> : <div className="sh-camera-message"><span className="sh-spinner" /><p>Loading recorded frame…</p></div>}</div>
}
export function CameraStage({ pose, active, source, overlay = false, hidden = false }: {
  pose: Pose | null; active: boolean; source?: string; overlay?: boolean; hidden?: boolean
}) {
  return <div className="sh-camera-stage">
    {hidden ? <div className="sh-camera-message"><Icon name="eye" size={40} /><h3>Preview hidden</h3><p>The check is still running.</p></div>
      : pose?.preview ? <PosePicture src={`data:image/jpeg;base64,${pose.preview}`} joints={pose.keypoints} width={pose.width} height={pose.height} overlay={overlay} label="Live camera view" />
        : active && source === 'replay' && pose ? <div className="sh-replay-stage"><div className="sh-replay-grid" /><div className="sh-frame" style={{ aspectRatio: `${pose.width || 640} / ${pose.height || 480}` }}><Skeleton joints={pose.keypoints} /></div><p>Generated pose · no patient video</p></div>
          : active ? <div className="sh-camera-message"><Icon name="camera" size={40} /><h3>Opening the camera…</h3><p>Your picture will appear here.</p></div>
            : <Illustration />}
    <div className="sh-view-label"><span><Icon name="camera" size={16} />{active ? source === 'replay' ? 'Synthetic pose replay' : 'Your camera' : 'Position guide'}</span><span className={`sh-badge ${active ? source === 'replay' ? 'amber' : 'green' : ''}`}><i />{active ? source === 'replay' ? 'Example data' : 'Live · on this device' : 'Camera is off'}</span></div>
    {active && pose && !pose.quality.valid && <div className="sh-quality-message" role="status"><Icon name="eye" />{pose.quality.reasons[0] || 'Move your whole body into view.'}</div>}
    <i className="sh-corner tl" /><i className="sh-corner tr" /><i className="sh-corner bl" /><i className="sh-corner br" />
  </div>
}
export function ReferenceCards({ references, next, compact = false }: { references: Reference[]; next?: 'seated' | 'standing'; compact?: boolean }) {
  return <div className={`sh-references ${compact ? 'compact' : ''}`}>
    {(['seated', 'standing'] as const).map(position => {
      const reference = references.find(r => r.position === position)
      return <figure key={position} className={reference ? 'accepted' : ''}>
        <div className="sh-reference-thumb">
          {reference?.image_url ? <img src={reference.image_url} alt={`Accepted ${position} reference`} /> : reference ? reference.source === 'replay' && reference.keypoints.length ? <div className="sh-reference-pose"><Skeleton joints={reference.keypoints} /><span>Synthetic</span></div> : <div className="sh-reference-private"><Icon name="shield" size={25} /><span>Position accepted</span><small>No image retained</small></div> : <Illustration standing={position === 'standing'} />}
          <span className={`sh-reference-badge ${reference ? 'saved' : ''}`}>{reference ? <Icon name="check" size={15} /> : position === next ? 'Next' : 'Guide'}</span>
        </div><figcaption><strong>{position === 'seated' ? 'Sitting' : 'Standing'}</strong><span>{reference ? reference.image_url ? 'Reference saved' : 'Position accepted' : 'Reference position'}</span></figcaption>
      </figure>
    })}
  </div>
}
export function FeatureChart({ trace, duration, cursor, onSeek, maxGap = 500 }: { trace: TracePoint[]; duration: number; cursor: number; onSeek: (t: number) => void; maxGap?: number }) {
  const width = 780, height = 185, left = 56, right = 16, top = 17, bottom = 30
  const usable = width - left - right, plotH = height - top - bottom, end = Math.max(duration, 1000)
  const x = (t: number) => left + t / end * usable
  const y = (value: number) => top + (1 - Math.min(1.2, Math.max(-.2, value)) + .2) / 1.4 * plotH
  let pen = false
  const gaps: { start: number; end: number }[] = []
  if (trace.length && trace[0].t_ms > 0) gaps.push({ start: 0, end: trace[0].t_ms })
  const path = trace.map((point, index) => {
    const previous = trace[index - 1]
    if (previous && point.t_ms - previous.t_ms > maxGap) {
      pen = false; gaps.push({ start: previous.t_ms + maxGap, end: point.t_ms })
    }
    if (!point.valid) gaps.push({ start: point.t_ms, end: trace[index + 1]?.t_ms ?? duration })
    if (!point.valid || point.relative_hip_height == null) { pen = false; return '' }
    const segment = `${pen ? 'L' : 'M'}${x(point.t_ms).toFixed(2)},${y(point.relative_hip_height).toFixed(2)}`
    pen = true; return segment
  }).join(' ')
  const last = trace.at(-1)
  if (last && duration - last.t_ms > maxGap) gaps.push({ start: last.t_ms + maxGap, end: duration })
  return <div className="sh-chart">
    {!trace.some(point => point.valid && point.relative_hip_height != null) ? <div className="sh-empty-chart"><Icon name="chart" /><p>No measurable hip-height trace in this attempt.</p></div> : <>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Hip height relative to accepted sitting and standing positions. Use the playback slider to inspect a moment.">
        {[0, .5, 1].map(value => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} className="sh-chart-rule" /><text x={left - 11} y={y(value) + 4} textAnchor="end">{value.toFixed(1)}</text></g>)}
        {gaps.map((gap, index) => <rect key={index} x={x(gap.start)} y={top} width={Math.max(0, x(gap.end) - x(gap.start))} height={plotH} className="sh-chart-gap" />)}
        <path d={path} className="sh-chart-line" />
        <line x1={x(cursor)} x2={x(cursor)} y1={top} y2={height - bottom + 5} className="sh-chart-cursor" />
        {[0, 1, 2, 3, 4, 5].map(tick => <text key={tick} x={x(end * tick / 5)} y={height - 7} textAnchor="middle">{(end / 1000 * tick / 5).toFixed(1)}s</text>)}
      </svg>
      <label className="sh-sr-only" htmlFor="trace-cursor">Inspect hip-height trace</label><input id="trace-cursor" className="sh-trace-range" type="range" min={0} max={end} step={50} value={Math.min(cursor, end)} onChange={event => onSeek(Number(event.target.value))} />
    </>}
    <div className="sh-chart-legend"><span><i />Hip height</span><span><i className="dash" />Reference levels</span><span><i className="gap" />Unavailable</span><span className="sh-ml-auto">{seconds(cursor)}</span></div>
  </div>
}
export function ErrorNotice({ message, onDismiss }: { message: string; onDismiss?: () => void }) {
  return <div className="sh-notice error" role="alert"><Icon name="alert" /><span>{message}</span>{onDismiss && <button className="sh-icon-button" aria-label="Dismiss error" onClick={onDismiss}><Icon name="close" /></button>}</div>
}
export function EmptyState({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="sh-empty"><span className="sh-empty-icon"><Icon name="file" size={32} /></span><h2>{title}</h2>{children}</div>
}
export function SpeakButton({ text }: { text: string }) {
  const [speaking, setSpeaking] = useState(false)
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window
  if (!supported) return null
  return <button className="sh-button quiet sh-read-aloud" onClick={() => {
    window.speechSynthesis.cancel()
    if (speaking) { setSpeaking(false); return }
    const message = new SpeechSynthesisUtterance(text); message.rate = .88
    message.onend = () => setSpeaking(false); message.onerror = () => setSpeaking(false)
    setSpeaking(true); window.speechSynthesis.speak(message)
  }}><Icon name="volume" />{speaking ? 'Stop reading' : 'Read instructions aloud'}</button>
}
