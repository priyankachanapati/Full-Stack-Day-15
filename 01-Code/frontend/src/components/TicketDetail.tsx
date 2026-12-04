import type { Ticket } from '../types/ticket'
import { formatDate } from './formatDate'
import { PriorityBadge } from './PriorityBadge'
import { SlaInfo } from './SlaInfo'
import { StatusBadge } from './StatusBadge'

export interface TicketDetailProps {
  ticket: Ticket
}

export function TicketDetail({ ticket }: TicketDetailProps) {
  return (
    <section aria-labelledby="details-heading" className="panel">
      <h2 id="details-heading">Details</h2>
      <p className="description">{ticket.description}</p>
      <dl>
        <dt>Status</dt>
        <dd><StatusBadge status={ticket.status} /></dd>
        <dt>Priority</dt>
        <dd><PriorityBadge priority={ticket.priority} /></dd>
        <dt>Category</dt>
        <dd>{ticket.category}</dd>
        <dt>SLA</dt>
        <dd><SlaInfo dueAt={ticket.due_at} isOverdue={ticket.is_overdue} /></dd>
        <dt>Requester</dt>
        <dd>{ticket.requester_name}</dd>
        <dt>Created</dt>
        <dd>{formatDate(ticket.created_at)}</dd>
        <dt>Updated</dt>
        <dd>{formatDate(ticket.updated_at)}</dd>
      </dl>
    </section>
  )
}
