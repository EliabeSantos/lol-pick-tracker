import { useCallback, useEffect, useState } from 'react'
import { coreRequest } from '../services/coreClient'

export interface CoreQueryState<T> {
  data: T | null
  error: string | null
  loading: boolean
  reload: () => void
}

interface QueryResult<T> {
  key: string
  data: T | null
  error: string | null
}

/**
 * Minimal data-fetching hook for core IPC methods.
 *
 * Deliberately small (no react-query dependency): every page issues a handful
 * of requests on mount, plus a manual `reload` after mutations.
 *
 * Loading state is *derived*: a result only counts once its key matches the
 * current (method, payload, attempt) triplet, so changing any input naturally
 * flips the hook back to `loading` without a synchronous setState inside the
 * effect.
 */
export function useCoreQuery<T>(
  method: string,
  payload: Record<string, unknown> = {},
): CoreQueryState<T> {
  const payloadKey = JSON.stringify(payload)
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<QueryResult<T> | null>(null)

  useEffect(() => {
    let cancelled = false
    const requestKey = `${method}|${payloadKey}|${attempt}`
    const parsedPayload = JSON.parse(payloadKey) as Record<string, unknown>
    coreRequest<T>(method, parsedPayload)
      .then((data) => {
        if (!cancelled) setResult({ key: requestKey, data, error: null })
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setResult({ key: requestKey, data: null, error: err instanceof Error ? err.message : String(err) })
        }
      })
    return () => {
      cancelled = true
    }
  }, [method, payloadKey, attempt])

  const currentKey = `${method}|${payloadKey}|${attempt}`
  const isCurrent = result !== null && result.key === currentKey
  const reload = useCallback(() => setAttempt((value) => value + 1), [])

  return {
    data: isCurrent ? result.data : null,
    error: isCurrent ? result.error : null,
    loading: !isCurrent,
    reload,
  }
}
