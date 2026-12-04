import { useCallback, useEffect, useRef, useState } from 'react'
import { askAgent, decideAgentAction } from '../services/agentService'
import { ApiError, isAbortError } from '../services/api'
import type { AgentAskResponse, AgentDecisionResult, ChatMessage } from '../types/ticket'

export interface AgentTurn {
  question: string
  reply: AgentAskResponse
  decision?: AgentDecisionResult
}

const HISTORY_TURNS = 5 // the API accepts at most 10 history messages

function historyFor(turns: AgentTurn[]): ChatMessage[] {
  return turns.slice(-HISTORY_TURNS).flatMap((t) => [
    { role: 'user' as const, content: t.question },
    { role: 'assistant' as const, content: t.reply.answer.slice(0, 4000) },
  ])
}

function message(cause: unknown): string {
  return cause instanceof ApiError ? cause.detail : 'Something went wrong. Please try again.'
}

/** One question or decision at a time. Approval is a separate, explicit call by the person. */
export function useTicketAgent() {
  const [turns, setTurns] = useState<AgentTurn[]>([])
  const [busy, setBusy] = useState<'asking' | 'deciding' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const ask = useCallback(
    async (question: string) => {
      if (busy !== null) return false
      const abort = new AbortController()
      controller.current = abort
      setBusy('asking')
      setError(null)
      try {
        const reply = await askAgent(question, historyFor(turns), abort.signal)
        setTurns((current) => [...current, { question, reply }])
      } catch (cause: unknown) {
        if (!isAbortError(cause)) setError(message(cause))
      } finally {
        controller.current = null
        setBusy(null)
      }
      return true
    },
    [busy, turns],
  )

  const decide = useCallback(
    async (actionId: string, decision: 'approve' | 'reject') => {
      if (busy !== null) return
      setBusy('deciding')
      setError(null)
      try {
        const result = await decideAgentAction(actionId, decision)
        setTurns((current) =>
          current.map((t) => (t.reply.pending_action?.id === actionId ? { ...t, decision: result } : t)),
        )
      } catch (cause: unknown) {
        setError(message(cause))
      } finally {
        setBusy(null)
      }
    },
    [busy],
  )

  const clear = useCallback(() => {
    controller.current?.abort()
    setTurns([])
    setError(null)
  }, [])

  return { turns, busy, error, ask, decide, clear }
}
