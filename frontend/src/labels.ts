import type { Finding, Run, RunKind, Verdict } from './api'

export const VERDICTS: Verdict[] = ['fail', 'unsupported', 'unverified', 'pass']

/** Code checks pass or fail; claims are supported or contradicted. */
export function verdictWord(verdict: Verdict, kinds: RunKind[]): string {
  const documents = !kinds.includes('code')
  return {
    pass: documents ? 'Supported' : 'Pass',
    fail: documents ? 'Contradicted' : 'Fail',
    unsupported: 'Unsupported',
    unverified: 'Unverified',
  }[verdict]
}

export const CHECKS: Record<string, { name: string; about: string }> = {
  fabricated_api: { name: 'Fabricated APIs', about: 'Do the imports and library calls exist?' },
  scope_creep: { name: 'Scope', about: 'Is there anything the spec did not ask for?' },
  spec_deviation: { name: 'Spec deviation', about: 'Does the code do what the spec says?' },
  claims: { name: 'Claims', about: 'Does the source back each statement?' },
  citations: { name: 'Citations', about: 'Do the references exist, with these details?' },
  syntax: { name: 'Syntax', about: 'Can the code be parsed?' },
}

const STEPS: Record<string, string> = {
  analyze_code: 'Read the code',
  parse_spec: 'Read the spec',
  split_claims: 'Split into claims',
  retrieve: 'Find source passages',
  judge: 'Judge claims',
  verify_quotes: 'Verify quotes',
  extract_references: 'Find references',
  look_up: 'Look up references',
  compare_metadata: 'Compare details',
}

export const stepName = (name: string) => STEPS[name] ?? CHECKS[name]?.name ?? name

export const METHODS: Record<Finding['method'], string> = {
  deterministic: 'Lookup',
  test_execution: 'Test run',
  llm_judge: 'AI judgment',
}

export const KINDS: Record<RunKind, string> = { code: 'Code', claims: 'Claims', citations: 'Citations' }

export const isActive = (run: Run) => run.status === 'queued' || run.status === 'running'

export const seconds = (ms: number | null) => (ms === null ? '–' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

export const percent = (value: number | null | undefined) =>
  value === null || value === undefined ? 'n/a' : `${(value * 100).toFixed(1)}%`

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
