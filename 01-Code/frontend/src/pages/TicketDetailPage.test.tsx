import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { deferred, installFakeApi, json, makeTicket, problem } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = '#/tickets/7'
  api = installFakeApi()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const region = (name: string) => within(screen.getByRole('region', { name }))
const sent = (method: string) => api.calls.filter((c) => c.method === method)

async function open() {
  render(<App />)
  await screen.findByRole('heading', { level: 1, name: 'Laptop does not start' })
}

test('shows the ticket, its requester and the empty comment state', async () => {
  await open()
  expect(region('Details').getByText('Blinks twice')).toBeVisible()
  expect(region('Details').getByText('Ada Lovelace')).toBeVisible()
  expect(await screen.findByText('No comments yet.')).toBeVisible()
})

test('offers exactly the transitions the API allows and shows the new status', async () => {
  await open()
  const select = screen.getByLabelText('New status')
  expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['in progress', 'closed'])
  await userEvent.click(screen.getByRole('button', { name: 'Update status' }))
  expect(await screen.findByText('Status changed to in progress.')).toBeVisible()
  await waitFor(() => expect(region('Details').getByText('in progress')).toBeVisible())
  expect(sent('PATCH').map((c) => [c.path, c.body])).toEqual([['/tickets/7/status', { status: 'in_progress' }]])
  expect(within(screen.getByLabelText('New status')).getAllByRole('option').map((o) => o.textContent)).toEqual(['open', 'resolved'])
})

test('a conflict shows the reason and reloads the ticket', async () => {
  await open()
  api.on('PATCH /tickets/7/status', () => {
    api.state.tickets = [makeTicket({ status: 'closed', allowed_transitions: [] })]
    return problem(409, 'Status cannot change from closed to in_progress.')
  })
  await userEvent.click(screen.getByRole('button', { name: 'Update status' }))
  expect(await screen.findByText('Status cannot change from closed to in_progress.')).toBeVisible()
  expect(await screen.findByText(/No status changes are available/)).toBeVisible()
})

test('a status change is sent once', async () => {
  await open()
  const wait = deferred()
  api.on('PATCH /tickets/7/status', () => wait.promise)
  await userEvent.click(screen.getByRole('button', { name: 'Update status' }))
  await userEvent.click(screen.getByRole('button', { name: 'Updating…' }))
  wait.resolve(json(makeTicket()))
  await screen.findByRole('button', { name: 'Update status' })
  expect(sent('PATCH')).toHaveLength(1)
})

test('adds a trimmed comment and shows it', async () => {
  await open()
  await userEvent.type(screen.getByLabelText('Comment'), '  On it ')
  await userEvent.click(screen.getByRole('button', { name: 'Add comment' }))
  expect(await screen.findByText('On it')).toBeVisible()
  expect(screen.getByText('Comment added.')).toBeVisible()
  expect(sent('POST')[0]?.body).toEqual({ body: 'On it' })
  expect(screen.getByLabelText('Comment')).toHaveValue('')
})

test('an empty comment is rejected, and a failed one keeps the text', async () => {
  await open()
  await userEvent.click(screen.getByRole('button', { name: 'Add comment' }))
  expect(screen.getByLabelText('Comment')).toHaveAccessibleDescription(/Comment is required/)
  expect(sent('POST')).toHaveLength(0)
  api.on('POST /tickets/7/comments', () => problem(500, 'An unexpected error occurred.'))
  await userEvent.type(screen.getByLabelText('Comment'), 'Keep me')
  await userEvent.click(screen.getByRole('button', { name: 'Add comment' }))
  expect(await screen.findByText('An unexpected error occurred.')).toBeVisible()
  expect(screen.getByLabelText('Comment')).toHaveValue('Keep me')
})

test('comments can fail and recover without hiding the ticket', async () => {
  api.on('GET /tickets/7/comments', () => problem(500, 'Comments are unavailable.'))
  await open()
  expect(await screen.findByText('Comments are unavailable.')).toBeVisible()
  api.off('GET /tickets/7/comments')
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByText('No comments yet.')).toBeVisible()
})

test('a missing ticket shows the reason and a way back', async () => {
  window.location.hash = '#/tickets/99'
  render(<App />)
  expect(await screen.findByText('Ticket was not found.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to all tickets' })).toHaveAttribute('href', '#/')
})

test("another user's ticket shows the refusal and no details", async () => {
  api.on('GET /tickets/7', () => problem(403, 'You can only use your own tickets.'))
  render(<App />)
  expect(await screen.findByText('You can only use your own tickets.')).toBeVisible()
  expect(screen.queryByRole('region', { name: 'Details' })).not.toBeInTheDocument()
})
