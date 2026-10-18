import { useCallback, useEffect, useRef, useState } from 'react'
import type { ConnectionState, OpenOptions, Pose, Protocol, Reference, RepEvent, Summary, TracePoint } from './types'

export function useAssessment() {
  const [state, setState] = useState<ConnectionState>('idle')
  const [error, setError] = useState('')
  const [pose, setPose] = useState<Pose | null>(null)
  const [references, setReferences] = useState<Reference[]>([])
  const [events, setEvents] = useState<RepEvent[]>([])
  const [trace, setTrace] = useState<TracePoint[]>([])
  const [summary, setSummary] = useState<Summary | null>(null)
  const [protocol, setProtocol] = useState<Protocol | null>(null)
  const [options, setOptions] = useState<OpenOptions | null>(null)
  const [pending, setPending] = useState(false)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const socket = useRef<WebSocket | null>(null)
  const frameTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const commandTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const running = useRef(false)
  const finished = useRef(false)
  const polling = useRef(false)
  const active = ['connecting', 'setup', 'running', 'finishing'].includes(state)

  const clearTimers = useCallback(() => {
    clearTimeout(frameTimer.current); clearTimeout(commandTimer.current)
  }, [])
  const send = useCallback((payload: object) => {
    if (socket.current?.readyState === WebSocket.OPEN) { socket.current.send(JSON.stringify(payload)); return true }
    setError('The local connection is closed. Start a new check to reconnect.'); return false
  }, [])
  const command = useCallback((payload: object) => {
    setError(''); setPending(true)
    if (!send(payload)) setPending(false)
    clearTimeout(commandTimer.current)
    commandTimer.current = setTimeout(() => {
      setPending(false); setError('The local service is taking longer than expected. You can stop this attempt and try again.')
    }, 20000)
  }, [send])

  const open = useCallback((next: OpenOptions) => {
    clearTimers()
    if (socket.current) { socket.current.onclose = null; socket.current.close() }
    setState('connecting'); setError(''); setPose(null); setSummary(null); setReferences([])
    setEvents([]); setTrace([]); setSessionId(null); setOptions(next); setPending(true)
    running.current = false; finished.current = false; polling.current = true
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/api/tracker`)
    let opened = false
    socket.current = ws
    const nextFrame = () => {
      clearTimeout(frameTimer.current)
      frameTimer.current = setTimeout(() => {
        if (ws === socket.current && ws.readyState === WebSocket.OPEN && !finished.current && polling.current) ws.send(JSON.stringify({ type: 'frame' }))
      }, 100)
    }
    commandTimer.current = setTimeout(() => {
      if (ws !== socket.current) return
      setError('Could not open the local capture service. Check that the API is running, then try again.')
      setState('error'); setPending(false); ws.close()
    }, 45000)
    ws.onopen = () => ws.send(JSON.stringify({ type: 'open', protocol_id: '5xsts', ...next }))
    ws.onmessage = event => {
      if (socket.current !== ws) return
      let data: Record<string, unknown>
      try { data = JSON.parse(event.data) } catch { setError('The service returned an unreadable message.'); return }
      if (['opened', 'reference', 'started', 'session_summary', 'protocol_selected', 'error'].includes(data.type as string)) {
        clearTimeout(commandTimer.current); setPending(false)
      }
      switch (data.type) {
        case 'opened':
          opened = true
          setSessionId(data.session_id as string); setProtocol(data.protocol as Protocol)
          setState('setup'); nextFrame(); break
        case 'pose': {
          const frame = data as unknown as Pose
          setPose(frame)
          if (running.current) setTrace(previous => [...previous.slice(-5999), {
            t_ms: frame.elapsed_ms, frame_id: frame.frame_id,
            hip_height: frame.features.hip_height, relative_hip_height: frame.features.relative_hip_height,
            valid: frame.quality.valid, phase: frame.phase, keypoints: frame.keypoints,
          }])
          nextFrame(); break
        }
        case 'busy': case 'discarded': nextFrame(); break
        case 'reference': {
          const reference = data.reference as Reference
          setReferences(previous => [...previous.filter(r => r.position !== reference.position), reference]); break
        }
        case 'started': running.current = true; setState('running'); setTrace([]); break
        case 'rep_event': setEvents(previous => [...previous, data as unknown as RepEvent]); break
        case 'session_summary':
          finished.current = true; running.current = false; clearTimers()
          setSummary(data as unknown as Summary); setState('complete'); setPending(false)
          ws.close(); break
        case 'error':
          setError(data.message as string || 'The local service could not complete that action.')
          if (!opened) { finished.current = true; polling.current = false; clearTimers(); setState('error'); ws.close() }
          else if (data.fatal) {
            polling.current = false; clearTimers(); setState('finishing')
            // Capture failure is followed by a persisted summary. Give that result time to arrive.
            commandTimer.current = setTimeout(() => { finished.current = true; setState('error'); ws.close() }, 5000)
          }
          break
      }
    }
    ws.onerror = () => setError('The local service is unavailable. Start the API and try again.')
    ws.onclose = () => {
      if (socket.current !== ws) return
      clearTimers(); setPending(false)
      if (!finished.current) {
        running.current = false; setState('error')
        setError(previous => previous || 'Connection lost. The attempt has ended. Check saved assessments before starting again.')
      }
    }
  }, [clearTimers])

  const stop = useCallback((type: 'stop' | 'pause' = 'stop') => {
    polling.current = false; clearTimeout(frameTimer.current); command({ type }); setState('finishing')
    clearTimeout(commandTimer.current)
    commandTimer.current = setTimeout(() => {
      setError('Saving did not finish in time. Check saved assessments before starting again.')
      setPending(false); setState('error'); socket.current?.close()
    }, 20000)
  }, [command])
  const reset = useCallback(() => {
    clearTimers(); finished.current = true; socket.current?.close(); socket.current = null
    setState('idle'); setPose(null); setReferences([]); setEvents([]); setTrace([])
    setSummary(null); setError(''); setPending(false); setOptions(null); setSessionId(null)
  }, [clearTimers])

  useEffect(() => {
    const timer = setInterval(() => {
      if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify({ type: 'ping' }))
    }, 10000)
    return () => { clearInterval(timer); clearTimers(); if (socket.current) { socket.current.onclose = null; socket.current.close() } }
  }, [clearTimers])
  useEffect(() => {
    if (!active) return
    const prevent = (event: BeforeUnloadEvent) => { event.preventDefault() }
    window.addEventListener('beforeunload', prevent)
    return () => window.removeEventListener('beforeunload', prevent)
  }, [active])

  return { state, error, pose, references, events, trace, summary, protocol, options, pending,
    sessionId, active, open, stop, reset, command, dismissError: () => setError('') }
}
export type AssessmentController = ReturnType<typeof useAssessment>
