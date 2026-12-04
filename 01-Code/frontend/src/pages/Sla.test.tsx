import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { deferred, installFakeApi, json, makeTicket, problem, summary } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = ''
  api = installFakeApi()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const panel = () => within(screen.getByRole('region', { name: 'SLA dashboard' }))
const count = (path: string) => api.calls.filter((c) => c.path.startsWith(path)).length

test('dashboard shows loading, every count and the SLA targets', async () => {
  const wait = deferred()
  api.on('GET /dashboard', () => wait.promise)
  render(<App />)
  expect(panel().getByText('Loading dashboard…')).toBeVisible()
  wait.resolve(json(summary))
  expect(await panel().findByText('SLA targets, weekdays only (UTC): high 24 h, medium 72 h, low 120 h')).toBeVisible()
  const cards = panel().getAllByRole('listitem').map((item) => item.textContent)
  expect(cards).toEqual(['Total 6', 'Open 3', 'In progress 1', 'Resolved 1', 'Closed 1', 'Overdue 2'])
})

test('a dashboard error can be retried and does not hide the tickets', async () => {
  api.on('GET /dashboard', () => problem(500, 'Dashboard is unavailable.'))
  render(<App />)
  expect(await panel().findByText('Dashboard is unavailable.')).toBeVisible()
  expect(await screen.findByRole('article')).toBeVisible()
  api.off('GET /dashboard')
  await userEvent.click(panel().getByRole('button', { name: 'Retry' }))
  expect(await panel().findByText('Total')).toBeVisible()
})

test('list shows due date and marks only overdue tickets', async () => {
  api.state.tickets = [makeTicket({ id: 1, title: 'Late', is_overdue: true }), makeTicket({ id: 2, title: 'Fine' })]
  render(<App />)
  const late = (await screen.findByRole('link', { name: 'Late' })).closest('article') as HTMLElement
  const fine = screen.getByRole('link', { name: 'Fine' }).closest('article') as HTMLElement
  expect(within(late).getByText('Overdue')).toBeVisible()
  expect(within(fine).queryByText('Overdue')).not.toBeInTheDocument()
  expect(fine.querySelector('time')).toHaveAttribute('datetime', '2026-12-02T10:00:00Z')
})

test('detail shows the overdue label', async () => {
  window.location.hash = '#/tickets/7'
  api.state.tickets = [makeTicket({ is_overdue: true })]
  render(<App />)
  const details = within(await screen.findByRole('region', { name: 'Details' }))
  expect(details.getByText('Overdue')).toBeVisible()
})

test('creating a ticket reloads the dashboard', async () => {
  render(<App />)
  await panel().findByText('Total')
  await userEvent.type(screen.getByLabelText('Title'), 'New mouse')
  await userEvent.type(screen.getByLabelText('Description'), 'Broken')
  await userEvent.click(screen.getByRole('button', { name: 'Create ticket' }))
  await waitFor(() => expect(count('/dashboard')).toBe(2))
})

test('dashboard and list refresh every minute without hiding the data', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<App />)
  await screen.findByRole('article')
  expect(screen.queryByText('Overdue', { selector: 'strong' })).not.toBeInTheDocument()
  api.state.tickets = [makeTicket({ is_overdue: true })]
  const lists = count('/tickets?')
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  expect(screen.getByRole('article')).toBeVisible()
  expect(screen.queryByText('Loading tickets…')).not.toBeInTheDocument()
  expect(await screen.findByText('Overdue', { selector: 'strong' })).toBeVisible()
  expect(count('/tickets?')).toBe(lists + 1)
  expect(count('/dashboard')).toBe(2)
})

test('an open detail page refreshes and stops after leaving', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  window.location.hash = '#/tickets/7'
  const { unmount } = render(<App />)
  await screen.findByRole('region', { name: 'Details' })
  const before = api.calls.length
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  expect(api.calls.length).toBe(before + 1)
  unmount()
  await vi.advanceTimersByTimeAsync(120_000)
  expect(api.calls.length).toBe(before + 1)
})

test('a failed refresh shows the errors, keeps the data and recovers', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<App />)
  await screen.findByRole('article')
  await panel().findByText('Total')
  api.on('GET /dashboard', () => problem(500, 'Dashboard is unavailable.'))
  api.on('GET /tickets', () => Promise.reject(new TypeError('Failed to fetch')))
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  expect(await panel().findByText('Dashboard is unavailable.')).toBeVisible()
  expect(panel().getByText('Total')).toBeVisible()
  expect(await screen.findByText(/Cannot reach the server/)).toBeVisible()
  expect(screen.getByRole('article')).toBeVisible()
  api.off('GET /dashboard')
  api.off('GET /tickets')
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
})

test('changing a filter does not show tickets of the previous filter', async () => {
  render(<App />)
  await screen.findByRole('article')
  const wait = deferred()
  api.on('GET /tickets', () => wait.promise)
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'closed')
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
  expect(screen.getByText('Loading tickets…')).toBeVisible()
  wait.resolve(json({ items: [], total: 0, limit: 10, offset: 0 }))
  expect(await screen.findByText('No tickets match these filters.')).toBeVisible()
})

test('a 401 during a refresh returns to the sign-in page', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<App />)
  await screen.findByRole('article')
  api.on('GET /dashboard', () => problem(401, 'Your session has expired. Sign in again.'))
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
})
