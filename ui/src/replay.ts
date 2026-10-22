/**
 * Replay mode for the static (GitHub Pages) build: `VITE_REPLAY=1`.
 *
 * There is no Python service on a static host, so instead of a WebSocket the tracker gets
 * a stand-in socket that plays back sessions recorded from the real analysis engine
 * (`scripts/record_replays.py`, synthetic movement, no video). Every message is the one
 * the service sent; only the transport is replaced.
 */
export const REPLAY = import.meta.env.VITE_REPLAY === '1'

/** Where the tracker and the data pages live: separate paths on the service, one page here. */
export const LINKS = REPLAY
  ? { tracker: './index.html#clinic', ops: './index.html?view=ops#live' }
  : { tracker: '/tracker', ops: '/ops' }

type Recorded = [number, Record<string, unknown> & { type: string }][]
type Handler<E> = ((event: E) => void) | null

interface ReplaySocket {
  readyState: number
  onopen: Handler<Event>
  onmessage: Handler<MessageEvent>
  onclose: Handler<CloseEvent>
  onerror: Handler<Event>
  send: (data: string) => void
  close: () => void
}

export function replaySocketFactory(): WebSocket {
  let timers: number[] = []
  let recording: Recorded = []
  const socket: ReplaySocket = {
    readyState: 0, onopen: null, onmessage: null, onclose: null, onerror: null,
    send(data: string) {
      const message = JSON.parse(data) as { type: string; protocol?: string; hands_free?: boolean }
      if (message.type === 'start') void play(message.protocol ?? '5xsts', Boolean(message.hands_free))
      else if (message.type === 'stop') finish()
      else if (message.type === 'ping') emit({ type: 'pong' })
      else if (message.type === 'mark_baseline' || message.type === 'note') emit({ type: 'error', fatal: false, message: 'Sessions are not stored in the replay.' })
    },
    close() { clear(); socket.readyState = 3 },
  }
  const emit = (payload: object) => socket.onmessage?.({ data: JSON.stringify(payload) } as MessageEvent)
  const clear = () => { timers.forEach(id => clearTimeout(id)); timers = [] }
  async function play(protocol: string, handsFree: boolean) {
    clear()
    const name = handsFree && protocol === '5xsts' ? '5xsts.hands-free' : protocol
    try {
      const response = await fetch(`replays/${name}.json`)
      if (!response.ok) throw new Error(String(response.status))
      recording = await response.json() as Recorded
    } catch {
      emit({ type: 'error', fatal: true, message: `No replay is available for ${protocol}.` })
      return
    }
    // Messages after the session summary belong to the recorded stop; hold them for `finish`.
    const end = recording.findIndex(([, m]) => m.type === 'session_summary')
    const live = end < 0 ? recording : recording.slice(0, end)
    for (const [t, payload] of live) timers.push(window.setTimeout(() => emit(payload), t))
    const last = live.at(-1)?.[0] ?? 0
    timers.push(window.setTimeout(finish, last + 1500))
  }
  function finish() {
    clear()
    const summary = recording.find(([, m]) => m.type === 'session_summary')
    if (summary) emit({ ...summary[1], stored: false })
    emit({ type: 'stopped', session_id: null })
  }
  window.setTimeout(() => { socket.readyState = 1; socket.onopen?.(new Event('open')) }, 0)
  return socket as unknown as WebSocket
}
