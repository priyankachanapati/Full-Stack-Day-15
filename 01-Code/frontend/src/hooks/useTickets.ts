import { useCallback, useState } from 'react'
import { listTickets } from '../services/ticketService'
import type { TicketFilters } from '../types/ticket'
import { REFRESH_MS, useInterval } from './useInterval'
import { useRequest } from './useRequest'

export const PAGE_SIZE = 10

export function useTickets() {
  const [filters, setFilters] = useState<TicketFilters>({})
  const [offset, setOffset] = useState(0)
  const { status: wantedStatus, priority } = filters

  const load = useCallback(
    (signal: AbortSignal) => listTickets({ status: wantedStatus, priority, limit: PAGE_SIZE, offset }, signal),
    [wantedStatus, priority, offset],
  )
  const { status, data, error, reload } = useRequest(
    `${wantedStatus ?? ''}|${priority ?? ''}|${offset}`,
    load,
    'same-key',
  )
  useInterval(reload, REFRESH_MS)

  const changeFilters = useCallback((next: TicketFilters) => {
    setFilters(next)
    setOffset(0)
  }, [])

  const showFirstPage = useCallback(() => {
    setOffset(0)
    reload()
  }, [reload])

  return { status, page: data, error, filters, changeFilters, setOffset, reload, showFirstPage }
}
