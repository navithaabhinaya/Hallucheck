import { useEffect, useState } from 'react'
import { api, type Benchmark, type CheckEvaluation, type Evaluations as Data, type Scores } from '../api'
import { percent } from '../labels'

const BENCHMARKS: Record<string, string> = {
  code: 'Spec deviation, judged by the model without running tests',
  claims: 'Claims, on RAGTruth',
  false_alarms: 'Fabricated APIs, false alarms on correct code',
}

const interval = (b: Benchmark, key: 'accuracy' | 'precision' | 'recall' | 'f1') => {
  const range = b.ci95?.[key]
  return range ? <div className="muted small">{percent(range[0])} to {percent(range[1])}</div> : null
}

function ScoreRow({ name, scores }: { name: string; scores: Scores }) {
  return (
    <tr>
      <th scope="row">{name}</th><td className="num">{scores.total}</td><td className="num">{percent(scores.accuracy)}</td>
      <td className="num">{percent(scores.precision)}</td><td className="num">{percent(scores.recall)}</td><td className="num">{percent(scores.f1)}</td>
    </tr>
  )
}

const judgedBy = ({ model, methods }: CheckEvaluation) =>
  !model ? 'no model, lookups only'
    : methods ? `${methods.test_execution} verdicts by test runs, ${methods.llm_judge} by ${model}, ${methods.parser} by the parser (syntax error)` : `judged by ${model}`

function CheckCard({ check }: { check: CheckEvaluation }) {
  return (
    <section className="panel stack">
      <div>
        <h2>{check.title}</h2>
        <p className="muted small">{check.cases} cases, {check.total} labels · {judgedBy(check)} · measured {check.date}</p>
      </div>
      <div className="table-wrap">
        <table>
          <caption className="sr-only">{check.title} scores</caption>
          <thead><tr><th>Cases</th><th className="num">Labels</th><th className="num">Accuracy</th><th className="num">Precision</th><th className="num">Recall</th><th className="num">F1</th></tr></thead>
          <tbody><ScoreRow name="Held out" scores={check.splits.held_out} /><ScoreRow name="Development" scores={check.splits.dev} /></tbody>
        </table>
      </div>
      {check.wrong_dev.length > 0 && (
        <details>
          <summary>{check.wrong_dev.length} wrong development {check.wrong_dev.length === 1 ? 'case' : 'cases'}</summary>
          <ul className="list">
            {check.wrong_dev.map((w, i) => (
              <li key={i}><div><span className="mono">{w.case}</span><p>{w.item}</p><p className="muted small">Expected {w.expected.replace('_', ' ')}, got {w.actual.replace('_', ' ')}</p></div></li>
            ))}
          </ul>
        </details>
      )}
      {check.wrong_held_out_count > 0 && <p className="muted small">{check.wrong_held_out_count} held-out labels were wrong. They are not listed, so that nobody tunes the checks on them.</p>}
    </section>
  )
}

function BenchmarkCard({ id, benchmark: b }: { id: string; benchmark: Benchmark }) {
  const sample = b.samples_total !== undefined
    ? `${b.samples_total} correct samples, ${b.samples_using_a_library} of which use a library`
    : b.claims !== undefined ? `${b.claims} claims from ${b.responses} of ${b.dataset_size} responses` : `${b.sample_size} of ${b.dataset_size} samples`
  return (
    <section className="panel stack">
      <div>
        <h2>{BENCHMARKS[id] ?? id}</h2>
        <p className="muted small">{sample} · {b.model ?? 'no model, lookups only'} · measured {b.date}</p>
      </div>
      {b.samples_flagged !== undefined
        ? <p>{b.samples_flagged} samples were wrongly flagged as using a fabricated API.</p>
        : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Scores with 95% confidence intervals</caption>
              <thead><tr><th className="num">Accuracy</th><th className="num">Precision</th><th className="num">Recall</th><th className="num">F1</th></tr></thead>
              <tbody><tr>
                {(['accuracy', 'precision', 'recall', 'f1'] as const).map((k) => <td key={k} className="num">{percent(b[k])}{interval(b, k)}</td>)}
              </tr></tbody>
            </table>
            <p className="muted small">Ranges are 95% confidence intervals.</p>
          </div>
        )}
    </section>
  )
}

export function Evaluations() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.evaluations().then(setData, (e) => setError(e.message)) }, [])
  const checks = Object.entries(data?.checks ?? {})
  const benchmarks = Object.entries(data?.benchmarks ?? {})

  return (
    <div className="stack page">
      <div>
        <h1>Evaluations</h1>
        <p className="muted">How often the checks are right, measured on labelled data. These numbers say nothing about any single run.</p>
      </div>
      {error && <p className="tinted notice v-fail" role="alert">{error}</p>}
      {data && checks.length + benchmarks.length === 0 && <section className="panel empty"><p>No evaluation has been saved yet. Run <code>python -m eval.scorer --save</code>.</p></section>}
      {benchmarks.length > 0 && <h2>Public datasets</h2>}
      {benchmarks.map(([id, b]) => <BenchmarkCard key={id} id={id} benchmark={b} />)}
      {checks.length > 0 && <h2>Our own labelled cases</h2>}
      {checks.map(([id, c]) => <CheckCard key={id} check={c} />)}
      <p className="muted">Scores logged with <code>--mlflow</code> are in <a href="http://127.0.0.1:5000" target="_blank" rel="noreferrer">local MLflow</a>, after starting it with <code>mlflow ui</code>.</p>
    </div>
  )
}
