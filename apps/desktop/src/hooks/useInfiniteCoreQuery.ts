import { useCallback, useEffect, useState } from 'react'
import { coreRequest } from '../services/coreClient'

export interface CorePage<T> {
  items: T[]
  total: number
  page: number
  pages: number
  notice?: string | null
}

export interface CoreInfiniteQueryState<T> {
  items: T[]
  total: number
  pages: number
  loadedPage: number
  notice: string | null
  error: string | null
  loading: boolean
  loadingMore: boolean
  hasMore: boolean
  loadMore: () => void
  retry: () => void
}

interface QueryState<T> {
  key: string
  page: number
  status: 'loading' | 'success' | 'error'
  items: T[]
  total: number
  pages: number
  loadedPage: number
  notice: string | null
  error: string | null
}

function emptyState<T>(key = ''): QueryState<T> {
  return {
    key,
    page: 1,
    status: 'loading',
    items: [],
    total: 0,
    pages: 0,
    loadedPage: 0,
    notice: null,
    error: null,
  }
}

/**
 * Accumulates consecutive pages from a paginated core method.
 *
 * The payload is the stable filter set; `page` and `page_size` are added per
 * request. Changing the payload starts over from page 1, while `loadMore`
 * appends the next page to the items already shown.
 */
export function useInfiniteCoreQuery<T>(
  method: string,
  payload: Record<string, unknown>,
  pageSize: number,
): CoreInfiniteQueryState<T> {
  const payloadKey = JSON.stringify(payload)
  const baseKey = `${method}|${payloadKey}`
  const [state, setState] = useState<QueryState<T>>(() => emptyState<T>())

  const current = state.key === baseKey ? state : emptyState<T>(baseKey)
  const requestStatus = current.status
  const requestPage = current.page

  useEffect(() => {
    if (requestStatus !== 'loading') return
    let cancelled = false
    const parsedPayload = JSON.parse(payloadKey) as Record<string, unknown>
    coreRequest<CorePage<T>>(method, {
      ...parsedPayload,
      page: requestPage,
      page_size: pageSize,
    })
      .then((pageData) => {
        if (cancelled) return
        setState((previous) => {
          const sameKey = previous.key === baseKey
          const items = requestPage === 1
            ? pageData.items
            : sameKey
              ? [...previous.items, ...pageData.items]
              : pageData.items
          return {
            key: baseKey,
            page: requestPage,
            status: 'success',
            items,
            total: pageData.total,
            pages: pageData.pages,
            loadedPage: requestPage,
            notice: pageData.notice ?? (sameKey && requestPage > 1 ? previous.notice : null),
            error: null,
          }
        })
      })
      .catch((err: unknown) => {
        if (cancelled) return
        const message = err instanceof Error ? err.message : String(err)
        setState((previous) => sameKeyError(previous, baseKey, requestPage, message))
      })
    return () => {
      cancelled = true
    }
  }, [method, payloadKey, pageSize, baseKey, requestStatus, requestPage])

  const loadMore = useCallback(() => {
    setState((previous) => {
      if (previous.key !== baseKey) return previous
      if (previous.status !== 'success') return previous
      if (previous.loadedPage >= previous.pages) return previous
      return {
        ...previous,
        page: previous.loadedPage + 1,
        status: 'loading',
        error: null,
      }
    })
  }, [baseKey])

  const retry = useCallback(() => {
    setState((previous) => {
      if (previous.key !== baseKey || previous.status !== 'error') return previous
      return { ...previous, status: 'loading', error: null }
    })
  }, [baseKey])

  return {
    items: current.items,
    total: current.total,
    pages: current.pages,
    loadedPage: current.loadedPage,
    notice: current.notice,
    error: current.status === 'error' ? current.error : null,
    loading: current.status === 'loading' && current.page === 1 && current.items.length === 0,
    loadingMore: current.status === 'loading' && current.page > 1,
    hasMore: current.loadedPage < current.pages,
    loadMore,
    retry,
  }
}

function sameKeyError<T>(
  previous: QueryState<T>,
  baseKey: string,
  page: number,
  message: string,
): QueryState<T> {
  if (previous.key !== baseKey) {
    return { ...emptyState<T>(baseKey), page, status: 'error', error: message }
  }
  return { ...previous, page, status: 'error', error: message }
}
