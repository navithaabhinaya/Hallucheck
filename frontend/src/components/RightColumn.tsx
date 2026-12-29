import type { Run, Verdict } from '../api'
import { Icon, VerdictIcon } from '../icons'
import { CHECKS, dateTime, isActive, seconds, VERDICTS, verdictWord } from '../labels'

function agentState(run: Run, check: string): { verdict: Verdict | null; text: string } {
  if (isActive(run)) {
    const step = run.trace.find((s) => s.name === check)?.status
    if (step === 'done') return { verdict: null, text: 'Finished' }
    return { verdict: null, text: step === 'pending' ? 'Waiting' : 'Working' }
  }
  const findings = run.findings.filter((f) => f.check === check)
  const error = run.errors.some((e) => e.check === check) || run.status === 'failed'
  if (findings.length === 0) {
    if (error) return { verdict: 'unverified', text: 'Did not finish' }
    return { verdict: null, text: run.findings.some((f) => f.check === 'syntax') ? 'Not run: syntax error' : 'Nothing to check' }
  }
  const counts = VERDICTS.map((v) => [v, findings.filter((f) => f.verdict === v).length] as const).filter(([, n]) => n > 0)
  return { verdict: counts[0][0], text: counts.map(([v, n]) => `${n} ${verdictWord(v, [run.kind]).toLowerCase()}`).join(', ') }
}

export function RightColumn({ runs }: { runs: Run[] }) {
  const latencies = runs.map((r) => r.latency_ms)
  const latency = latencies.includes(null) ? null : Math.max(...(latencies as number[]))
  const models = [...new Set(runs.map((r) => r.model).filter(Boolean))]
  return (
    <aside className="stack right" aria-label="Run summary">
      <section className="panel">
        <h2 className="row"><Icon name="agents" />Agent Results</h2>
        <ul className="list">
          {runs.flatMap((run) => run.checks.map((check) => {
            const { verdict, text } = agentState(run, check)
            return (
              <li key={run.id + check}>
                {verdict ? <VerdictIcon verdict={verdict} /> : isActive(run) && text !== 'Finished' ? <span className="spinner" /> : <Icon name="list" size={24} />}
                <div><h3>{CHECKS[check].name}</h3><p className="muted small">{text}</p></div>
              </li>
            )
          }))}
        </ul>
      </section>
      <section className="panel">
        <h2 className="row"><Icon name="list" />Run Details</h2>
        <dl className="details">
          <div><dt>Model</dt><dd>{models.join(', ') || 'None used'}</dd></div>
          <div><dt>Checks run</dt><dd>{runs.reduce((n, r) => n + r.checks.length, 0)}</dd></div>
          <div><dt>LLM calls</dt><dd>{runs.reduce((n, r) => n + r.llm_calls, 0)}</dd></div>
          <div><dt>Latency</dt><dd>{seconds(latency)}</dd></div>
          <div><dt>Started</dt><dd>{dateTime(runs[0].created_at)}</dd></div>
          {runs.map((r) => <div key={r.id}><dt>Run ID</dt><dd className="mono" title={r.id}>{r.id.slice(0, 12)}</dd></div>)}
        </dl>
      </section>
    </aside>
  )
}
