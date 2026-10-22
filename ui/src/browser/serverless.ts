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

const isPhone = () => typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches

/**
 * This browser's cameras, in the order the camera picker numbers them.
 *
 * Until the page has camera permission, browsers hide the cameras: Safari on iPhone lists
 * none, others list them without names or ids. The picker then offers the front and back
 * camera on a phone (the default camera elsewhere), opened by facing; after the first
 * start it shows the real names.
 */
export async function browserCameras(): Promise<CameraInfo[]> {
  const devices = navigator.mediaDevices?.enumerateDevices ? await navigator.mediaDevices.enumerateDevices() : []
  videoDevices = devices.filter(d => d.kind === 'videoinput' && d.deviceId && d.label)
  if (videoDevices.length) return videoDevices.map((d, index) => ({ index, name: d.label, label: d.label }))
  return isPhone()
    ? [{ index: 0, name: 'front', label: 'Front camera' }, { index: 1, name: 'back', label: 'Back camera' }]
    : [{ index: 0, name: 'default', label: 'Default camera' }]
}

/** `getUserMedia` constraints for the picker's camera index. */
export async function cameraConstraints(index: number): Promise<MediaTrackConstraints> {
  if (!videoDevices.length) await browserCameras().catch(() => [])
  const base = { width: { ideal: 640 }, height: { ideal: 480 } }
  const deviceId = videoDevices[index]?.deviceId
  if (deviceId) return { ...base, deviceId: { exact: deviceId } }
  return { ...base, facingMode: index === 1 && isPhone() ? 'environment' : 'user' }
}

/** Constraints for when the chosen camera cannot be opened: whichever camera the browser picks. */
export const fallbackConstraints: MediaTrackConstraints = { width: { ideal: 640 }, height: { ideal: 480 } }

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
