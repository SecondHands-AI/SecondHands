import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { attemptComplete, initialTrackerState, reduceTracker, type TrackerState } from './messages'
import type { Course, StartOptions, TrackerMessage } from './types'
import { REPLAY, replaySocketFactory } from '../replay'

type SocketLike = Pick<WebSocket, 'onopen' | 'onmessage' | 'onclose' | 'onerror' | 'send' | 'close' | 'readyState'>

export function defaultSocketFactory(): SocketLike {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return new WebSocket(`${scheme}://${location.host}/api/tracker`)
}

export interface TrackerControls {
  state: TrackerState
  start: (options: StartOptions) => void
  stop: () => void
  setThresholds: (thresholds: Record<string, number>, course?: Partial<Course>) => void
  /** The operator's spoken "Go" for the timed up and go; the service stamps the frame time. */
  cue: () => void
  markBaseline: () => void
  note: (text: string) => void
  /** Someone else holds the laptop's camera: Start stays disabled until it is free. */
  inUse: boolean
}

/**
 * One WebSocket to `/api/tracker`, kept open across sessions so that `mark_baseline`
 * and `note` can follow a `stop`. State comes only from the reducer over the messages.
 */
export function useTrackerSession(factory: () => SocketLike = REPLAY ? replaySocketFactory : defaultSocketFactory): TrackerControls {
  const [state, dispatch] = useReducer(reduceTracker, initialTrackerState)
  const socket = useRef<SocketLike | null>(null)
  const pendingStart = useRef<StartOptions | null>(null)

  const send = useCallback((message: TrackerMessage) => {
    const current = socket.current
    if (!current || current.readyState !== 1) return false
    current.send(JSON.stringify(message))
    return true
  }, [])

  const connect = useCallback(() => {
    if (socket.current && socket.current.readyState <= 1) return socket.current
    const created = factory()
    socket.current = created
    created.onopen = () => {
      if (socket.current !== created) return
      const options = pendingStart.current
      pendingStart.current = null
      if (options) created.send(JSON.stringify({ type: 'start', ...options }))
    }
    created.onmessage = event => {
      if (socket.current !== created) return
      let data: TrackerMessage
      try { data = JSON.parse(String(event.data)) } catch { return }
      dispatch(data)
      // Hands-free stop: both hands raised. Stop and save, exactly as the button does.
      if (data.type === 'gesture' && data.action === 'stop') created.send(JSON.stringify({ type: 'stop' }))
    }
    created.onerror = () => {
      if (socket.current !== created) return
      dispatch({ type: 'error', fatal: true, message: 'Connection failed. Start or check the Python service (just dev-api).' })
    }
    created.onclose = () => {
      if (socket.current !== created) return
      socket.current = null
      dispatch({ type: 'disconnected' })
    }
    return created
  }, [factory])

  const start = useCallback((options: StartOptions) => {
    dispatch({ type: 'connecting' })
    const current = connect()
    if (current.readyState === 1) current.send(JSON.stringify({ type: 'start', ...options }))
    else pendingStart.current = options
  }, [connect])

  const stop = useCallback(() => { send({ type: 'stop' }) }, [send])
  const setThresholds = useCallback((thresholds: Record<string, number>, course?: Partial<Course>) => {
    send(course ? { type: 'set_thresholds', thresholds, course } : { type: 'set_thresholds', thresholds })
  }, [send])
  const cue = useCallback(() => { send({ type: 'cue' }) }, [send])
  const markBaseline = useCallback(() => { send({ type: 'mark_baseline' }) }, [send])
  const note = useCallback((text: string) => { send({ type: 'note', text }) }, [send])

  // The protocol ends at the target stand; stop once the person is back on the seat so the
  // final sit is in the record. The service, not this hook, decides the count.
  const stopping = useRef(false)
  useEffect(() => {
    if (state.connection !== 'running') { stopping.current = false; return }
    if (!stopping.current && attemptComplete(state) && state.phase === 'seated') {
      stopping.current = true
      stop()
    }
  }, [state, stop])

  // One camera, one session: while idle, ask the service every few seconds whether another
  // browser holds the camera, so Start can be disabled before anyone presses it.
  const [inUse, setInUse] = useState(false)
  const idle = state.connection !== 'running' && state.connection !== 'connecting' && state.connection !== 'stopping'
  useEffect(() => {
    if (REPLAY || !idle) { setInUse(false); return }
    let live = true
    const check = () => {
      fetch('/api/tracker/status')
        .then(async response => { if (live && response.ok) setInUse(Boolean((await response.json() as { busy?: boolean }).busy)) })
        .catch(() => undefined)
    }
    check()
    const timer = window.setInterval(check, 3000)
    return () => { live = false; window.clearInterval(timer) }
  }, [idle])

  useEffect(() => () => {
    const current = socket.current
    socket.current = null
    current?.close()
  }, [])

  return { state, start, stop, setThresholds, cue, markBaseline, note, inUse }
}
