import type { ReactNode } from 'react'
import type { Verdict } from './api'

const PATHS: Record<string, ReactNode> = {
  play: <path d="m7 4 13 8-13 8z" />,
  history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
  chart: <path d="M4 20v-6M10 20V9M16 20v-9M22 20V4" />,
  settings: <><path d="M4 7h10M18 7h2M4 17h2M10 17h10" /><circle cx="16" cy="7" r="2" /><circle cx="8" cy="17" r="2" /></>,
  code: <path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16" />,
  document: <><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z" /><path d="M14 3v5h5M8.5 13h7M8.5 17h5" /></>,
  shield: <><path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z" /><path d="m9 12 2 2 4-4" /></>,
  route: <><circle cx="6" cy="19" r="2" /><circle cx="18" cy="5" r="2" /><path d="M8 19h7a4 4 0 0 0 0-8H9a3 3 0 0 1 0-6h7" /></>,
  trash: <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5" />,
  download: <path d="M12 4v11M7 11l5 5 5-5M4 20h16" />,
  copy: <><rect x="9" y="9" width="11" height="11" rx="1.5" /><path d="M5 15H4V4h11v1" /></>,
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  close: <path d="M6 6l12 12M18 6 6 18" />,
  agents: <><circle cx="9" cy="8" r="3" /><path d="M3 20c0-4 2.5-6 6-6s6 2 6 6M16 5.5a3 3 0 0 1 0 5.5M18 14.5c2 .8 3 2.6 3 5.5" /></>,
  list: <path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01" />,
  retry: <path d="M20 12a8 8 0 1 1-2.5-5.8L20 9M20 4v5h-5" />,
}

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{PATHS[name]}</svg>
  )
}

/** Tick, cross, warning triangle or question mark, filled in the verdict's colour. */
export function VerdictIcon({ verdict, size = 24 }: { verdict: Verdict; size?: number }) {
  const mark = {
    pass: <path d="m7.5 12.5 3 3 6-6.5" />,
    fail: <path d="m8.5 8.5 7 7M15.5 8.5l-7 7" />,
    unsupported: <path d="M12 9.5v4.5M12 17.2v.1" />,
    unverified: <path d="M9.5 9.5a2.5 2.5 0 1 1 3.7 2.2c-.8.5-1.2 1-1.2 1.9M12 16.9v.1" />,
  }[verdict]
  return (
    <svg className={`v-${verdict}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      {verdict === 'unsupported'
        ? <path d="M12 2.5 23 21.5H1z" fill="var(--v)" stroke="var(--v)" strokeLinejoin="round" />
        : <circle cx="12" cy="12" r="11" fill="var(--v)" />}
      <g fill="none" stroke="var(--on-accent)" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round">{mark}</g>
    </svg>
  )
}

export function Logo() {
  return (
    <svg width="40" height="40" viewBox="0 0 32 32" fill="none" stroke="var(--accent)" strokeWidth="3"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M27 15v9a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4V9a4 4 0 0 1 4-4h12" /><path d="m11 15 5 5L28 7" />
    </svg>
  )
}

export function Wave() {
  const lines = Array.from({ length: 11 }, (_, i) => i)
  return (
    <svg className="wave" viewBox="0 0 184 300" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="wave" x1="0" x2="1"><stop stopColor="var(--fail)" stopOpacity=".7" /><stop offset=".45" stopColor="var(--accent)" stopOpacity=".55" /><stop offset="1" stopColor="var(--accent)" stopOpacity=".1" /></linearGradient>
      </defs>
      {lines.map((i) => (
        <path key={i} stroke="url(#wave)" d={`M-10 ${250 - i * 7} C 40 ${175 + i * 9}, 95 ${270 - i * 13}, 195 ${60 + i * 17}`} />
      ))}
    </svg>
  )
}
