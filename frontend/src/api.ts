declare const __API_URL__: string

export type Verdict = 'fail' | 'unsupported' | 'unverified' | 'pass'
export type RunKind = 'code' | 'claims' | 'citations'
export type RunStatus = 'queued' | 'running' | 'done' | 'partial' | 'failed'
export type CodeCheck = 'fabricated_api' | 'scope_creep' | 'spec_deviation'

export interface Finding {
  check: string
  target: string
  verdict: Verdict
  severity: 'none' | 'low' | 'medium' | 'high'
  reason: string
  evidence: string
  location: { line: number | null; page: number | null; start: number | null; end: number | null }
  method: 'deterministic' | 'test_execution' | 'llm_judge'
}

export interface Step {
  name: string
  status: 'pending' | 'running' | 'done' | 'error' | 'skipped'
  started_at: string | null
  duration_ms: number | null
  llm_calls: number
  error: string | null
}

export interface RunSummary {
  id: string
  kind: RunKind
  status: RunStatus
  created_at: string
  title: string
  counts: Record<Verdict, number>
}

export interface Run extends RunSummary {
  findings: Finding[]
  errors: { check: string; message: string }[]
  notes: string[]
  checks: string[]
  model: string | null
  llm_calls: number
  latency_ms: number | null
  trace: Step[]
}

export interface Health {
  llm: { provider: string; model: string; sends_text_to: string | null; ready: boolean; detail: string }
  sandbox: { ready: boolean; engine: string | null; detail: string }
  cache_entries: number
}

export interface Scores {
  total: number
  accuracy: number
  precision: number | null
  recall: number | null
  f1: number | null
}

export interface CheckEvaluation extends Scores {
  title: string
  cases: number
  splits: { dev: Scores; held_out: Scores }
  positive: string[]
  model: string | null
  methods?: { test_execution: number; llm_judge: number; parser: number } | null
  date: string
  wrong_dev: { case: string; item: string; expected: string; actual: string }[]
  wrong_held_out_count: number
}

export interface Benchmark extends Partial<Scores> {
  dataset?: string
  dataset_size?: number
  sample_size?: number
  claims?: number
  responses?: number
  model?: string
  date: string
  ci95?: Record<'accuracy' | 'precision' | 'recall' | 'f1', [number, number] | null>
  samples_total?: number
  samples_using_a_library?: number
  samples_flagged?: number
}

export interface Evaluations {
  checks: Record<string, CheckEvaluation>
  benchmarks: Record<string, Benchmark>
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(__API_URL__ + path, init)
  } catch {
    throw new Error('The HalluCheck API is not answering. Start it with ./start.sh, then try again.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `The API answered with an error (HTTP ${response.status}).`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  checkCode: (body: { spec: string; code: string; test_cases: unknown[]; checks: CodeCheck[] }) =>
    request<{ run_id: string }>('/checks/code', json(body)),
  checkClaims: (text: string, source: File | string | null) => {
    const form = new FormData()
    form.set('text', text)
    // Pasted text travels as a file part too, because form fields have a much lower size limit.
    if (typeof source === 'string') {
      form.set('source', new File([source], 'pasted.txt', { type: 'text/plain' }))
      form.set('source_pasted', 'true')
    } else if (source) form.set('source', source)
    return request<{ run_id: string }>('/checks/claims', { method: 'POST', body: form })
  },
  checkCitations: (text: string) => request<{ run_id: string }>('/checks/citations', json({ text })),
  run: (id: string) => request<Run>(`/runs/${encodeURIComponent(id)}`),
  runs: () => request<RunSummary[]>('/runs'),
  deleteRun: (id: string) => request<void>(`/runs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  evaluations: () => request<Evaluations>('/evaluations/latest'),
  health: () => request<Health>('/health'),
  clearCache: () => request<{ deleted: number }>('/cache', { method: 'DELETE' }),
}
