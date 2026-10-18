import { useEffect, useState } from 'react'

const LABELS: Record<string, string> = {
  seated_drop: 'Seated: leg drop below (fraction of range)',
  standing_drop: 'Standing: leg drop above (fraction of range)',
  hysteresis: 'Hysteresis (fraction of range)',
  max_rise_velocity: 'Stand confirmed when rise slower than (range/s)',
  min_phase_ms: 'Minimum phase duration (ms)',
  gap_review_ms: 'Tracking gap that marks review (ms)',
  rise_s: 'Flag rise slower than (s)',
  lean_deg: 'Flag trunk lean above (°)',
  min_core_confidence: 'Minimum core joint confidence',
  down_deg: 'Bottom: knee below (°)',
  up_deg: 'Standing: knee above (°)',
  hysteresis_deg: 'Hysteresis (°)',
  descent_s: 'Flag descent slower than (s)',
}

interface Props {
  thresholds: Record<string, number> | null
  running: boolean
  onApply: (thresholds: Record<string, number>) => void
}

/**
 * Edits the counter thresholds. While a session runs, applying sends `set_thresholds`,
 * which restarts the attempt; before a session, the values go with the next `start`.
 */
export default function ThresholdEditor({ thresholds, running, onApply }: Props) {
  const [draft, setDraft] = useState<Record<string, string>>({})
  useEffect(() => {
    setDraft(Object.fromEntries(Object.entries(thresholds ?? {}).map(([key, value]) => [key, String(value)])))
  }, [thresholds])
  if (!thresholds) return <p className="muted">Thresholds appear once a protocol is loaded.</p>
  const dirty = Object.entries(draft).some(([key, value]) => Number(value) !== thresholds[key])
  return <form className="thresholds" onSubmit={event => {
    event.preventDefault()
    const values: Record<string, number> = {}
    for (const [key, value] of Object.entries(draft)) {
      const number = Number(value)
      if (Number.isFinite(number)) values[key] = number
    }
    onApply(values)
  }}>
    <div className="fields2">
      {Object.keys(thresholds).map(key => <label key={key}>{LABELS[key] ?? key}
        <input type="number" step="any" value={draft[key] ?? ''} onChange={event => setDraft({ ...draft, [key]: event.target.value })} />
      </label>)}
    </div>
    <div className="row">
      <button type="submit" className="primary" disabled={!dirty}>{running ? 'Apply and restart attempt' : 'Use for next session'}</button>
      <span className="muted">{running ? 'Applying discards the reps counted so far.' : 'The Home view never shows these numbers; it turns them into one instruction.'}</span>
    </div>
  </form>
}
