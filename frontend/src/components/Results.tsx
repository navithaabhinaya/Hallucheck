import { useRef, useState, type KeyboardEvent } from 'react'
import type { Finding, Run, Verdict } from '../api'
import { fixPrompt, type CodeInput } from '../fixPrompt'
import { Icon, VerdictIcon } from '../icons'
import { CHECKS, isActive, METHODS, seconds, stepName, VERDICTS, verdictWord } from '../labels'
import { EvidenceDrawer } from './EvidenceDrawer'

const count = (findings: Finding[], verdict: Verdict) => findings.filter((f) => f.verdict === verdict).length

/** One view of the runs a check started. Everything shown is derived from the
 *  same findings, so tiles, agents and the list cannot disagree. */
export function combine(runs: Run[]) {
  const findings = runs.flatMap((r) => r.findings)
  findings.sort((a, b) => VERDICTS.indexOf(a.verdict) - VERDICTS.indexOf(b.verdict))
  return {
    findings,
    kinds: runs.map((r) => r.kind),
    errors: runs.flatMap((r) => r.errors),
    notes: runs.flatMap((r) => r.notes),
    active: runs.some(isActive),
    failed: runs.length > 0 && runs.every((r) => r.status === 'failed'),
  }
}

function Banner({ findings }: { findings: Finding[] }) {
  const problems = count(findings, 'fail') + count(findings, 'unsupported')
  const unverified = count(findings, 'unverified')
  const unverifiedText = `${unverified} ${unverified === 1 ? 'result' : 'results'} could not be verified.`
  let verdict: Verdict = 'pass', title = 'No problems found in the checks that ran', text = unverifiedText
  if (findings.length === 0) {
    verdict = 'unverified'
    title = 'Nothing was checked'
    text = 'The input contains nothing these checks can look at.'
  } else if (problems) {
    verdict = 'fail'
    title = 'Issues found'
    text = `${problems} of ${findings.length} results ${problems === 1 ? 'needs' : 'need'} your attention.`
      + (unverified ? ` ${unverifiedText}` : '')
  } else if (unverified) {
    verdict = 'unverified'
    title = 'Needs review'
  }
  return (
    <section className={`tinted banner v-${verdict}`} role="status">
      <VerdictIcon verdict={verdict} size={36} />
      <div><h2>{title}</h2><p>{text}</p></div>
    </section>
  )
}

function FindingCard({ finding, word, onEvidence }: { finding: Finding; word: string; onEvidence: () => void }) {
  return (
    <li className={`tinted finding v-${finding.verdict}`}>
      <VerdictIcon verdict={finding.verdict} />
      <div>
        <h3>{CHECKS[finding.check]?.name ?? finding.check}</h3>
        <p className={finding.check === 'claims' || finding.check === 'citations' ? '' : 'mono'}>{finding.target}</p>
        <p className="muted small">{finding.reason}</p>
      </div>
      <div className="side">
        <span className="badge">{word}</span>
        <span className="muted small">{METHODS[finding.method]}</span>
        {(finding.evidence || finding.location.line) && (
          <button className="button compact" onClick={onEvidence}>View evidence<span className="sr-only"> for {finding.target}</span><Icon name="arrow" size={16} /></button>
        )}
      </div>
    </li>
  )
}

function Trace({ runs }: { runs: Run[] }) {
  return (
    <div className="panel table-wrap">
      <table>
        <caption className="sr-only">Steps of this run</caption>
        <thead><tr><th>Step</th><th>Status</th><th className="num">Duration</th><th className="num">LLM calls</th></tr></thead>
        <tbody>
          {runs.flatMap((run) => run.trace.map((step) => (
            <tr key={run.id + step.name}>
              <td>{stepName(step.name)}{step.error && <div className="muted small">{step.error}</div>}</td>
              <td><StepStatus status={step.status} /></td>
              <td className="num">{seconds(step.duration_ms)}</td>
              <td className="num">{step.llm_calls}</td>
            </tr>
          )))}
        </tbody>
      </table>
    </div>
  )
}

export function StepStatus({ status }: { status: Run['trace'][number]['status'] }) {
  const [verdict, word] = {
    pending: ['none', 'Waiting'], running: ['none', 'Running'], done: ['pass', 'Done'],
    error: ['fail', 'Error'], skipped: ['none', 'Skipped'],
  }[status]
  return (
    <span className={`row v-text v-${verdict}`}>
      {status === 'running' && <span className="spinner" />}
      {status === 'done' && <VerdictIcon verdict="pass" size={18} />}
      {status === 'error' && <VerdictIcon verdict="fail" size={18} />}
      {word}
    </span>
  )
}

