import type { AgentDecisionResult, AgentPendingAction } from '../types/ticket'

export interface PendingCommentCardProps {
  action: AgentPendingAction
  decision?: AgentDecisionResult
  busy: boolean
  onDecide: (decision: 'approve' | 'reject') => void
}

/** Shows exactly what would be written. Only these buttons, pressed by the person, approve it. */
export function PendingCommentCard({ action, decision, busy, onDecide }: PendingCommentCardProps) {
  const headingId = `pending-${action.id}`
  return (
    <section className="suggestion approval" aria-labelledby={headingId}>
      <h3 id={headingId}>Approve this comment?</h3>
      <dl>
        <dt>Action</dt>
        <dd>Add a comment (write)</dd>
        <dt>Ticket</dt>
        <dd>
          <a href={`#/tickets/${action.ticket_id}`}>#{action.ticket_id}</a> {action.ticket_title}
        </dd>
      </dl>
      <blockquote className="comment-draft">{action.body}</blockquote>
      {decision === undefined ? (
        <>
          <p className="meta">Nothing has been written. The comment is added only if you approve it.</p>
          <div className="triage-actions">
            <button type="button" className="primary" aria-disabled={busy} onClick={() => !busy && onDecide('approve')}>
              Approve and add comment
            </button>
            <button type="button" aria-disabled={busy} onClick={() => !busy && onDecide('reject')}>
              Reject
            </button>
          </div>
        </>
      ) : (
        <output className={decision.status === 'executed' ? 'success' : 'state state--warning'}>
          {decision.message}
          {decision.comment_id !== null && ` (comment #${decision.comment_id})`}
        </output>
      )}
    </section>
  )
}
