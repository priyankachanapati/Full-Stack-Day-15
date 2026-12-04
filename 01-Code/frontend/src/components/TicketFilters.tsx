import { FormField } from './FormField'
import { humanise } from './badgeText'
import type { TicketFilters as Filters, TicketPriority, TicketStatus } from '../types/ticket'

export interface TicketFiltersProps {
  filters: Filters
  onChange: (filters: Filters) => void
}

const statuses: TicketStatus[] = ['open', 'in_progress', 'resolved', 'closed']
const priorities: TicketPriority[] = ['low', 'medium', 'high']

export function TicketFilters({ filters, onChange }: TicketFiltersProps) {
  return (
    <div className="filters">
      <FormField label="Status">
        {(field) => (
          <select
            {...field}
            value={filters.status ?? ''}
            onChange={(e) => onChange({ ...filters, status: statuses.find((s) => s === e.target.value) })}
          >
            <option value="">All statuses</option>
            {statuses.map((value) => <option key={value} value={value}>{humanise(value)}</option>)}
          </select>
        )}
      </FormField>
      <FormField label="Priority filter">
        {(field) => (
          <select
            {...field}
            value={filters.priority ?? ''}
            onChange={(e) => onChange({ ...filters, priority: priorities.find((p) => p === e.target.value) })}
          >
            <option value="">All priorities</option>
            {priorities.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        )}
      </FormField>
    </div>
  )
}
