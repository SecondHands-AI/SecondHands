import { useEffect, useState } from 'react'
import { REPLAY } from '../replay'

export interface CameraInfo { index: number; name: string; label: string }

interface Props {
  value: number
  onChange: (index: number) => void
  disabled?: boolean
  /** Replaces the network call in tests. */
  load?: () => Promise<CameraInfo[]>
}

// Without the list, offer the first three indices: the built-in camera and a webcam or two.
const FALLBACK: CameraInfo[] = [0, 1, 2].map(index => ({ index, name: '', label: `Camera ${index}` }))

async function fetchCameras(): Promise<CameraInfo[]> {
  if (REPLAY) return [{ index: 0, name: '', label: 'Replay (no camera)' }]
  const response = await fetch('/api/cameras')
  if (!response.ok) throw new Error(String(response.status))
  return await response.json() as CameraInfo[]
}

/**
 * The service opens the camera on the computer it runs on, by index. This picker shows
 * that computer's cameras by name ("Front camera (built-in)", a USB webcam's name), from
 * `/api/cameras`, and still sends the index.
 */
export default function CameraSelect({ value, onChange, disabled, load = fetchCameras }: Props) {
  const [cameras, setCameras] = useState<CameraInfo[]>(FALLBACK)
  useEffect(() => {
    let live = true
    load().then(list => { if (live && list.length) setCameras(list) }).catch(() => undefined)
    return () => { live = false }
  }, [load])
  const options = cameras.some(c => c.index === value) ? cameras : [...cameras, { index: value, name: '', label: `Camera ${value}` }]
  return <select value={value} disabled={disabled} onChange={e => onChange(Number(e.target.value))}>
    {options.map(c => <option key={c.index} value={c.index} title={c.name || undefined}>{c.label}</option>)}
  </select>
}
