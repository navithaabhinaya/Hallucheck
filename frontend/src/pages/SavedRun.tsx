import { Results } from '../components/Results'
import { RightColumn } from '../components/RightColumn'
import { KINDS } from '../labels'
import { useRuns } from '../useRuns'

export function SavedRun({ id }: { id: string }) {
  const { runs, error } = useRuns([id])
  return (
    <div className="stack">
      <p><a href="#/history">Back to History</a></p>
      {error && <p className="tinted notice v-fail" role="alert">{error}</p>}
      {runs.length > 0 && (
        <>
          <h1>{KINDS[runs[0].kind]}: {runs[0].title}</h1>
          <div className="run-view"><Results runs={runs} /><RightColumn runs={runs} /></div>
        </>
      )}
    </div>
  )
}
