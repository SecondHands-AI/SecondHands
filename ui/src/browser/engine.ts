/**
 * The page's handle on the analysis engine worker (`engine.worker.ts`). The worker starts
 * on first use and is shared by the tracker, the session list and the data pages.
 */
import type { TrackerMessage } from '../tracker/types'

export interface EngineReply { status: number; body: string; content_type: string; filename: string | null }
type Pending = { resolve: (value: unknown) => void; reject: (error: Error) => void }

let worker: Worker | null = null
let loaded: Promise<void> | null = null
let nextId = 1
const pending = new Map<number, Pending>()
let statusText = ''
const listeners = new Set<() => void>()

function post<T>(op: string, args: object): Promise<T> {
  if (!worker) {
    worker = new Worker(new URL('./engine.worker.ts', import.meta.url), { type: 'module' })
    worker.onmessage = (event: MessageEvent<{ id?: number; ok?: boolean; value?: unknown; error?: string; status?: string }>) => {
      const data = event.data
      if (data.status !== undefined) { statusText = data.status; listeners.forEach(l => l()); return }
      const entry = pending.get(data.id!)
      if (!entry) return
      pending.delete(data.id!)
      if (data.ok) entry.resolve(data.value)
      else entry.reject(new Error(data.error))
    }
  }
  const id = nextId++
  return new Promise<T>((resolve, reject) => {
    pending.set(id, { resolve: resolve as (value: unknown) => void, reject })
    worker!.postMessage({ id, op, args })
  })
}

/** Load the engine once; later calls share the same load. A failed load can be retried. */
export function loadEngine(): Promise<void> {
  loaded ??= post<void>('init', { engineUrl: new URL('engine/secondhands.zip', document.baseURI).href })
  loaded.catch(() => { loaded = null })
  return loaded
}

export const engineStatus = {
  get: () => statusText,
  subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener) } },
}

export async function engineCommand(message: object, context?: object): Promise<TrackerMessage[]> {
  await loadEngine()
  return post<TrackerMessage[]>('command', { message, context })
}

export function engineFrame(landmarks: number[][] | null, capturedMs: number, imageSize: [number, number], inferenceMs: number): Promise<TrackerMessage[]> {
  return post<TrackerMessage[]>('frame', { landmarks, capturedMs, imageSize, inferenceMs })
}

export async function engineRequest(method: string, path: string, query: Record<string, string> = {}, body: unknown = null): Promise<EngineReply> {
  await loadEngine()
  return post<EngineReply>('request', { method, path, query, body })
}
