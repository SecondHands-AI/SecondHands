// @vitest-environment happy-dom
import { cleanup, render, screen, within } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test } from 'vitest'
import RepTable from './RepTable'
import { repRows } from './messages'
import type { RepEventMessage, StandMessage } from './types'

afterEach(cleanup)

const stands: StandMessage[] = [
  { type: 'stand', session_id: 's', rep: 1, t_ms: 1300, rise_start_ms: 1000, rise_ms: 300, flags: [] },
  { type: 'stand', session_id: 's', rep: 2, t_ms: 4000, rise_start_ms: 1500, rise_ms: 2500, flags: ['slow_rise'] },
  { type: 'stand', session_id: 's', rep: 3, t_ms: 6400, rise_start_ms: 6000, rise_ms: 400, flags: [] },
]
const reps: RepEventMessage[] = [
  { type: 'rep_event', session_id: 's', exercise: 'chair_stand', rep: 1, phase: 'seated', duration_ms: 2100, rise_ms: 300, sit_ms: 283,
    depth_score: 1, lean_peak_deg: 11.4, quality: { status: 'pass' }, flags: [], cues: [], source: 'rules' },
  { type: 'rep_event', session_id: 's', exercise: 'chair_stand', rep: 2, phase: 'seated', duration_ms: 3900, rise_ms: 2500, sit_ms: 450,
    depth_score: .97, lean_peak_deg: 38.2, quality: { status: 'review', tracked_fraction: .7 }, flags: ['slow_rise', 'trunk_lean', 'tracking_review'],
    cues: ['Try to stand up a little quicker.'], source: 'rules' },
]

test('the rep table lists sit-to-stand and stand-to-sit milliseconds, quality, and flags per stand', () => {
  render(<RepTable rows={repRows({ stands, repEvents: reps })} />)
  const table = screen.getByRole('table', { name: 'Per-rep detail' })
  const rows = within(table).getAllByRole('row').slice(1)
  expect(rows).toHaveLength(3)
  const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map(cell => cell.textContent)
  expect(cells(rows[0]!)).toEqual(['1', '300', '283', '2100', '11', '1.00', 'pass', 'clean'])
  expect(cells(rows[1]!)).toEqual(['2', '2500', '450', '3900', '38', '0.97', 'review', 'slow_rise, trunk_lean, tracking_review'])
  expect(rows[1]).toHaveAttribute('data-quality', 'review')
  // The third stand has no completed sit yet.
  expect(cells(rows[2]!)).toEqual(['3', '400', '—', '—', '—', '—', 'pending', 'clean'])
})

test('an empty table says so', () => {
  render(<RepTable rows={[]} />)
  expect(screen.getByText('No reps yet.')).toBeVisible()
})
