import { useCallback, type RefObject } from 'react'
import { CommentForm } from '../components/CommentForm'
import { CommentList } from '../components/CommentList'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { StatusChange } from '../components/StatusChange'
import { TicketDetail } from '../components/TicketDetail'
import { TriagePanel } from '../components/TriagePanel'
import { useRequest } from '../hooks/useRequest'
import { useTicket } from '../hooks/useTicket'
import { getMe } from '../services/ticketService'

export interface TicketDetailPageProps {
  ticketId: number
  headingRef: RefObject<HTMLHeadingElement | null>
}

export function TicketDetailPage({ ticketId, headingRef }: TicketDetailPageProps) {
  const { ticket, comments, changeStatus, addComment } = useTicket(ticketId)
  const me = useRequest('me', getMe)
  const isAgent = me.data?.role === 'agent'
  const { reload: reloadTicket } = ticket
  const { reload: reloadComments } = comments
  const afterTriage = useCallback(() => {
    reloadTicket()
    reloadComments()
  }, [reloadTicket, reloadComments])
  const data = ticket.data
  const heading = data?.title ?? `Ticket ${ticketId}`

  return (
    <>
      <title>{`${heading} – Support tickets`}</title>
      <p><a href="#/">Back to all tickets</a></p>
      <h1 ref={headingRef} tabIndex={-1}>{heading}</h1>
      {ticket.status === 'loading' && !data && <LoadingState message="Loading ticket…" />}
      {ticket.error && (
        <ErrorState message={ticket.error.detail} onRetry={ticket.error.status === 404 ? undefined : ticket.reload} />
      )}
      {data && (
        <>
          <TicketDetail ticket={data} />
          <StatusChange ticket={data} onChange={changeStatus} />
          {isAgent && <TriagePanel ticket={data} onSaved={afterTriage} />}
          <section aria-labelledby="comments-heading" className="panel">
            <h2 id="comments-heading">Comments</h2>
            {comments.status === 'loading' && !comments.data && <LoadingState message="Loading comments…" />}
            {comments.error && <ErrorState message={comments.error.detail} onRetry={comments.reload} />}
            {comments.data?.length === 0 && <EmptyState message="No comments yet." />}
            {comments.data && comments.data.length > 0 && <CommentList comments={comments.data} />}
            <CommentForm onAdd={addComment} />
          </section>
        </>
      )}
    </>
  )
}
