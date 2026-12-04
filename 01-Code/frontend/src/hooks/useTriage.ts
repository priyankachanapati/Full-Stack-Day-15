import { useCallback, useEffect, useRef, useState } from 'react'
import { requestTriage, saveTriageDecision } from '../services/aiService'
import { ApiError } from '../services/api'
import type { Triage, TriageDecisionInput, TriageDecisionResult } from '../types/ticket'

export type SuggestStatus = 'idle' | 'loading' | 'ready' | 'unavailable' | 'error'

/** Asks for one AI suggestion at a time and saves the agent's decision. Never changes the ticket by itself. */
export function useTriage(ticketId: number) {
  const [triage, setTriage] = useState<Triage | null>(null)
  const [status, setStatus] = useState<SuggestStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const running = useRef<AbortController | null>(null)

  useEffect(() => () => running.current?.abort(), [])

  const suggest = useCallback(async () => {
    if (running.current !== null) return
    const controller = new AbortController()
    running.current = controller
    setStatus('loading')
    setError(null)
    try {
      const result = await requestTriage(ticketId, controller.signal)
      setTriage(result)
      setStatus(result.status === 'ok' ? 'ready' : 'unavailable')
    } catch (cause: unknown) {
      if (controller.signal.aborted) return
      setTriage(null)
      setError(cause instanceof ApiError ? cause.detail : 'Something went wrong. Please try again.')
      setStatus('error')
    } finally {
      running.current = null
    }
  }, [ticketId])

  /** The suggestion stays visible for reference; the request id lets the server classify the decision. */
  const save = useCallback(
    (input: Omit<TriageDecisionInput, 'request_id'>): Promise<TriageDecisionResult> =>
      saveTriageDecision(ticketId, { ...input, ...(triage ? { request_id: triage.request_id } : {}) }),
    [ticketId, triage],
  )

  const reset = useCallback(() => {
    setTriage(null)
    setStatus('idle')
    setError(null)
  }, [])

  return { triage, status, error, suggest, save, reset }
}
