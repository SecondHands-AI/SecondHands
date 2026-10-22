import { useEffect, useState } from 'react'
import { REPLAY } from '../replay'
import { browserCameras } from '../browser/serverless'

export interface CameraInfo { index: number; name: string; label: string; preferred?: boolean }

const SAVED = 'mv-camera-name'

/**
 * The camera to start on: the one this browser last chose (by name, because indices shift
 * when cameras are plugged in), else the service's preferred camera, else the first.
 */
export function pickCamera(cameras: CameraInfo[], savedName: string | null): number | null {
  if (!cameras.length) return null
  const saved = savedName ? cameras.find(c => c.name === savedName) : undefined
  return (saved ?? cameras.find(c => c.preferred) ?? cameras[0]).index
}

export function savedCameraName(): string | null {
  try { return localStorage.getItem(SAVED) } catch { return null }
}

export function saveCameraName(name: string) {
  try { if (name) localStorage.setItem(SAVED, name) } catch { /* optional */ }
}

interface Props {
  value: number
  onChange: (index: number) => void
  disabled?: boolean
  /** Replaces the network call in tests. */
  load?: () => Promise<CameraInfo[]>
}

// Without the list, offer the first three indices: the built-in camera and a webcam or two.
const FALLBACK: CameraInfo[] = [0, 1, 2].map(index => ({ index, name: '', label: `Camera ${index}` }))

export async function fetchCameras(): Promise<CameraInfo[]> {
  if (REPLAY) return await browserCameras()
  const response = await fetch('/api/cameras')
  if (!response.ok) throw new Error(String(response.status))
  return await response.json() as CameraInfo[]
}

/**
 * The service opens the camera on the computer it runs on, by index. This picker shows
 * that computer's cameras by name ("Front camera (built-in)", a USB webcam's name), from
 * `/api/cameras`, and still sends the index. On the static build it lists this browser's
 * cameras instead, and looks again once camera permission makes their names readable.
 */
export default function CameraSelect({ value, onChange, disabled, load = fetchCameras }: Props) {
  const [cameras, setCameras] = useState<CameraInfo[]>(FALLBACK)
  useEffect(() => {
    let live = true
    const refresh = () => { load().then(list => { if (live && list.length) setCameras(list) }).catch(() => undefined) }
    refresh()
    window.addEventListener('mv-cameras-changed', refresh)
    return () => { live = false; window.removeEventListener('mv-cameras-changed', refresh) }
  }, [load])
  const options = cameras.some(c => c.index === value) ? cameras : [...cameras, { index: value, name: '', label: `Camera ${value}` }]
  const choose = (index: number) => {
    const camera = cameras.find(c => c.index === index)
    if (camera) saveCameraName(camera.name)
    onChange(index)
  }
  return <select value={value} disabled={disabled} onChange={e => choose(Number(e.target.value))}>
    {options.map(c => <option key={c.index} value={c.index} title={c.name || undefined}>{c.label}</option>)}
  </select>
}
