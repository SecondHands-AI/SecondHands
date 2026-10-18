import { useEffect, useRef, useState } from 'react'
import './hardware-gauge.css'

/**
 * Floating live performance window for demos, drawn in the style of the team stats window
 * (stats.js panels: value, min–max, scrolling bar graph). One place for frame rate, pose time
 * per frame, and NPU, GPU, CPU and memory from the team stats server, all read from
 * `/api/metrics` once a second. Hidden when the service has no hardware feed configured.
 */
type Hardware = {
  connected: boolean
  latest: { cpu?: number; mem?: number; gpu?: number; npu?: number } | null
}
type Metrics = {
  hardware?: Hardware | null
  inference_ms?: { recent?: number[] }
  live?: { fps?: number } | null
}

const KEY = 'mv-hw-gauge-open'
const POS_KEY = 'mv-hw-gauge-pos'
const SIZE_KEY = 'mv-hw-gauge-size'
type Pos = { x: number; y: number }

function readJson<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem(key); return v ? JSON.parse(v) as T : fallback } catch { return fallback }
}
function save(key: string, value: unknown) {
  try { localStorage.setItem(key, typeof value === 'string' ? value : JSON.stringify(value)) } catch { /* optional */ }
}
const KEEP = 74

export function readOpen(): boolean {
  try { return localStorage.getItem(KEY) !== '0' } catch { return true }
}

type PanelSpec = { key: string; name: string; fg: string; bg: string; max?: number; digits?: number }
const PANELS: PanelSpec[] = [
  { key: 'fps', name: 'FPS', fg: '#0ff', bg: '#002' },
  { key: 'ms', name: 'MS', fg: '#0f0', bg: '#020', digits: 1 },
  { key: 'npu', name: 'NPU %', fg: '#ff8a50', bg: '#210', max: 100 },
  { key: 'gpu', name: 'GPU %', fg: '#f0f', bg: '#201', max: 100 },
  { key: 'cpu', name: 'CPU %', fg: '#ff0', bg: '#220', max: 100 },
  { key: 'mem', name: 'MEM %', fg: '#8cf', bg: '#012', max: 100 },
]

/** One stats.js-style panel: 80 × 48 logical pixels, redrawn from its history. */
export function Panel({ spec, values, scale = 2 }: { spec: PanelSpec; values: (number | null)[]; scale?: number }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const nums = values.filter((v): v is number => typeof v === 'number')
  const last = values.length ? values[values.length - 1] : null
  const lo = nums.length ? Math.min(...nums) : 0
  const hi = nums.length ? Math.max(...nums) : 0
  const d = spec.digits ?? 0
  const label = `${last == null ? '–' : last.toFixed(d)} ${spec.name}${nums.length ? ` (${lo.toFixed(d)}-${hi.toFixed(d)})` : ''}`
  useEffect(() => {
    const c = ref.current
    const g = c?.getContext('2d')
    if (!c || !g) return
    const R = Math.max(1, Math.round(window.devicePixelRatio || 1))
    c.width = 80 * R; c.height = 48 * R
    const gx = 3 * R, gy = 15 * R, gw = 74 * R, gh = 30 * R
    g.fillStyle = spec.bg; g.fillRect(0, 0, c.width, c.height)
    g.font = `bold ${9 * R}px Helvetica, Arial, sans-serif`; g.textBaseline = 'top'
    g.fillStyle = spec.fg; g.fillText(label, 3 * R, 2 * R)
    g.fillRect(gx, gy, gw, gh)
    g.fillStyle = spec.bg; g.globalAlpha = 0.9; g.fillRect(gx, gy, gw, gh)
    const top = spec.max ?? Math.max(hi * 1.2, 1)
    const start = gx + gw - values.length * R
    values.forEach((v, i) => {
      if (typeof v !== 'number') return
      const h = Math.min(1, v / top) * gh
      g.globalAlpha = 1; g.fillStyle = spec.fg
      g.fillRect(start + i * R, gy + gh - h, R, h)
    })
    g.globalAlpha = 1
  }, [label, values, spec, hi])
  return <canvas ref={ref} className="hwg-panel" role="img" aria-label={label} style={{ width: 80 * scale, height: 48 * scale }} />
}

