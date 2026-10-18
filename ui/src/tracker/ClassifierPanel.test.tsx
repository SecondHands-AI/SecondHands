// @vitest-environment happy-dom
import { cleanup, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test } from 'vitest'
import ClassifierPanel from './ClassifierPanel'
import { initialTrackerState } from './messages'
import type { ClassifierMessage, SessionSummary } from './types'

afterEach(cleanup)

const live: ClassifierMessage = {
  type: 'classifier', session_id: 's-1', version: 1, t_ms: 1200, label: 'rising', confidence: 0.87,
  rule_phase: 'rising', agrees: true, agreement: 0.912, inference_ms: 0.21, runtime: 'executorch-qnn-htp', model: 'phase-mlp',
}

test('the panel shows the live label, confidence, agreement, NPU badge, and ms', () => {
  render(<ClassifierPanel state={{ ...initialTrackerState, classifier: live }} />)
  const panel = screen.getByLabelText('Phase model (System 1)')
  expect(panel).toHaveTextContent('Phase model (System 1)')
  expect(panel).toHaveTextContent('rising')
  expect(panel).toHaveTextContent('87%')
  expect(panel).toHaveTextContent('agrees with rules 91%')
  expect(screen.getByText('NPU')).toBeVisible()
  expect(panel).toHaveTextContent('0.21 ms')
})

test('after stop the stored agreement and median from the summary are shown on the CPU', () => {
  const summary = {
    type: 'session_summary', classifier_agreement: 0.8, classifier_median_ms: 0.05,
    classifier_model: 'phase-mlp', classifier_runtime: 'executorch-xnnpack',
  } as unknown as SessionSummary
  render(<ClassifierPanel state={{ classifier: null, summary }} />)
  expect(screen.getByLabelText('Phase model (System 1)')).toHaveTextContent('agrees with rules 80%')
  expect(screen.getByText('CPU')).toBeVisible()
  expect(screen.getByText('0.05 ms')).toBeVisible()
})

test('nothing renders when the classifier did not run', () => {
  const { container } = render(<ClassifierPanel state={initialTrackerState} />)
  expect(container).toBeEmptyDOMElement()
})
