import type { RepRow } from './messages'

const ms = (value: number | null) => (value == null ? '—' : `${Math.round(value)}`)

/** Per-rep timings from the service's `stand` and `rep_event` messages; nothing is recomputed. */
export default function RepTable({ rows }: { rows: RepRow[] }) {
  return <div className="table-wrap"><table className="reps" aria-label="Per-rep detail">
    <thead><tr>
      <th>#</th><th>Sit→stand ms</th><th>Stand→sit ms</th><th>Cycle ms</th><th>Lean °</th><th>Depth</th><th>Quality</th><th className="left">Flags</th>
    </tr></thead>
    <tbody>
      {rows.length === 0 && <tr><td colSpan={8} className="muted left">No reps yet.</td></tr>}
      {rows.map(row => <tr key={row.rep} data-quality={row.quality ?? 'pending'}>
        <td>{row.rep}</td>
        <td>{ms(row.sitToStandMs)}</td>
        <td>{ms(row.standToSitMs)}</td>
        <td>{ms(row.durationMs)}</td>
        <td>{row.leanPeakDeg == null ? '—' : Math.round(row.leanPeakDeg)}</td>
        <td>{row.depthScore == null ? '—' : row.depthScore.toFixed(2)}</td>
        <td>{row.quality ?? 'pending'}</td>
        <td className="left">{row.flags.length ? row.flags.join(', ') : 'clean'}</td>
      </tr>)}
    </tbody>
  </table></div>
}
