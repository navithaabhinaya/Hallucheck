import { useCallback, useEffect, useState } from 'react'
import { api, type RunSummary } from '../api'
import { Icon, VerdictIcon } from '../icons'
import { dateTime, KINDS, VERDICTS, verdictWord } from '../labels'

const STATUS = { queued: 'Queued', running: 'Running', done: 'Done', partial: 'Partial', failed: 'Failed' }

export function History() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => { api.runs().then(setRuns, (e) => setError(e.message)) }, [])
  useEffect(load, [load])

  async function remove(id: string) {
    setError(null)
    try {
      await api.deleteRun(id)
    } catch (e) {
      setError((e as Error).message)
    }
    load()
  }

  return (
    <div className="stack page">
      <div><h1>History</h1><p className="muted">Past runs, stored on this computer.</p></div>
      {error && <p className="tinted notice v-fail" role="alert">{error}</p>}
      {runs?.length === 0 && <section className="panel empty"><p>No runs yet.</p><a className="button" href="#/verify">Check something</a></section>}
      {runs && runs.length > 0 && (
        <div className="panel table-wrap">
          <table>
            <caption className="sr-only">Past runs</caption>
            <thead><tr><th>Input</th><th>Kind</th><th>Started</th><th>Status</th><th>Results</th><th><span className="sr-only">Delete</span></th></tr></thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td><a href={`#/run/${r.id}`}>{r.title}</a></td>
                  <td>{KINDS[r.kind]}</td>
                  <td>{dateTime(r.created_at)}</td>
                  <td>{STATUS[r.status]}</td>
                  <td><span className="row">
                    {VERDICTS.filter((v) => r.counts[v]).map((v) => (
                      <span key={v} className="row" title={verdictWord(v, [r.kind])}><VerdictIcon verdict={v} size={16} />{r.counts[v]}<span className="sr-only">{verdictWord(v, [r.kind])}</span></span>
                    ))}
                  </span></td>
                  <td><button className="button compact" onClick={() => remove(r.id)}><Icon name="trash" size={16} />Delete<span className="sr-only"> {r.title}</span></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
