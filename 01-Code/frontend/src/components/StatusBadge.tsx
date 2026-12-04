import type { TicketStatus } from '../types/ticket'
import { humanise } from './badgeText'

export interface StatusBadgeProps {
  status: TicketStatus
}

export function StatusBadge({ status }: StatusBadgeProps) {
  return <span className={`badge badge--status badge--${status}`}>{humanise(status)}</span>
}
