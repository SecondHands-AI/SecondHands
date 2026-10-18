// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import OpsApp from './OpsApp'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const metrics = {
  time: '2026-10-18T09:00:00Z', uptime_s: 600, started_at: '2026-10-18T08:50:00Z', busy: true,
  live: { session_id: 's-1', protocol: '5xsts', participant_label: 'P-A', elapsed_s: 4.2, fps: 21.3, person_visible: 0.97, frames: 90, trace: true, hands_free: true },
  last_session: null, counters: { sessions_started: 3, sessions_stored: 2, sessions_rejected_busy: 1 },
  inference_ms: { samples: 90, p50: 1.6, p95: 2.1, p99: 2.4, recent: [1.5, 1.6, 1.7] },
  frame_interval_ms: { samples: 89, p50: 47, p95: 60, fps_median: 21.3 }, resources: null,
  hardware: { connected: true, latest: { t: 1, cpu: 31, mem: 40, gpu: 2, npu: 44 }, npu_recent: [10, 44], gpu_recent: [1, 2], npu_peak: 44 },
}
const analysis = {
  sessions: 2, participants: 1, flags: { shallow: 1 }, per_day: {}, per_hour: { '2026-10-18T09': 2 },
  by_participant: [{ participant_label: 'P-A', sessions: 2, protocols: ['5xsts'] }],
  completeness: { with_trace: 2, with_reference: 1, with_note: 0 },
  agreement_overall: { n: 1, bias_ms: 120, sd_ms: 0, loa_low_ms: 120, loa_high_ms: 120, mae_ms: 120, within_500ms: 1 },
  pairs: [{ session_id: 's-1', protocol: '5xsts', participant_label: 'P-A', app_ms: 9120, reference_ms: 9000, difference_ms: 120 }],
  protocols: [{ protocol: '5xsts', sessions: 2, participants: 1, quality: { pass: 2 }, pass_rate: 1, reps_median: 5, total_s: { min: 9, q1: 9, median: 9.1, q3: 9.2, max: 9.3 }, inference_ms_median: 1.6, classifier_agreement_median: null, with_trace: 2, with_reference: 1, agreement: { n: 1, bias_ms: 120 } }],
  note: 'Descriptive statistics on collected sessions; not a clinical validation.',
}
const logs = { events: [{ id: 2, time: '2026-10-18T09:00:01Z', level: 'warning', kind: 'camera_busy', message: 'Camera busy: another session is running.', session_id: null, details: { status: 409 } }], kinds: { camera_busy: 1 } }

function stub() {
  vi.stubGlobal('fetch', (url: string) => Promise.resolve({
    ok: true,
    json: () => Promise.resolve(url.startsWith('/api/metrics') ? metrics : url.startsWith('/api/analysis') ? analysis : logs),
  }))
}

test('the dashboard shows the live session, the analysis and the log', async () => {
  stub()
  render(<OpsApp />)
  expect(await screen.findByText('Session running')).toBeInTheDocument()
  expect(screen.getAllByText('21.3 fps').length).toBeGreaterThan(0)
  expect(screen.getByText('44%')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('tab', { name: 'Analysis' }))
  expect(await screen.findByText('2 sessions · 1 participants')).toBeInTheDocument()
  expect(screen.getByText('0.12 s')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/analysis/sessions.csv')
  fireEvent.click(screen.getByRole('tab', { name: 'Logs' }))
  expect(await screen.findByText('Camera busy: another session is running.')).toBeInTheDocument()
})
