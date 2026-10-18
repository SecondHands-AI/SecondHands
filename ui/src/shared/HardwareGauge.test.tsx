// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import HardwareGauge from './HardwareGauge'

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear() })

function stubMetrics(body: object) {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => body })))
}

test('one window shows FPS, pose ms and NPU, GPU, CPU, memory panels, and collapses to a pill', async () => {
  stubMetrics({ live: { fps: 21.3 }, inference_ms: { recent: [1.5, 1.7] },
    hardware: { connected: true, latest: { npu: 42, gpu: 10, cpu: 31, mem: 55 } } })
  render(<HardwareGauge />)
  expect(await screen.findByLabelText(/^42 NPU %/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^21 FPS/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^1\.6 MS/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^55 MEM %/)).toBeInTheDocument()
  const panel = screen.getByLabelText(/^42 NPU %/) as HTMLCanvasElement
  expect(panel.style.width).toBe('160px')
  fireEvent.click(screen.getByRole('button', { name: 'Larger' }))
  expect(panel.style.width).toBe('240px')
  expect(localStorage.getItem('mv-hw-gauge-size')).toBe('3')
  const head = screen.getByRole('button', { name: /Snapdragon live/ })
  fireEvent.pointerDown(head, { clientX: 10, clientY: 10 })
  fireEvent.pointerUp(head)
  expect(screen.queryByLabelText(/NPU %/)).not.toBeInTheDocument()
  expect(screen.getByText('NPU 42%')).toBeInTheDocument()
})

test('stays hidden when the service has no hardware feed', async () => {
  stubMetrics({ hardware: null })
  const { container } = render(<HardwareGauge />)
  await new Promise(r => setTimeout(r, 10))
  expect(container).toBeEmptyDOMElement()
})
