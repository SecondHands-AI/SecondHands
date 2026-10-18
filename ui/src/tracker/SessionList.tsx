import { useCallback, useEffect, useState } from 'react'
import type { SessionRow } from './types'
import { REPLAY } from '../replay'

interface Props { refreshKey: string | number; highlight: string | null }

/** Stored sessions from `GET /api/sessions`, with export and baseline actions. */
export default function SessionList({ refreshKey, highlight }: Props) {
  const [rows, setRows] = useState<SessionRow[]>([])
  const [error, setError] = useState('')
  const load = useCallback(() => {
    if (REPLAY) { setError('Sessions are not stored in the replay.'); return }
    fetch('/api/sessions').then(async response => {
      if (!response.ok) throw new Error(String(response.status))
      setRows(await response.json() as SessionRow[])
      setError('')
    }).catch(() => setError('Sessions are unavailable; is the Python service running?'))
  }, [])
  useEffect(() => { load() }, [load, refreshKey])
  const markBaseline = (id: string) => fetch(`/api/sessions/${id}/baseline`, { method: 'POST' }).then(load)
  // Junk removal: tick sessions, then confirm on the page (dialogs are not available everywhere).
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [confirming, setConfirming] = useState(false)
  const [message, setMessage] = useState('')
  const toggle = (id: string) => setSelected(current => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next })
  const allSelected = rows.length > 0 && rows.every(row => selected.has(row.id))
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(rows.map(row => row.id)))
  const removeSelected = () => {
    const ids = [...selected]
    fetch('/api/sessions/delete', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ids }) })
      .then(async response => {
        if (!response.ok) throw new Error(String(response.status))
        const result = await response.json() as { deleted: string[] }
        setMessage(`Deleted ${result.deleted.length} session${result.deleted.length === 1 ? '' : 's'}. Their movement traces were moved to traces/deleted on the laptop.`)
        setSelected(new Set()); setConfirming(false); load()
      })
      .catch(() => { setMessage('Could not delete; is the service running?'); setConfirming(false) })
  }
  return <div className="sessions">
    <div className="row"><h3>Stored sessions</h3><div className="actions">
      {!REPLAY && selected.size > 0 && !confirming && <button type="button" className="danger" onClick={() => setConfirming(true)}>Delete selected ({selected.size})</button>}
      <button type="button" onClick={load}>Refresh</button></div></div>
    {confirming && <div className="flag bad" role="alert">Delete {selected.size} session{selected.size === 1 ? '' : 's'}? They disappear from the list, the exports and the analysis. <span className="actions" style={{ marginTop: 8 }}><button type="button" className="danger" onClick={removeSelected}>Yes, delete</button><button type="button" onClick={() => setConfirming(false)}>Cancel</button></span></div>}
    {message && <p className="muted" role="status">{message}</p>}
    {error && <p className="muted">{error}</p>}
    {!error && rows.length === 0 && <p className="muted">No stored sessions yet.</p>}
    {rows.length > 0 && <div className="table-wrap"><table className="reps" aria-label="Stored sessions">
      <thead><tr>{!REPLAY && <th><input type="checkbox" aria-label="Select all sessions" checked={allSelected} onChange={toggleAll} /></th>}<th className="left">Started</th><th className="left">Participant</th><th className="left">Protocol</th><th>Reps</th><th>Total s</th><th title="Stopwatch reference time">Ref s</th><th className="left">Quality</th><th title="System 1 phase model agreement with the rules">Model agrees</th><th className="left">Actions</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id} className={row.id === highlight ? 'highlight' : ''}>
        {!REPLAY && <td><input type="checkbox" aria-label={`Select session ${row.id}`} checked={selected.has(row.id)} onChange={() => toggle(row.id)} /></td>}
        <td className="left">{row.started_at.replace('T', ' ').slice(0, 19)}</td>
        <td className="left">{row.participant_label}</td>
        <td className="left">{row.protocol}{row.is_baseline ? ' · baseline' : ''}</td>
        <td>{row.reps}</td>
        <td>{row.duration_ms == null ? '—' : (row.duration_ms / 1000).toFixed(1)}</td>
        <td>{row.reference_ms == null ? '—' : (row.reference_ms / 1000).toFixed(2)}</td>
        <td className="left">{row.quality ?? '—'}</td>
        <td>{row.classifier_agreement == null ? '—' : `${Math.round(row.classifier_agreement * 100)}%`}</td>
        <td className="left actions">
          <a href={`/api/sessions/${row.id}/export`} download={`${row.id}.json`}>Export JSON</a>
          {!row.is_baseline && <button type="button" onClick={() => markBaseline(row.id)}>Mark as baseline</button>}
        </td>
      </tr>)}</tbody>
    </table></div>}
    <p className="muted">Exports hold reps, timings, flags, thresholds, runtime, the phase model's agreement when it ran, the reference time and trace file name, and the note. No video, no names.</p>
  </div>
}
