// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import HomeView from './HomeView'
import { initialTrackerState, reduceTracker, type TrackerState } from './messages'
import type { TrackerControls } from './useTrackerSession'
import type { TrackerMessage } from './types'

afterEach(cleanup)

const options = { protocol: '5xsts', participant_label: 'P-A', camera_index: 0 }
function controls(state: TrackerState): TrackerControls & { calls: string[] } {
  const calls: string[] = []
  return {
    state, calls,
    start: () => calls.push('start'), stop: () => calls.push('stop'),
    setThresholds: () => calls.push('thresholds'), cue: () => calls.push('cue'),
    markBaseline: () => calls.push('baseline'), note: () => calls.push('note'), inUse: false,
  }
}
const started: TrackerMessage = {
  type: 'started', session_id: 's-1', version: 1, protocol: '5xsts', exercise: 'chair_stand', participant_label: 'P-A',
  target_reps: 5, thresholds: { seated_drop: .5 }, runtime: 'fake', model: 'synthetic-pose', baseline: null,
}
const stand = (rep: number): TrackerMessage => ({ type: 'stand', session_id: 's-1', rep, t_ms: rep * 1000, rise_start_ms: rep * 1000 - 400, rise_ms: 400, flags: [] })

test('the Home view shows one instruction, dots for progress, and no digits', () => {
  const idle = controls(initialTrackerState)
  const { container, rerender } = render(<HomeView controls={idle} options={options} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Sit')
  fireEvent.click(screen.getByRole('button', { name: 'Start' }))
  expect(idle.calls).toEqual(['start'])
  let state = [started, { type: 'phase', phase: 'seated', t_ms: 0, rep: 0 }].reduce(reduceTracker, initialTrackerState)
  state = [stand(1), stand(2), { type: 'phase', phase: 'standing', t_ms: 2000, rep: 2 }].reduce(reduceTracker, state)
  const running = controls(state)
  rerender(<HomeView controls={running} options={options} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Sit down')
  const dots = container.querySelectorAll('.dots i')
  expect(dots).toHaveLength(5)
  expect(container.querySelectorAll('.dots i.done')).toHaveLength(2)
  expect(container.textContent).not.toMatch(/\d/)
  expect(screen.queryByText(/stands counted|ms|°/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'I need a break' }))
  expect(running.calls).toEqual(['stop'])
  state = [stand(3), stand(4), stand(5)].reduce(reduceTracker, state)
  rerender(<HomeView controls={controls(state)} options={options} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Done')
  expect(container.querySelectorAll('.dots i.done')).toHaveLength(5)
  expect(container.textContent).not.toMatch(/\d/)
})

test('the Home view on the step test shows one instruction and a time bar, still no digits', () => {
  const stepStarted: TrackerMessage = { ...started, protocol: 'step-2min', exercise: 'step_test', target_reps: null, window_s: 120, variant: null }
  let state = [stepStarted, { type: 'phase', phase: 'ready', t_ms: 500, rep: 0 }].reduce(reduceTracker, initialTrackerState)
  const { container, rerender } = render(<HomeView controls={controls(state)} options={{ ...options, protocol: 'step-2min' }} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('March in place')
  expect(container.querySelector('.timebar')).not.toBeNull()
  expect(container.querySelectorAll('.dots i')).toHaveLength(0)
  state = [
    { type: 'phase', phase: 'stepping', t_ms: 800, rep: 0 },
    { type: 'step', session_id: 's-1', rep: 1, side: 'right', side_count: 1, counted: true, t_ms: 60500, lift_start_ms: 60200, rise_ms: 300, elapsed_ms: 60000, flags: [] },
  ].reduce(reduceTracker, state)
  rerender(<HomeView controls={controls(state)} options={{ ...options, protocol: 'step-2min' }} />)
  expect((container.querySelector('.timebar i') as HTMLElement).style.width).toBe('50%')
  expect(container.textContent).not.toMatch(/\d/)
  state = [{ type: 'phase', phase: 'done', t_ms: 120500, rep: 1 }].reduce(reduceTracker, state)
  rerender(<HomeView controls={controls(state)} options={{ ...options, protocol: 'step-2min' }} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Done')
  // Before a session starts, the idle instruction follows the selected protocol.
  rerender(<HomeView controls={controls(initialTrackerState)} options={{ ...options, protocol: 'balance-knee-lift' }} />)
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Stand still')
})

test('preferences persist per browser and read-aloud uses the Web Speech API when present', () => {
  const speak = vi.fn()
  vi.stubGlobal('speechSynthesis', { speak, cancel: vi.fn() })
  vi.stubGlobal('SpeechSynthesisUtterance', class { rate = 1; constructor(public text: string) {} })
  render(<HomeView controls={controls(initialTrackerState)} options={options} />)
  fireEvent.click(screen.getByRole('button', { name: 'Bigger text' }))
  fireEvent.click(screen.getByRole('button', { name: 'Read aloud' }))
  expect(localStorage.getItem('sh-tracker-big-text')).toBe('true')
  expect(localStorage.getItem('sh-tracker-read-aloud')).toBe('true')
  expect(speak).toHaveBeenCalled()
  expect((speak.mock.calls[0]![0] as { text: string }).text).toBe('Sit')
  vi.unstubAllGlobals()
  localStorage.clear()
})

test('while another session holds the camera, Start is disabled and says why', () => {
  const busy = { ...controls(initialTrackerState), inUse: true }
  render(<HomeView controls={busy} options={options} />)
  expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled()
  expect(screen.getByRole('status')).toHaveTextContent('Someone else is using the laptop camera')
})

test('while running, the Home view shows the camera with a plain-words status', () => {
  const pose: TrackerMessage = {
    type: 'pose', session_id: 's-1', version: 1, frame_id: 1, captured_ms: 0, inference_ms: 1.6, runtime: 'fake', model: 'fake',
    keypoints: Array.from({ length: 17 }, () => [0.5, 0.5, 0.9]), image_size: [640, 480], angles: {}, phase: 'seated', rep: 0, person_confidence: 0.9,
  }
  const state = [started, pose].reduce(reduceTracker, initialTrackerState)
  render(<HomeView controls={controls(state)} options={options} />)
  expect(screen.getByRole('img', { name: 'Live camera frame with keypoint overlay' })).toBeInTheDocument()
  expect(screen.getByText("You're in view")).toBeInTheDocument()
})
