import { formatDate } from './formatDate'

export interface SlaInfoProps {
  dueAt: string
  isOverdue: boolean
}

export function SlaInfo({ dueAt, isOverdue }: SlaInfoProps) {
  return (
    <p className="sla">
      Due <time dateTime={dueAt}>{formatDate(dueAt)}</time>
      {isOverdue && <strong className="overdue"> Overdue</strong>}
    </p>
  )
}
