import type { TicketPriority } from '../types/ticket'
import { humanise } from './badgeText'

export interface PriorityBadgeProps {
  priority: TicketPriority
}

export function PriorityBadge({ priority }: PriorityBadgeProps) {
  return (
    <span className={`badge badge--priority badge--${priority}`}>{humanise(priority)}</span>
  )
}
