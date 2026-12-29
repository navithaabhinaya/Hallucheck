import { useEffect, useRef } from 'react'
import type { Finding } from '../api'
import { Icon } from '../icons'
import { CHECKS, METHODS } from '../labels'

function CodeView({ code, line }: { code: string; line: number }) {
  const hit = useRef<HTMLDivElement>(null)
  // The braces matter: newer browsers return a promise here, and React would
  // call it as a clean-up function.
  useEffect(() => { hit.current?.scrollIntoView({ block: 'center' }) }, [code, line])
  return (
    <div className="inset code-view mono" tabIndex={0} role="region" aria-label={`Code around line ${line}`}>
      {code.split('\n').map((text, i) => (
        <div key={i} className={i + 1 === line ? 'hit' : ''} ref={i + 1 === line ? hit : undefined}>
          <span>{i + 1}</span><span>{text}</span>
        </div>
      ))}
    </div>
  )
}

/** Submitted text is only ever rendered as text, never as HTML. */
export function EvidenceDrawer({ finding, code, word, onClose }: {
  finding: Finding | null; code?: string; word: string; onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (finding) dialog.current?.showModal()
    else dialog.current?.close()
  }, [finding])

  const { line, page } = finding?.location ?? {}
  const where = line ? `Line ${line}` : page ? `Page ${page}` : null
  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="evidence-title"
      onClick={(e) => { if (e.target === dialog.current) onClose() }}>
      {finding && (
        <div className="stack">
          <div className="actions">
            <h2 id="evidence-title">Evidence</h2>
            <button className="button compact" onClick={onClose}><Icon name="close" size={16} />Close</button>
          </div>
          <div className={`row v-${finding.verdict}`}>
            <span className="badge">{word}</span>
            <span className="muted small">{CHECKS[finding.check]?.name} · {METHODS[finding.method]}{where && ` · ${where}`}</span>
          </div>
          <div>
            <h3>{finding.check === 'claims' ? 'Claim' : finding.check === 'citations' ? 'Reference' : 'Checked'}</h3>
            <p className="passage">{finding.target}</p>
          </div>
          <div><h3>Reason</h3><p className="passage">{finding.reason}</p></div>
          <div className="stack">
            <h3>{finding.check === 'claims' ? 'Passage from the source' : finding.check === 'citations' ? 'What the index says' : 'Code'}</h3>
            {code && line ? <CodeView code={code} line={line} />
              : <p className={`inset passage ${line && finding.check !== 'claims' ? 'mono' : ''}`}>{finding.evidence}</p>}
          </div>
        </div>
      )}
    </dialog>
  )
}
