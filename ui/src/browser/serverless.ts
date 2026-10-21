/**
 * The static build's stand-in for the Python service's HTTP side. `installServerless()`
 * routes every `fetch('/api/...')` and every `/api/...` download link to the analysis
 * engine in the worker, so the session list, export, baselines, notes, reference times,
 * the review tool, the analysis page, the CSV and the logs work as they do against the
 * laptop. `/api/cameras` lists this browser's cameras instead of the laptop's.
 */
import { engineRequest } from './engine'
import type { CameraInfo } from '../shared/CameraSelect'

let videoDevices: MediaDeviceInfo[] = []

/** This browser's cameras, in the order the camera picker numbers them. */
export async function browserCameras(): Promise<CameraInfo[]> {
  if (!navigator.mediaDevices?.enumerateDevices) return []
  const devices = await navigator.mediaDevices.enumerateDevices()
  videoDevices = devices.filter(d => d.kind === 'videoinput')
  return videoDevices.map((d, index) => ({ index, name: d.label || d.deviceId, label: d.label || `Camera ${index + 1}` }))
}

/** `getUserMedia` constraints for the picker's camera index (front camera when unknown). */
export async function cameraConstraints(index: number): Promise<MediaTrackConstraints> {
  if (!videoDevices.length) await browserCameras().catch(() => [])
  const base = { width: { ideal: 640 }, height: { ideal: 480 } }
  const deviceId = videoDevices[index]?.deviceId
  return deviceId ? { ...base, deviceId: { exact: deviceId } } : { ...base, facingMode: 'user' }
}

/** Camera names are only readable after permission: tell pickers to look again. */
export function camerasChanged() {
  window.dispatchEvent(new Event('mv-cameras-changed'))
}

function json(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } })
}

async function apiResponse(url: string, init?: RequestInit): Promise<Response> {
  const parsed = new URL(url, 'http://local')
  if (parsed.pathname === '/api/cameras') return json(await browserCameras())
  const method = (init?.method ?? 'GET').toUpperCase()
  let body: unknown = null
  if (typeof init?.body === 'string') { try { body = JSON.parse(init.body) } catch { body = null } }
  const reply = await engineRequest(method, parsed.pathname, Object.fromEntries(parsed.searchParams), body)
  const headers: Record<string, string> = { 'content-type': reply.content_type }
  if (reply.filename) headers['content-disposition'] = `attachment; filename="${reply.filename}"`
  return new Response(reply.body, { status: reply.status, headers })
}

function isApi(url: string) { return url.startsWith('/api/') }

export function installServerless() {
  const original = window.fetch.bind(window)
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    return isApi(url) ? apiResponse(url, init) : original(input, init)
  }
  // `<a href="/api/sessions/<id>/export" download>` and the CSV link: fetch from the
  // engine and save the answer under its file name.
  document.addEventListener('click', event => {
    const link = (event.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null
    const href = link?.getAttribute('href')
    if (!link || !href || !isApi(href)) return
    event.preventDefault()
    void apiResponse(href).then(async response => {
      if (!response.ok) return
      const name = link.getAttribute('download')
        || /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')?.[1]
        || 'download'
      const url = URL.createObjectURL(await response.blob())
      const save = document.createElement('a')
      save.href = url
      save.download = name
      document.body.appendChild(save)
      save.click()
      save.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    })
  }, true)
}
