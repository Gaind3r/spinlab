import { useEffect, useRef, useState } from 'react'
import { ApiError } from './api'

export interface Chargement<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
  reload: () => void
}

/**
 * Petit crochet de chargement : relance l'appel quand `deps` change, ignore les réponses périmées.
 * Pas de cache : l'application est locale, l'API répond en quelques millisecondes.
 */
export function useApi<T>(fn: () => Promise<T>, deps: unknown[]): Chargement<T> {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  const seq = useRef(0)

  useEffect(() => {
    const mine = ++seq.current
    setLoading(true)
    setError(null)
    fn().then(
      (d) => {
        if (seq.current !== mine) return
        setData(d)
        setLoading(false)
      },
      (e: unknown) => {
        if (seq.current !== mine) return
        setError(e instanceof ApiError ? e : new ApiError(0, String(e)))
        setLoading(false)
      },
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])

  return { data, error, loading, reload: () => setTick((t) => t + 1) }
}
