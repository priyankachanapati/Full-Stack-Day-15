import type { DashboardSummary, TicketPriority } from '../types/ticket'
import { ErrorState } from './ErrorState'
import { LoadingState } from './LoadingState'

export interface DashboardProps {
  summary: DashboardSummary | undefined
  loading: boolean
  error: string | null
  onRetry: () => void
}

type CountName = Exclude<keyof DashboardSummary, 'sla_hours'>

const cards: { name: CountName; label: string }[] = [
  { name: 'total', label: 'Total' },
  { name: 'open', label: 'Open' },
  { name: 'in_progress', label: 'In progress' },
  { name: 'resolved', label: 'Resolved' },
  { name: 'closed', label: 'Closed' },
  { name: 'overdue', label: 'Overdue' },
]
const priorities: TicketPriority[] = ['high', 'medium', 'low']

export function Dashboard({ summary, loading, error, onRetry }: DashboardProps) {
  return (
    <section aria-labelledby="dashboard-heading" className="dashboard">
      <h2 id="dashboard-heading">SLA dashboard</h2>
      {loading && !summary && <LoadingState message="Loading dashboard…" />}
      {error && <ErrorState message={error} onRetry={onRetry} />}
      {summary && (
        <>
          <ul className="cards">
            {cards.map(({ name, label }) => (
              <li key={name}>
                <span>{label}</span>{' '}
                <span className={name === 'overdue' && summary.overdue > 0 ? 'count overdue' : 'count'}>{summary[name]}</span>
              </li>
            ))}
          </ul>
          <p className="meta">
            SLA targets, weekdays only (UTC): {priorities.map((p) => `${p} ${summary.sla_hours[p]} h`).join(', ')}
          </p>
        </>
      )}
    </section>
  )
}
