import { useEffect } from 'react'

export const REFRESH_MS = 60_000

/** Calls a stable callback regularly while the component is shown. */
export function useInterval(callback: () => void, milliseconds: number) {
  useEffect(() => {
    const timer = setInterval(callback, milliseconds)
    return () => clearInterval(timer)
  }, [callback, milliseconds])
}
