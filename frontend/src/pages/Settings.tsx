import { useEffect, useState } from 'react'
import { api, type Health } from '../api'
import { VerdictIcon } from '../icons'

function Status({ ready, name, detail }: { ready: boolean; name: string; detail: string }) {
  return (
    <li>
      <VerdictIcon verdict={ready ? 'pass' : 'unsupported'} />
      <div><h3>{name}: {ready ? 'ready' : 'needs setup'}</h3><p className="muted">{detail}</p></div>
    </li>
  )
}

export function Settings({ health, refresh }: { health: Health | null; refresh: () => void }) {
  const [message, setMessage] = useState<string | null>(null)
  useEffect(refresh, [refresh])

  async function clear() {
    try {
      const { deleted } = await api.clearCache()
      setMessage(`Cleared ${deleted} cached ${deleted === 1 ? 'answer' : 'answers'}.`)
    } catch (e) {
      setMessage((e as Error).message)
    }
    refresh()
  }

  return (
    <div className="stack page">
      <div><h1>Settings</h1><p className="muted">These come from the <code>.env</code> file. Restart HalluCheck after changing it.</p></div>
      {!health ? <p className="tinted notice v-fail" role="alert">The HalluCheck API is not answering. Start it with ./start.sh.</p> : (
        <>
          <section className="panel">
            <h2>Status</h2>
            <ul className="list">
              <Status ready={health.llm.ready} name={`Model (${health.llm.provider})`} detail={health.llm.detail} />
              <Status ready={health.sandbox.ready} name="Sandbox" detail={health.sandbox.detail} />
            </ul>
          </section>
          <section className="panel">
            <h2>Model</h2>
            <dl className="details">
              <div><dt>Provider</dt><dd>{health.llm.provider}</dd></div>
              <div><dt>Model</dt><dd>{health.llm.model}</dd></div>
              <div><dt>Your text is sent to</dt><dd>{health.llm.sends_text_to ?? 'Nobody: the model runs on this computer'}</dd></div>
            </dl>
            <p className="muted small">Set LLM_PROVIDER to gemini (text goes to Google), groq (text goes to Groq) or ollama (text stays here).</p>
          </section>
          <section className="panel stack">
            <div><h2>Cache</h2><p className="muted">Model answers and lookups are kept so that repeating a check is free. {health.cache_entries} stored.</p></div>
            <div><button className="button" onClick={clear} disabled={health.cache_entries === 0}>Clear cache</button></div>
          </section>
        </>
      )}
      <p role="status">{message}</p>
    </div>
  )
}
