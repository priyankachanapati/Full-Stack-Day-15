import { getDashboard } from '../services/ticketService'
import { REFRESH_MS, useInterval } from './useInterval'
import { useRequest } from './useRequest'

export function useDashboard() {
  const dashboard = useRequest('dashboard', getDashboard, true)
  useInterval(dashboard.reload, REFRESH_MS)
  return dashboard
}
