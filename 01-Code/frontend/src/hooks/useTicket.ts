import { useCallback } from 'react'
import { createComment, getTicket, listComments, updateTicketStatus } from '../services/ticketService'
import type { TicketStatus } from '../types/ticket'
import { REFRESH_MS, useInterval } from './useInterval'
import { useRequest } from './useRequest'

export function useTicket(id: number) {
  const loadTicket = useCallback((signal: AbortSignal) => getTicket(id, signal), [id])
  const loadComments = useCallback((signal: AbortSignal) => listComments(id, signal), [id])
  const ticket = useRequest(`ticket-${id}`, loadTicket, true)
  const comments = useRequest(`comments-${id}`, loadComments, true)
  const { reload: reloadTicket } = ticket
  useInterval(reloadTicket, REFRESH_MS)
  const { reload: reloadComments } = comments

  // The ticket is reloaded after a failure too, because a conflict means our copy is out of date.
  const changeStatus = useCallback(
    async (status: TicketStatus) => {
      try {
        await updateTicketStatus(id, { status })
      } finally {
        reloadTicket()
      }
    },
    [id, reloadTicket],
  )

  const addComment = useCallback(
    async (body: string) => {
      await createComment(id, { body })
      reloadComments()
    },
    [id, reloadComments],
  )

  return { ticket, comments, changeStatus, addComment }
}
