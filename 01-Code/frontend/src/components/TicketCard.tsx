import { memo } from 'react'
import type { Ticket } from '../types/ticket'
import { formatDate } from './formatDate'
import { PriorityBadge } from './PriorityBadge'
import { SlaInfo } from './SlaInfo'
import { StatusBadge } from './StatusBadge'

export interface TicketCardProps {
  ticket: Ticket
}

export const TicketCard = memo(function TicketCard({ ticket }: TicketCardProps) {
  return (
    <article className="ticket-card">
      <h3><a href={`#/tickets/${ticket.id}`}>{ticket.title}</a></h3>
      <p className="badges">
        <StatusBadge status={ticket.status} /> <PriorityBadge priority={ticket.priority} />
      </p>
      <SlaInfo dueAt={ticket.due_at} isOverdue={ticket.is_overdue} />
      <p className="meta">#{ticket.id} · {ticket.requester_name} · updated {formatDate(ticket.updated_at)}</p>
    </article>
  )
})
