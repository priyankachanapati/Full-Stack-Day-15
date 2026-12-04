import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../services/api'

export type RequestStatus = 'loading' | 'success' | 'error'

interface Settled<T> {
  key: string
  requestKey: string
  data: T | undefined
  error: ApiError | null
}

function toApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause
  return new ApiError({ status: 0, title: 'Error', detail: 'Something went wrong. Please try again.' })
}

/** 'same-key' keeps data only while the same key is loaded again, for example by a refresh. */
export type KeepPrevious = boolean | 'same-key'

/** Loads data for a key. `load` must be stable. Only the newest request can change the state. */
export function useRequest<T>(
  key: string,
  load: (signal: AbortSignal) => Promise<T>,
  keepPrevious: KeepPrevious = false,
) {
  const [attempt, setAttempt] = useState(0)
  const [settled, setSettled] = useState<Settled<T> | null>(null)
  const requestKey = `${key}#${attempt}`

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setSettled({ key, requestKey, data, error: null })
      },
      (cause: unknown) => {
        if (controller.signal.aborted) return
        setSettled((previous) => ({
          key,
          requestKey,
          data: previous?.key === key || keepPrevious === true ? previous?.data : undefined,
          error: toApiError(cause),
        }))
      },
    )
    return () => controller.abort()
  }, [load, key, requestKey, keepPrevious])

  const reload = useCallback(() => setAttempt((n) => n + 1), [])
  const current = settled?.requestKey === requestKey ? settled : null
  const status: RequestStatus = current === null ? 'loading' : current.error ? 'error' : 'success'
  const kept = keepPrevious === 'same-key' ? settled?.key === key : keepPrevious
  const usable = current?.error === null || kept

  return { status, data: usable ? settled?.data : undefined, error: current?.error ?? null, reload }
}