function Progress({ runs }: { runs: Run[] }) {
  return (
    <section className="panel" aria-live="polite">
      <h2>Checking…</h2>
      <ul className="list">
        {runs.flatMap((run) => run.trace.length
          ? run.trace.map((s) => <li key={run.id + s.name}><span style={{ flex: 1 }}>{stepName(s.name)}</span><StepStatus status={s.status} /></li>)
          : [<li key={run.id}><span className="spinner" />Waiting to start</li>])}
      </ul>
    </section>
  )
}

function download(runs: Run[]) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(runs.length === 1 ? runs[0] : runs, null, 2)], { type: 'application/json' }))
  const link = Object.assign(document.createElement('a'), { href: url, download: `hallucheck-${runs[0].id.slice(0, 8)}.json` })
  link.click()
  URL.revokeObjectURL(url)
}

function CopyFixPrompt({ prompt }: { prompt: string }) {
  const [message, setMessage] = useState('')
  const copy = () => navigator.clipboard.writeText(prompt)
    .then(() => setMessage('Copied'), () => setMessage('The browser did not allow copying'))
  return (
    <>
      <span role="status" className="muted small">{message}</span>
      <button className="button compact" onClick={copy}><Icon name="copy" size={16} />Copy fix prompt</button>
    </>
  )
}

export function Results({ runs, input, onRetry }: { runs: Run[]; input?: CodeInput; onRetry?: () => void }) {
  const [tab, setTab] = useState<'results' | 'trace'>('results')
  const [filter, setFilter] = useState<Verdict | null>(null)
  const [open, setOpen] = useState<Finding | null>(null)
  const tabs = useRef<HTMLDivElement>(null)
  const { findings, kinds, errors, notes, active, failed } = combine(runs)
  const prompt = fixPrompt(runs, input)
  const shown = filter ? findings.filter((f) => f.verdict === filter) : findings

  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    const next = tab === 'results' ? 'trace' : 'results'
    setTab(next)
    tabs.current?.querySelector<HTMLButtonElement>(`#tab-${next}`)?.focus()
  }

  const retry = onRetry && <button className="button compact" onClick={onRetry}><Icon name="retry" size={16} />Retry</button>

  return (
    <div className="stack">
      <div className="tabs" role="tablist" aria-label="Run" ref={tabs} onKeyDown={onKey}>
        {([['results', 'Results', 'shield'], ['trace', 'Agent Trace', 'route']] as const).map(([id, name, icon]) => (
          <button key={id} id={`tab-${id}`} role="tab" aria-selected={tab === id} aria-controls="run-panel"
            tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}><Icon name={icon} />{name}</button>
        ))}
      </div>
      <div id="run-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="stack">
        {tab === 'trace' ? <Trace runs={runs} /> : active ? <Progress runs={runs} /> : failed ? (
          <section className="tinted banner v-fail" role="alert">
            <VerdictIcon verdict="fail" size={36} />
            <div className="stack">
              <div><h2>The check could not be completed</h2>{errors.map((e, i) => <p key={i}>{e.message}</p>)}</div>
              <div>{retry}</div>
            </div>
          </section>
        ) : (
          <>
            {errors.length > 0 && (
              <section className="tinted notice v-unsupported" role="alert">
                <div>
                  <strong className="v-text">Some checks did not finish</strong>
                  {errors.map((e, i) => <p key={i} className="small">{stepName(e.check)}: {e.message}</p>)}
                </div>
                {retry}
              </section>
            )}
            <Banner findings={findings} />
            <div className="tiles">
              <button className="tinted tile v-none" aria-pressed={filter === null} onClick={() => setFilter(null)}>
                <span>All results</span><strong>{findings.length}</strong>
              </button>
              {VERDICTS.map((v) => (
                <button key={v} className={`tinted tile v-${v}`} aria-pressed={filter === v} onClick={() => setFilter(filter === v ? null : v)}>
                  <span><VerdictIcon verdict={v} size={16} />{verdictWord(v, kinds)}</span><strong>{count(findings, v)}</strong>
                </button>
              ))}
            </div>
            <section className="panel stack">
              <div className="actions">
                <h2>{filter ? `${verdictWord(filter, kinds)} (${shown.length})` : `Findings (${shown.length})`}</h2>
                <div className="row wrap">
                  {prompt && <CopyFixPrompt prompt={prompt} />}
                  <button className="button compact" onClick={() => download(runs)}><Icon name="download" size={16} />Export JSON</button>
                </div>
              </div>
              {shown.length > 0 ? (
                <ul className="findings">
                  {shown.map((f, i) => <FindingCard key={i} finding={f} word={verdictWord(f.verdict, kinds)} onEvidence={() => setOpen(f)} />)}
                </ul>
              ) : <p className="muted">{filter ? 'No findings with this verdict.' : 'No findings.'}</p>}
              {notes.map((n, i) => <p key={i} className="muted small">{n}</p>)}
            </section>
          </>
        )}
      </div>
      <EvidenceDrawer finding={open} code={input?.code} word={open ? verdictWord(open.verdict, kinds) : ''} onClose={() => setOpen(null)} />
    </div>
  )
}
