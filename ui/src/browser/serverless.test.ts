// @vitest-environment happy-dom
import { afterEach, beforeAll, expect, test, vi } from 'vitest'

const engineRequest = vi.fn()
vi.mock('./engine', () => ({ engineRequest: (...args: unknown[]) => engineRequest(...args) }))

const original = vi.fn(async () => new Response('static file'))

beforeAll(async () => {
  window.fetch = original as unknown as typeof fetch
  const { installServerless } = await import('./serverless')
  installServerless()
})
afterEach(() => { engineRequest.mockReset(); original.mockClear() })

test('/api calls go to the engine with method, path, query and JSON body', async () => {
  engineRequest.mockResolvedValue({ status: 200, body: '{"ok":true,"reference_ms":9500}', content_type: 'application/json', filename: null })
  const response = await fetch('/api/sessions/s-1/reference?x=1', { method: 'POST', body: JSON.stringify({ seconds: 9.5 }) })
  expect(engineRequest).toHaveBeenCalledWith('POST', '/api/sessions/s-1/reference', { x: '1' }, { seconds: 9.5 })
  expect(response.ok).toBe(true)
  expect(await response.json()).toEqual({ ok: true, reference_ms: 9500 })
  expect(original).not.toHaveBeenCalled()
})

test('engine errors keep their HTTP status, and downloads their file name', async () => {
  engineRequest.mockResolvedValueOnce({ status: 404, body: '{"detail":"Unknown session"}', content_type: 'application/json', filename: null })
  expect((await fetch('/api/sessions/nope')).status).toBe(404)
  engineRequest.mockResolvedValueOnce({ status: 200, body: 'session_id\n', content_type: 'text/csv', filename: 'secondhands-sessions.csv' })
  const csv = await fetch('/api/analysis/sessions.csv')
  expect(csv.headers.get('content-disposition')).toContain('secondhands-sessions.csv')
  expect(await csv.text()).toBe('session_id\n')
})

test('other requests, such as the recorded replays, still use the network', async () => {
  await fetch('replays/5xsts.json')
  expect(original).toHaveBeenCalledOnce()
  expect(engineRequest).not.toHaveBeenCalled()
})

function devices(list: Partial<MediaDeviceInfo>[], coarse: boolean) {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { enumerateDevices: async () => list } })
  window.matchMedia = ((query: string) => ({ matches: coarse && query === '(pointer: coarse)' })) as unknown as typeof matchMedia
}

test('before camera permission a phone offers front and back cameras by facing', async () => {
  const { browserCameras, cameraConstraints } = await import('./serverless')
  devices([], true)
  expect((await browserCameras()).map(c => c.label)).toEqual(['Front camera', 'Back camera'])
  expect(await cameraConstraints(0)).toMatchObject({ facingMode: 'user' })
  expect(await cameraConstraints(1)).toMatchObject({ facingMode: 'environment' })
  devices([{ kind: 'videoinput', deviceId: '', label: '' }], false)
  expect((await browserCameras()).map(c => c.label)).toEqual(['Default camera'])
})

test('after permission the cameras are listed by name and opened by id', async () => {
  const { browserCameras, cameraConstraints } = await import('./serverless')
  devices([{ kind: 'audioinput', deviceId: 'm', label: 'Mic' }, { kind: 'videoinput', deviceId: 'f', label: 'Front Camera' }, { kind: 'videoinput', deviceId: 'b', label: 'Back Camera' }], true)
  expect((await browserCameras()).map(c => c.label)).toEqual(['Front Camera', 'Back Camera'])
  expect(await cameraConstraints(1)).toMatchObject({ deviceId: { exact: 'b' } })
})
