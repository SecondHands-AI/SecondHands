import { classifierView, type TrackerState } from './messages'

/**
 * "Phase model (System 1)": the phase classifier's current label with its confidence, how
 * often it agrees with the rules, and where it runs. Display only; the rules count.
 */
export default function ClassifierPanel({ state }: { state: Pick<TrackerState, 'classifier' | 'summary'> }) {
  const view = classifierView(state)
  if (!view) return null
  return <div className="classifier" aria-label="Phase model (System 1)">
    <h3>Phase model (System 1)</h3>
    <div className="row">
      <span className="classifier-label">
        <b>{view.label ? view.label.replace('_', ' ') : '—'}</b>
        {view.confidencePct != null && <span className="muted"> {view.confidencePct}%</span>}
      </span>
      <span className="muted">{view.agreementPct == null ? 'agreement pending' : `agrees with rules ${view.agreementPct}%`}</span>
      <span className="runtime">
        <span className="pill" title={view.runtime}>{view.device}</span>
        <span className="pill plain">{view.ms == null ? '— ms' : `${view.ms.toFixed(2)} ms`}</span>
      </span>
    </div>
  </div>
}
