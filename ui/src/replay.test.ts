// @vitest-environment happy-dom
import { afterEach, expect, test, vi } from 'vitest'
import { replaySocketFactory } from './replay'

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

test('the replay socket plays a recorded session, then its summary and a stop', async () => {
  vi.useFakeTimers()
  const recording = [
    [0, { type: 'started', session_id: 's-1', version: 1, protocol: '5xsts', arming: null }],
    [500, { type: 'stand', rep: 1, t_ms: 500 }],
    [900, { type: 'session_summary', session_id: 's-1', reps: 1 }],
  ]
  const fetched: string[] = []
  vi.stubGlobal('fetch', (url: string) => { fetched.push(url); return Promise.resolve({ ok: true, json: () => Promise.resolve(recording) }) })
  const socket = replaySocketFactory()
  const types: string[] = []
  socket.onmessage = event => types.push(JSON.parse(String(event.data)).type)
  let opened = false
  socket.onopen = () => { opened = true }
  await vi.advanceTimersByTimeAsync(1)
  expect(opened).toBe(true)
  socket.send(JSON.stringify({ type: 'start', protocol: '5xsts', hands_free: true }))
  await vi.advanceTimersByTimeAsync(600)
  expect(fetched).toEqual(['replays/5xsts.hands-free.json'])
  expect(types).toEqual(['started', 'stand'])
  socket.send(JSON.stringify({ type: 'stop' }))
  expect(types.slice(2)).toEqual(['session_summary', 'stopped'])
})
