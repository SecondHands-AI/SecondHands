// @vitest-environment happy-dom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { useAssessment } from './useAssessment'
import { atTime } from './types'

class Socket {
  static OPEN = 1
  static instances: Socket[] = []
  readyState = 0
  onopen: (() => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  sent: Record<string, unknown>[] = []
  constructor(readonly url: string) { Socket.instances.push(this) }
  send(data: string) { this.sent.push(JSON.parse(data)) }
  close() { this.readyState = 3; this.onclose?.() }
  connect() { act(() => { this.readyState = 1; this.onopen?.() }) }
  receive(data: object) { act(() => this.onmessage?.(new MessageEvent('message', { data: JSON.stringify(data) }))) }
}
const options = { source: 'replay' as const, record: false, camera_index: 0, participant: 'Participant A' }
const frame = { type: 'pose', session_id: 's-1', frame_id: 7, captured_ms: 9000, elapsed_ms: 1300, phase: 'rising', reps: 2, source: 'replay', quality: { valid: true, reasons: [] }, keypoints: [], features: { hip_height: .5, relative_hip_height: .8 } }
beforeEach(() => { vi.useFakeTimers(); Socket.instances = []; vi.stubGlobal('WebSocket', Socket) })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers() })

test('does not open a camera or socket until explicitly requested; sends clinical recording consent', () => {
  const { result } = renderHook(useAssessment)
  expect(Socket.instances).toHaveLength(0)
  act(() => result.current.open({ ...options, record: true }))
  const socket = Socket.instances[0]; socket.connect()
  expect(socket.sent[0]).toEqual({ type: 'open', protocol_id: '5xsts', ...options, record: true })
  expect(socket.sent.some(command => command.type === 'start')).toBe(false)
})
test('polls one frame at a time and displays only service counts and elapsed times', () => {
  const { result } = renderHook(useAssessment)
  act(() => result.current.open(options))
  const socket = Socket.instances[0]; socket.connect(); socket.receive({ type: 'opened', session_id: 's-1', protocol: { id: '5xsts' } })
  act(() => vi.advanceTimersByTime(5000))
  expect(socket.sent.filter(command => command.type === 'frame')).toHaveLength(1)
  socket.receive({ type: 'started', session_id: 's-1', cue_ms: 7700 }); socket.receive(frame)
  expect(result.current.pose?.reps).toBe(2)
  expect(result.current.trace[0].t_ms).toBe(1300)
  act(() => vi.advanceTimersByTime(5000))
  expect(result.current.pose?.elapsed_ms).toBe(1300)
  expect(socket.sent.filter(command => command.type === 'frame')).toHaveLength(2)
})
test('an interrupted summary preserves null completion and closes capture transport', () => {
  const { result } = renderHook(useAssessment)
  act(() => result.current.open(options))
  const socket = Socket.instances[0]; socket.connect(); socket.receive({ type: 'opened', session_id: 's-1' })
  act(() => result.current.stop('pause'))
  expect(socket.sent.at(-1)).toEqual({ type: 'pause' })
  socket.receive({ type: 'session_summary', session_id: 's-1', outcome: 'INTERRUPTED', completion_ms: null, elapsed_ms: 3200, reps: 1 })
  expect(result.current.state).toBe('complete')
  expect(result.current.summary?.completion_ms).toBeNull()
  expect(socket.readyState).toBe(3)
  expect(result.current.error).toBe('')
})
test('old connection results cannot enter a new attempt; unmount closes the socket', () => {
  const hook = renderHook(useAssessment)
  act(() => hook.result.current.open(options)); const old = Socket.instances[0]; old.connect()
  act(() => hook.result.current.open(options)); const current = Socket.instances[1]; current.connect()
  current.receive({ type: 'opened', session_id: 's-new' }); old.receive(frame)
  expect(hook.result.current.pose).toBeNull()
  expect(hook.result.current.sessionId).toBe('s-new')
  hook.unmount(); expect(current.readyState).toBe(3)
})
test('review cursor preserves missing measurements rather than interpolating across gaps', () => {
  const trace = [
    { t_ms: 100, frame_id: 1, hip_height: .5, relative_hip_height: .5, phase: 'rising', valid: true },
    { t_ms: 200, frame_id: 2, hip_height: null, relative_hip_height: null, phase: 'unknown', valid: false },
    { t_ms: 300, frame_id: 3, hip_height: .7, relative_hip_height: .9, phase: 'standing', valid: true },
  ]
  expect(atTime(trace, 0)).toBeUndefined()
  expect(atTime(trace, 250)?.valid).toBe(false)
  expect(atTime(trace, 250)?.hip_height).toBeNull()
  expect(atTime(trace, 300)?.frame_id).toBe(3)
  expect(atTime(trace, 900)).toBeUndefined()
  expect(atTime([trace[0], { ...trace[2], t_ms: 1000 }], 800)).toBeUndefined()
})
test('camera-open rejection returns to a retryable state, even when the service error is nonfatal', () => {
  const { result } = renderHook(useAssessment)
  act(() => result.current.open({ ...options, source: 'camera' }))
  const socket = Socket.instances[0]; socket.connect()
  socket.receive({ type: 'error', fatal: false, message: 'Camera is already in use.' })
  expect(result.current.state).toBe('error')
  expect(result.current.active).toBe(false)
  expect(result.current.error).toBe('Camera is already in use.')
  expect(socket.readyState).toBe(3)
})
test('capture failure accepts the persisted incomplete summary before closing', () => {
  const { result } = renderHook(useAssessment)
  act(() => result.current.open(options))
  const socket = Socket.instances[0]; socket.connect(); socket.receive({ type: 'opened', session_id: 's-1' })
  socket.receive({ type: 'error', fatal: true, message: 'Capture failed.' })
  expect(socket.readyState).toBe(1)
  socket.receive({ type: 'session_summary', session_id: 's-1', outcome: 'INCOMPLETE', completion_ms: null })
  expect(result.current.state).toBe('complete')
  expect(result.current.summary?.outcome).toBe('INCOMPLETE')
})

test('a discarded frame cannot cancel the stop watchdog or restart polling', () => {
  const { result } = renderHook(useAssessment)
  act(() => result.current.open(options))
  const socket = Socket.instances[0]; socket.connect(); socket.receive({ type: 'opened', session_id: 's-1' })
  act(() => result.current.stop())
  socket.receive({ type: 'discarded' })
  act(() => vi.advanceTimersByTime(21000))
  expect(socket.sent.filter(command => command.type === 'frame')).toHaveLength(0)
  expect(result.current.state).toBe('error')
  expect(result.current.error).toContain('Saving did not finish')
  expect(socket.readyState).toBe(3)
})
