import type { Assessment, Protocol, Review, Summary } from './types'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...(options?.body ? { 'Content-Type': 'application/json' } : {}), ...options?.headers },
    signal: options?.signal ?? AbortSignal.timeout(15000),
  })
  if (!response.ok) {
    let detail: unknown
    try { detail = (await response.json()).detail } catch { /* Use status below. */ }
    throw new Error(typeof detail === 'string' ? detail : `The local service could not complete this request (${response.status}).`)
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>
}
export const api = {
  health: () => request<{ status: string }>('/health'),
  protocols: () => request<Protocol[]>('/protocols'),
  sessions: () => request<Summary[]>('/sessions'),
  session: (id: string) => request<Assessment>(`/sessions/${encodeURIComponent(id)}`),
  review: (id: string, value: Review) => request<Assessment>(`/sessions/${encodeURIComponent(id)}/review`, { method: 'PUT', body: JSON.stringify(value) }),
  baseline: (id: string) => request<{ ok: boolean }>(`/sessions/${encodeURIComponent(id)}/baseline`, { method: 'POST' }),
  remove: (id: string) => request<void>(`/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  async export(id: string) {
    const report = await request<Assessment>(`/sessions/${encodeURIComponent(id)}/export`)
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url; link.download = `secondhands-${id}.json`; link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  },
}
