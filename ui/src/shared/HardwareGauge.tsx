import { useEffect, useState } from 'react'
import './hardware-gauge.css'

/**
 * Floating live chip-usage gauge for demos: NPU, GPU, CPU and memory from the team stats
 * server (relayed by `/api/metrics` as `hardware`), plus pose inference time. It polls once
 * a second and hides itself when the service has no hardware feed configured.
 */
type Hardware = {
  connected: boolean
  latest: { cpu?: number; mem?: number; gpu?: number; npu?: number } | null
  npu_recent?: (number | null)[]
}
type Metrics = { hardware?: Hardware | null; inference_ms?: { recent?: number[] }; live?: unknown }

const KEY = 'mv-hw-gauge-open'

export function readOpen(): boolean {
  try { return localStorage.getItem(KEY) !== '0' } catch { return true }
}

export function Ring({ label, value }: { label: string; value: number | undefined }) {
  const v = typeof value === 'number' ? Math.max(0, Math.min(100, value)) : null
  const r = 22, c = 2 * Math.PI * r
  return <div className="hwg-ring" aria-label={`${label} ${v == null ? 'no reading' : `${Math.round(v)} percent`}`}>
    <svg viewBox="0 0 56 56" aria-hidden="true">
      <circle cx="28" cy="28" r={r} className="hwg-track" />
      {v != null && <circle cx="28" cy="28" r={r} className={`hwg-arc ${label === 'NPU' ? 'npu' : ''}`}
        strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 28 28)" />}
    </svg>
    <b>{v == null ? '–' : Math.round(v)}<small>{v == null ? '' : '%'}</small></b>
    <span>{label}</span>
  </div>
}

function Spark({ values }: { values: number[] }) {
  if (values.length < 2) return null
  const w = 200, h = 30
  const d = values.map((v, i) => `${i ? 'L' : 'M'}${(i / (values.length - 1) * w).toFixed(1)} ${(h - Math.min(v, 100) / 100 * (h - 4) - 2).toFixed(1)}`).join(' ')
  return <svg className="hwg-spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label="NPU usage over the last minute"><path d={d} /></svg>
}

export default function HardwareGauge() {
  const [m, setM] = useState<Metrics | null>(null)
  const [open, setOpen] = useState(readOpen)
  useEffect(() => {
    let alive = true
    const load = () => fetch('/api/metrics').then(r => r.ok ? r.json() as Promise<Metrics> : null)
      .then(data => { if (alive) setM(data) }).catch(() => undefined)
    load()
    const id = window.setInterval(load, 1000)
    return () => { alive = false; window.clearInterval(id) }
  }, [])
  useEffect(() => { try { localStorage.setItem(KEY, open ? '1' : '0') } catch { /* optional */ } }, [open])
  const hw = m?.hardware
  if (!hw) return null
  const latest = hw.latest ?? {}
  const recentMs = m?.inference_ms?.recent ?? []
  const poseMs = m?.live && recentMs.length ? recentMs.slice(-10).reduce((a, b) => a + b, 0) / Math.min(10, recentMs.length) : null
  const npu = (hw.npu_recent ?? []).filter((v): v is number => typeof v === 'number').slice(-60)
  return <aside className={`hwg ${open ? 'open' : ''}`} aria-label="Live chip usage">
    <button type="button" className="hwg-head" aria-expanded={open} onClick={() => setOpen(o => !o)}>
      <span className={`hwg-dot ${hw.connected ? 'on' : ''}`} aria-hidden="true" />
      Snapdragon live
      {!open && typeof latest.npu === 'number' && <span className="hwg-mini">NPU {Math.round(latest.npu)}%</span>}
    </button>
    {open && <div className="hwg-body">
      {hw.connected ? <>
        <div className="hwg-rings">
          <Ring label="NPU" value={latest.npu} />
          <Ring label="GPU" value={latest.gpu} />
          <Ring label="CPU" value={latest.cpu} />
          <Ring label="Memory" value={latest.mem} />
        </div>
        <Spark values={npu} />
        <p className="hwg-foot">{poseMs != null ? <>Pose on NPU <b>{poseMs.toFixed(1)} ms</b> per frame</> : 'NPU over the last minute'}</p>
      </> : <p className="hwg-foot">Stats server offline</p>}
    </div>}
  </aside>
}
