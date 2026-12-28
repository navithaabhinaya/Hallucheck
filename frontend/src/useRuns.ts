import { useEffect, useState } from 'react'
import { api, type Run } from './api'
import { isActive } from './labels'

/** Polls the given runs every second until all of them have finished. */
export function useRuns(ids: string[]) {
  const [runs, setRuns] = useState<Run[]>([])
  const [error, setError] = useState<string | null>(null)
  const key = ids.join()

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    setRuns([])
    setError(null)
    const poll = async () => {
      try {
        const next = await Promise.all(key.split(',').map(api.run))
        if (stopped) return
        setRuns(next)
        if (next.some(isActive)) timer = window.setTimeout(poll, 1000)
      } catch (e) {
        if (!stopped) setError((e as Error).message)
      }
    }
    if (key) poll()
    return () => { stopped = true; clearTimeout(timer) }
  }, [key])

  return { runs, error }
}
