import { useState, type RefObject } from 'react'
import { Dashboard } from '../components/Dashboard'
import { CreateTicketForm } from '../components/CreateTicketForm'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { Pagination } from '../components/Pagination'
import { TicketFilters } from '../components/TicketFilters'
import { TicketList } from '../components/TicketList'
import { useDashboard } from '../hooks/useDashboard'
import { useTickets } from '../hooks/useTickets'
import { createTicket } from '../services/ticketService'
import type { Ticket, TicketCreateInput } from '../types/ticket'

export interface TicketsPageProps {
  headingRef: RefObject<HTMLHeadingElement | null>
}

export function TicketsPage({ headingRef }: TicketsPageProps) {
  const { status, page, error, filters, changeFilters, setOffset, reload, showFirstPage } = useTickets()
  const dashboard = useDashboard()
  const [created, setCreated] = useState<Ticket | null>(null)
  const filtered = filters.status !== undefined || filters.priority !== undefined

  async function handleCreate(input: TicketCreateInput) {
    setCreated(null)
    setCreated(await createTicket(input))
    showFirstPage()
    dashboard.reload()
  }

  return (
    <>
      <title>Support tickets</title>
      <h1 ref={headingRef} tabIndex={-1}>Support tickets</h1>
      <Dashboard
        summary={dashboard.data}
        loading={dashboard.status === 'loading'}
        error={dashboard.error?.detail ?? null}
        onRetry={dashboard.reload}
      />
      <div className="columns">
        <section aria-labelledby="list-heading">
          <h2 id="list-heading">All tickets</h2>
          <TicketFilters filters={filters} onChange={changeFilters} />
          {status === 'loading' && !page && <LoadingState message="Loading tickets…" />}
          {status === 'error' && error && <ErrorState message={error.detail} onRetry={reload} />}
          {page && page.total === 0 && (
            <EmptyState message={filtered ? 'No tickets match these filters.' : 'No tickets yet. Create the first one.'} />
          )}
          {page && page.total > 0 && (
            <>
              <output className="meta">
                Showing {page.offset + 1}–{page.offset + page.items.length} of {page.total}
              </output>
              <TicketList tickets={page.items} />
              <Pagination total={page.total} limit={page.limit} offset={page.offset} onOffsetChange={setOffset} />
            </>
          )}
        </section>
        <div>
          <output className="success">
            {created && <>Ticket created: <a href={`#/tickets/${created.id}`}>{created.title}</a></>}
          </output>
          <CreateTicketForm onCreate={handleCreate} />
        </div>
      </div>
    </>
  )
}
