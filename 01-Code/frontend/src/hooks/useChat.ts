import { useCallback, useEffect, useRef, useState } from 'react'
import { streamChat } from '../services/aiService'
import { ApiError, isAbortError } from '../services/api'
import type { ChatMessage } from '../types/ticket'

export interface ShownMessage extends ChatMessage {
  /** Set when an answer stopped early: by the user, a provider error or a broken connection. */
  ended?: 'stopped' | 'interrupted'
}

export type ChatStatus = 'idle' | 'streaming' | 'error'

const HISTORY_LIMIT = 20 // the API accepts at most 20 messages

function historyFor(messages: ShownMessage[]): ChatMessage[] {
  const complete = messages.filter((m) => m.role === 'user' || (m.content && m.ended === undefined))
  return complete.slice(-HISTORY_LIMIT).map(({ role, content }) => ({ role, content }))
}

/** Returns a state updater that changes the last message if it is the assistant's answer. */
function changeAnswer(change: (answer: ShownMessage) => ShownMessage) {
  return (current: ShownMessage[]): ShownMessage[] => {
    const last = current.at(-1)
    if (last?.role !== 'assistant') return current
    return [...current.slice(0, -1), change(last)]
  }
}

/** One answer streams at a time; a second send while streaming is ignored. */
export function useChat() {
  const [messages, setMessages] = useState<ShownMessage[]>([])
  const [status, setStatus] = useState<ChatStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const run = useCallback(
    async (conversation: ShownMessage[]) => {
      if (controller.current !== null) return
      const abort = new AbortController()
      controller.current = abort
      setMessages([...conversation, { role: 'assistant', content: '' }])
      setStatus('streaming')
      setError(null)
      let failure: string | null = null
      try {
        for await (const event of streamChat(historyFor(conversation), abort.signal)) {
          if (event.type === 'delta') setMessages(changeAnswer((a) => ({ ...a, content: a.content + event.text })))
          if (event.type === 'error') failure = event.message
        }
      } catch (cause: unknown) {
        if (isAbortError(cause)) {
          setMessages(changeAnswer((a) => ({ ...a, ended: 'stopped' })))
        } else {
          failure = cause instanceof ApiError ? cause.detail : 'Something went wrong. Please try again.'
        }
      } finally {
        controller.current = null
      }
      if (abort.signal.aborted) {
        setStatus('idle')
        return
      }
      if (failure !== null) {
        // Keep a partial answer, marked as interrupted; drop an empty one.
        setMessages((current) => {
          const last = current.at(-1)
          if (last?.role !== 'assistant') return current
          return last.content ? [...current.slice(0, -1), { ...last, ended: 'interrupted' }] : current.slice(0, -1)
        })
        setError(failure)
        setStatus('error')
        return
      }
      setStatus('idle')
    },
    [],
  )

  const send = useCallback(
    (text: string) => {
      if (controller.current !== null) return false
      void run([...messages, { role: 'user', content: text }])
      return true
    },
    [messages, run],
  )

  /** Asks again for the last question, without the partial or failed answer. */
  const retry = useCallback(() => {
    const lastQuestion = messages.findLastIndex((m) => m.role === 'user')
    if (lastQuestion < 0) return
    void run(messages.slice(0, lastQuestion + 1))
  }, [messages, run])

  const stop = useCallback(() => controller.current?.abort(), [])

  const clear = useCallback(() => {
    controller.current?.abort()
    setMessages([])
    setError(null)
    setStatus('idle')
  }, [])

  return { messages, status, error, send, retry, stop, clear }
}