export default function HardwareGauge() {
  const [m, setM] = useState<Metrics | null>(null)
  const [hist, setHist] = useState<Record<string, (number | null)[]>>({})
  const [open, setOpen] = useState(readOpen)
  const [size, setSize] = useState(() => Math.min(4, Math.max(1, Number(readJson(SIZE_KEY, 2)) || 2)))
  const [pos, setPos] = useState<Pos | null>(() => readJson<Pos | null>(POS_KEY, null))
  const box = useRef<HTMLElement>(null)
  const drag = useRef<{ dx: number; dy: number; moved: boolean } | null>(null)
  const clampPos = (x: number, y: number): Pos => {
    const r = box.current?.getBoundingClientRect()
    const w = r?.width ?? 200, h = r?.height ?? 40
    return { x: Math.min(Math.max(0, x), window.innerWidth - w), y: Math.min(Math.max(0, y), window.innerHeight - h) }
  }
  const onDown = (e: React.PointerEvent) => {
    const r = box.current?.getBoundingClientRect()
    if (!r) return
    drag.current = { dx: e.clientX - r.left, dy: e.clientY - r.top, moved: false }
    ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
  }
  const onMove = (e: React.PointerEvent) => {
    const d = drag.current
    if (!d) return
    const r = box.current?.getBoundingClientRect()
    if (!d.moved && r && Math.hypot(e.clientX - d.dx - r.left, e.clientY - d.dy - r.top) < 4) return
    d.moved = true
    setPos(clampPos(e.clientX - d.dx, e.clientY - d.dy))
  }
  const onUp = () => {
    const d = drag.current
    drag.current = null
    if (!d) return
    if (d.moved) setPos(p => { if (p) save(POS_KEY, p); return p })
    else setOpen(o => !o)
  }
  useEffect(() => { save(SIZE_KEY, String(size)) }, [size])
  useEffect(() => {
    const keepInView = () => setPos(p => p && clampPos(p.x, p.y))
    window.addEventListener('resize', keepInView)
    return () => window.removeEventListener('resize', keepInView)
  }, [])
  useEffect(() => {
    let alive = true
    const load = () => fetch('/api/metrics').then(r => r.ok ? r.json() as Promise<Metrics> : null).then(data => {
      if (!alive || !data) return
      setM(data)
      const hw = data.hardware?.latest ?? {}
      const recent = data.inference_ms?.recent ?? []
      const ms = data.live && recent.length ? recent.slice(-10).reduce((a, b) => a + b, 0) / Math.min(10, recent.length) : null
      const sample: Record<string, number | null> = {
        fps: data.live?.fps ?? null, ms, npu: hw.npu ?? null, gpu: hw.gpu ?? null, cpu: hw.cpu ?? null, mem: hw.mem ?? null,
      }
      setHist(h => Object.fromEntries(PANELS.map(p => [p.key, [...(h[p.key] ?? []), sample[p.key]].slice(-KEEP)])))
    }).catch(() => undefined)
    load()
    const id = window.setInterval(load, 1000)
    return () => { alive = false; window.clearInterval(id) }
  }, [])
  useEffect(() => { try { localStorage.setItem(KEY, open ? '1' : '0') } catch { /* optional */ } }, [open])
  const hw = m?.hardware
  if (!hw) return null
  const npu = hw.latest?.npu
  const placed = pos ? { left: pos.x, top: pos.y, right: 'auto', bottom: 'auto' } : undefined
  return <aside ref={box} className={`hwg ${open ? 'open' : ''}`} aria-label="Live performance" style={placed}>
    <div className="hwg-bar">
      <button type="button" className="hwg-head" aria-expanded={open} title="Drag to move, tap to show or hide"
        onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={() => { drag.current = null }}
        onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(o => !o) } }}>
        <span className={`hwg-dot ${hw.connected ? 'on' : ''}`} aria-hidden="true" />
        Snapdragon live
        {!open && typeof npu === 'number' && <span className="hwg-mini">NPU {Math.round(npu)}%</span>}
      </button>
      {open && <span className="hwg-size">
        <button type="button" aria-label="Smaller" disabled={size <= 1} onClick={() => setSize(v => Math.max(1, v - 1))}>−</button>
        <button type="button" aria-label="Larger" disabled={size >= 4} onClick={() => setSize(v => Math.min(4, v + 1))}>+</button>
      </span>}
    </div>
    {open && <div className="hwg-body">
      <div className="hwg-panels">{PANELS.map(p => <Panel key={p.key} spec={p} values={hist[p.key] ?? []} scale={size} />)}</div>
      {!hw.connected && <p className="hwg-foot">Stats server offline: chip panels paused</p>}
      {!m?.live && <p className="hwg-foot">FPS and pose time fill in while a test runs</p>}
    </div>}
  </aside>
}
