// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import SessionList from './SessionList'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const row = (id: string) => ({ id, participant_label: 'P-01', protocol: '5xsts', exercise: 'chair_stand', started_at: '2026-10-18T09:00:00', ended_at: '2026-10-18T09:01:00', reps: 5, duration_ms: 9000, quality: 'pass', runtime: 'fake', model: 'fake', median_inference_ms: 1.6, note: '', is_baseline: false })

test('ticked sessions are deleted only after an on-page confirmation', async () => {
  let rows = [row('s-1'), row('s-2')]
  const posts: unknown[] = []
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => {
    if (url === '/api/sessions/delete') { posts.push(JSON.parse(String(init?.body))); rows = rows.slice(1); return Promise.resolve({ ok: true, json: () => Promise.resolve({ deleted: ['s-1'] }) }) }
    return Promise.resolve({ ok: true, json: () => Promise.resolve(rows) })
  })
  render(<SessionList refreshKey="" highlight={null} />)
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select session s-1' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete selected (1)' }))
  expect(posts).toEqual([])
  fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Deleted 1 session')
  expect(posts).toEqual([{ ids: ['s-1'] }])
})
