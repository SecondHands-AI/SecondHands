// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import Review from './Review'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const row = { id: 's-1', participant_label: 'P-01', protocol: '5xsts', started_at: '2026-10-18T09:00:00', reps: 5, duration_ms: 9500, reference_ms: 9300, quality: 'pass', review_status: null }
const record = { session_id: 's-1', protocol: '5xsts', participant_label: 'P-01', started_at: '2026-10-18T09:00:00', reps: 5, total_time_ms: 9400, reference_time_ms: 9300, difference_from_reference_ms: 100, quality: 'pass', frames: 100, frames_with_person: 98, median_inference_ms: 1.6, classifier_agreement: null, flags: [], transitions: [{ rep: 1, sit_to_stand_ms: 900, stand_to_sit_ms: 1000, duration_ms: 1900, quality: 'pass', flags: [] }], trace_file: null, review_status: null, review_note: '' }

test('a reviewer opens a session, sees its numbers and records a decision', async () => {
  const posts: unknown[] = []
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => {
    if (url.endsWith('/review')) { posts.push(JSON.parse(String(init?.body))); return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }) }
    if (url.endsWith('/export')) return Promise.resolve({ ok: true, json: () => Promise.resolve(record) })
    return Promise.resolve({ ok: true, json: () => Promise.resolve([row]) })
  })
  render(<Review />)
  fireEvent.click(await screen.findByText('P-01'))
  expect(await screen.findByText('+0.10 s')).toBeInTheDocument()
  expect(screen.getByText('98%')).toBeInTheDocument()
  fireEvent.change(screen.getByPlaceholderText(/Why:/), { target: { value: 'clean run' } })
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved: Accepted')
  expect(posts).toEqual([{ status: 'accepted', note: 'clean run' }])
})
