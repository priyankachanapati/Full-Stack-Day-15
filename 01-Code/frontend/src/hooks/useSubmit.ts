import { useCallback, useRef, useState } from 'react'
import { ApiError } from '../services/api'

/** Runs one save at a time and keeps its error. Returns true when the save succeeded. */
export function useSubmit() {
  const running = useRef(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const submit = useCallback(async (save: () => Promise<void>): Promise<ApiError | true | 'busy'> => {
    if (running.current) return 'busy'
    running.current = true
    setPending(true)
    setError(null)
    try {
      await save()
      return true
    } catch (cause) {
      const failure =
        cause instanceof ApiError
          ? cause
          : new ApiError({ status: 0, title: 'Error', detail: 'Something went wrong. Please try again.' })
      setError(failure)
      return failure
    } finally {
      running.current = false
      setPending(false)
    }
  }, [])

  return { submit, pending, error }
}
