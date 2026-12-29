import { useCallback, useEffect, useState } from 'react'
import { api, type Health } from './api'
import { Icon, Logo, Wave } from './icons'
import { Evaluations } from './pages/Evaluations'
import { History } from './pages/History'
import { SavedRun } from './pages/SavedRun'
import { Settings } from './pages/Settings'
import { Verify } from './pages/Verify'

const REPO = 'https://github.com/navithaabhinaya/Hallucheck'
const PAGES = [
  { path: 'verify', name: 'Verify', icon: 'play' },
  { path: 'history', name: 'History', icon: 'history' },
  { path: 'evaluations', name: 'Evaluations', icon: 'chart' },
  { path: 'settings', name: 'Settings', icon: 'settings' },
]

const currentPath = () => location.hash.replace(/^#\/?/, '') || 'verify'

export function App() {
  const [path, setPath] = useState(currentPath)
  const [health, setHealth] = useState<Health | null>(null)
  const refreshHealth = useCallback(() => { api.health().then(setHealth, () => setHealth(null)) }, [])

  useEffect(() => {
    const update = () => setPath(currentPath())
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  useEffect(refreshHealth, [refreshHealth])

  const [page, id] = path.split('/')
  const active = page === 'run' ? 'history' : page
  const known = page === 'run' || PAGES.some((p) => p.path === page)

  useEffect(() => {
    document.title = `${PAGES.find((p) => p.path === active)?.name ?? 'Page not found'} · HalluCheck`
  }, [active])

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <Logo />
          <div><strong>HalluCheck</strong><span className="muted hide-small">Code and document verification</span></div>
        </div>
        <div className="row">
          <a className="button" href={REPO} target="_blank" rel="noreferrer"><Icon name="code" /><span className="hide-small">GitHub</span></a>
          <a className="button" href={`${REPO}#readme`} target="_blank" rel="noreferrer"><Icon name="document" /><span className="hide-small">Docs</span></a>
        </div>
      </header>
      <div className="shell">
        <div className="sidebar">
          <nav aria-label="Main">
            {PAGES.map((p) => (
              <a key={p.path} href={`#/${p.path}`} aria-current={active === p.path ? 'page' : undefined}>
                <Icon name={p.icon} size={20} /><span>{p.name}</span>
              </a>
            ))}
          </nav>
          <Wave />
        </div>
        <main>
          {/* Stays mounted, so visiting another page keeps the input and results. */}
          <div hidden={page !== 'verify'}><Verify health={health} /></div>
          {page === 'history' && <History />}
          {page === 'run' && <SavedRun key={id} id={id ?? ''} />}
          {page === 'evaluations' && <Evaluations />}
          {page === 'settings' && <Settings health={health} refresh={refreshHealth} />}
          {!known && <div className="panel empty"><h1>Page not found</h1><a href="#/verify">Go to Verify</a></div>}
        </main>
      </div>
    </>
  )
}
