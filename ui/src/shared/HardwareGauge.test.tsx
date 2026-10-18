// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import HardwareGauge from './HardwareGauge'

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear() })

function stubMetrics(body: object) {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => body })))
}

test('shows NPU, GPU, CPU and memory from the stats feed and collapses to a one-line pill', async () => {
  stubMetrics({ live: { fps: 20 }, inference_ms: { recent: [1.5, 1.7] },
    hardware: { connected: true, latest: { npu: 42, gpu: 10, cpu: 31, mem: 55 }, npu_recent: [30, 42] } })
  render(<HardwareGauge />)
  expect(await screen.findByLabelText('NPU 42 percent')).toBeInTheDocument()
  expect(screen.getByLabelText('Memory 55 percent')).toBeInTheDocument()
  expect(screen.getByText('1.6 ms')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Snapdragon live/ }))
  expect(screen.queryByLabelText('NPU 42 percent')).not.toBeInTheDocument()
  expect(screen.getByText('NPU 42%')).toBeInTheDocument()
})

test('stays hidden when the service has no hardware feed', async () => {
  stubMetrics({ hardware: null })
  const { container } = render(<HardwareGauge />)
  await new Promise(r => setTimeout(r, 10))
  expect(container).toBeEmptyDOMElement()
})
