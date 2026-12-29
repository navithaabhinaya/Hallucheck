import { useRef, useState, type FormEvent } from 'react'
import { api, type CodeCheck, type Health } from '../api'
import { Results } from '../components/Results'
import { RightColumn } from '../components/RightColumn'
import { CODE_EXAMPLE, DOCUMENT_EXAMPLE } from '../examples'
import type { CodeInput } from '../fixPrompt'
import { Icon, VerdictIcon } from '../icons'
import { CHECKS } from '../labels'
import { useRuns } from '../useRuns'

type Mode = 'code' | 'document'
const MODE_CHECKS: Record<Mode, string[]> = {
  code: ['fabricated_api', 'scope_creep', 'spec_deviation'],
  document: ['claims', 'citations'],
}
const EMPTY = { spec: '', code: '', testCases: '', text: '', sourceText: '' }

function parseTestCases(text: string): unknown[] {
  if (!text.trim()) return []
  let cases: unknown
  try {
    cases = JSON.parse(text)
  } catch (e) {
    throw new Error(`The test cases are not valid JSON: ${(e as Error).message}`)
  }
  if (!Array.isArray(cases)) throw new Error('The test cases must be a JSON list: [ {...}, {...} ]')
  return cases
}

export function Verify({ health }: { health: Health | null }) {
  const [mode, setMode] = useState<Mode>('code')
  const [input, setInput] = useState(EMPTY)
  const [paste, setPaste] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [off, setOff] = useState<string[]>([])
  const [ids, setIds] = useState<string[]>([])
  const [submitted, setSubmitted] = useState<{ input?: CodeInput; retry: () => void }>({ retry: () => {} })
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const polled = useRuns(ids)

  const checks = MODE_CHECKS[mode].filter((c) => !off.includes(c))
  const filled = mode === 'code' ? input.spec.trim() && input.code.trim() : input.text.trim()
  const problem = error ?? polled.error
  const set = (key: keyof typeof EMPTY) => (e: { target: { value: string } }) => setInput((i) => ({ ...i, [key]: e.target.value }))

  /** The file input is uncontrolled, so its shown name is kept in step by hand. */
  function chooseFile(next: File | null) {
    setFile(next)
    if (!fileInput.current) return
    const transfer = new DataTransfer()
    if (next) transfer.items.add(next)
    fileInput.current.files = transfer.files
  }

  function start() {
    // A retry repeats exactly what was submitted, even if the form has changed.
    const source = paste ? (input.sourceText.trim() ? input.sourceText : null) : file
    const job = { mode, input, source, checks: MODE_CHECKS[mode].filter((c) => !off.includes(c)) }
    const run = async () => {
      setError(null)
      setSending(true)
      try {
        const requests = job.mode === 'code'
          ? [api.checkCode({ spec: job.input.spec, code: job.input.code, test_cases: parseTestCases(job.input.testCases), checks: job.checks as CodeCheck[] })]
          : job.checks.map((c) => (c === 'claims' ? api.checkClaims(job.input.text, job.source) : api.checkCitations(job.input.text)))
        const created = await Promise.all(requests)
        setSubmitted({ input: job.mode === 'code' ? { spec: job.input.spec, code: job.input.code } : undefined, retry: run })
        setIds(created.map((r) => r.run_id))
      } catch (e) {
        setError((e as Error).message)
        setIds([])
      } finally {
        setSending(false)
      }
    }
    run()
  }

  function clear() {
    setInput(EMPTY)
    chooseFile(null)
    setIds([])
    setError(null)
  }

  function loadExample() {
    if (mode === 'code') setInput((i) => ({ ...i, ...CODE_EXAMPLE }))
    else {
      setInput((i) => ({ ...i, text: DOCUMENT_EXAMPLE.text, ...(paste && { sourceText: DOCUMENT_EXAMPLE.sourceText }) }))
      if (!paste) chooseFile(DOCUMENT_EXAMPLE.source())
    }
  }

  const goesTo = health?.llm.sends_text_to
  const privacy = !health ? null
    : goesTo ? `${mode === 'code' ? 'Your spec and code are' : 'The document text and claims are'} sent to ${goesTo} (${health.llm.model}).`
      + (mode === 'document' ? ' Reference details are looked up at Crossref, arXiv and the cited web pages.' : '')
      : `The model runs on this computer${mode === 'document' ? '; only reference details leave it, to Crossref, arXiv and the cited web pages' : ''}.`

  return (
    <div className="verify">
      <form className="panel stack" onSubmit={(e: FormEvent) => { e.preventDefault(); start() }} aria-label="Input">
        <div>
          <h1>Verify AI output</h1>
          <p className="muted">{mode === 'code' ? 'Check generated Python code against its spec.' : 'Check AI-written text against a source, and its references.'}</p>
        </div>
        <fieldset className="segmented">
          <legend className="sr-only">What to check</legend>
          {([['code', 'Code', 'code'], ['document', 'Document', 'document']] as const).map(([value, name, icon]) => (
            <label key={value}>
              <input className="sr-only" type="radio" name="mode" checked={mode === value} onChange={() => { setMode(value); setError(null) }} />
              <Icon name={icon} />{name}
            </label>
          ))}
        </fieldset>

        {/* Both forms stay mounted, so switching modes loses nothing. */}
        <div className="stack" hidden={mode !== 'code'}>
          <div className="field">
            <label htmlFor="spec">Spec <span className="required" aria-hidden="true">*</span></label>
            <textarea id="spec" value={input.spec} onChange={set('spec')} required={mode === 'code'} rows={2} placeholder="What was the code supposed to do?" />
          </div>
          <div className="field">
            <label htmlFor="code">Python code <span className="required" aria-hidden="true">*</span></label>
            <textarea id="code" className="code" value={input.code} onChange={set('code')} required={mode === 'code'} rows={8} spellCheck={false} placeholder="Paste the generated code" />
          </div>
          <div className="field">
            <label htmlFor="tests">Test cases (optional, JSON)</label>
            <textarea id="tests" className="code" value={input.testCases} onChange={set('testCases')} rows={2} spellCheck={false} aria-describedby="tests-help"
              placeholder='[{"function_name": "add", "args": [1, 2], "expected_output": 3}]' />
            <p id="tests-help" className="muted small">
              {health && !health.sandbox.ready ? `Tests will not be run. ${health.sandbox.detail}.` : 'Run in an isolated sandbox. More reliable than an AI judgment.'}
            </p>
          </div>
        </div>
        <div className="stack" hidden={mode !== 'document'}>
          <fieldset className="segmented">
            <legend className="sr-only">How to add the source</legend>
            {([[false, 'Upload file'], [true, 'Paste text']] as const).map(([value, name]) => (
              <label key={name}>
                <input className="sr-only" type="radio" name="source-kind" checked={paste === value} onChange={() => setPaste(value)} />{name}
              </label>
            ))}
          </fieldset>
          <div className="field" hidden={!paste}>
            <label htmlFor="source-text">Source text</label>
            <textarea id="source-text" value={input.sourceText} onChange={set('sourceText')} rows={6} placeholder="Paste the source the text was written from" aria-describedby="source-text-help" />
            <p id="source-text-help" className="muted small">Left blank, every claim is “Unverified”. Evidence is shown with line numbers.</p>
          </div>
          <div className="field" hidden={paste}>
            <label htmlFor="source">Source document (PDF, DOCX, TXT or MD)</label>
            <input id="source" ref={fileInput} type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-describedby="source-help" />
            <p id="source-help" className="muted small">Without a source, every claim is “Unverified”. The file is deleted once its text is read.</p>
          </div>
          <div className="field">
            <label htmlFor="text">AI-written text <span className="required" aria-hidden="true">*</span></label>
            <textarea id="text" value={input.text} onChange={set('text')} required={mode === 'document'} rows={11} placeholder="Paste the text to check, with its references" />
          </div>
        </div>

        <fieldset className="inset">
          <legend className="sr-only">Checks to run</legend>
          {MODE_CHECKS[mode].map((c) => (
            <label key={c} className="check">
              <input type="checkbox" checked={!off.includes(c)} onChange={() => setOff((o) => (o.includes(c) ? o.filter((x) => x !== c) : [...o, c]))} />
              <span>{CHECKS[c].name}<span className="muted small"> · {CHECKS[c].about}</span></span>
            </label>
          ))}
        </fieldset>
        {privacy && <p className="muted small">{privacy}</p>}
        <div className="actions">
          <button type="button" className="button" onClick={clear}><Icon name="trash" />Clear</button>
          <button type="submit" className="button primary" disabled={!filled || checks.length === 0 || sending || (ids.length > 0 && polled.runs.some((r) => r.latency_ms === null) && !problem)}>
            <Icon name="play" />Verify
          </button>
        </div>
      </form>

      {problem ? (
        <section className="tinted banner v-fail" role="alert">
          <VerdictIcon verdict="fail" size={36} />
          <div><h2>The check could not start</h2><p>{problem}</p><p className="muted small">Your input is still in the form.</p></div>
        </section>
      ) : polled.runs.length > 0 ? (
        <Results key={ids.join()} runs={polled.runs} input={submitted.input} onRetry={submitted.retry} />
      ) : ids.length > 0 || sending ? (
        <section className="panel row" role="status"><span className="spinner" />Starting…</section>
      ) : (
        <section className="panel empty">
          <Icon name="shield" size={40} />
          <p>{mode === 'code' ? 'Paste a spec and the code written for it, and see what does not hold up.' : 'Add a source and the text written from it, and see what does not hold up.'}</p>
          <button className="button" onClick={loadExample}>Load example</button>
        </section>
      )}
      {!problem && polled.runs.length > 0 && <RightColumn runs={polled.runs} />}
    </div>
  )
}
