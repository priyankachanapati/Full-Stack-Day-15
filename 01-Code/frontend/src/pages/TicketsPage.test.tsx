import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { deferred, installFakeApi, json, makeTicket, problem } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = ''
  api = installFakeApi()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const posts = () => api.calls.filter((c) => c.method === 'POST')
const lists = () => api.calls.filter((c) => c.path.startsWith('/tickets?')).map((c) => c.path)

async function fillForm(title: string, description: string) {
  if (title) await userEvent.type(screen.getByLabelText('Title'), title)
  if (description) await userEvent.type(screen.getByLabelText('Description'), description)
  await userEvent.click(screen.getByRole('button', { name: /Create ticket|Creating/ }))
}

test('shows loading, then tickets with status, priority, requester and a link', async () => {
  const wait = deferred()
  api.on('GET /tickets', () => wait.promise)
  render(<App />)
  expect(screen.getByText('Loading tickets…')).toBeVisible()
  wait.resolve(json({ items: [makeTicket({ status: 'in_progress' })], total: 1, limit: 10, offset: 0 }))
  const card = within(await screen.findByRole('article'))
  expect(card.getByRole('link', { name: 'Laptop does not start' })).toHaveAttribute('href', '#/tickets/7')
  expect(card.getByText('in progress')).toBeVisible()
  expect(card.getByText('high')).toBeVisible()
  expect(card.getByText(/Ada Lovelace/)).toBeVisible()
})

test('empty list and empty filter result have different messages', async () => {
  api.state.tickets = []
  render(<App />)
  expect(await screen.findByText('No tickets yet. Create the first one.')).toBeVisible()
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'closed')
  expect(await screen.findByText('No tickets match these filters.')).toBeVisible()
})

test('API down shows an error and Retry recovers', async () => {
  api.on('GET /tickets', () => Promise.reject(new TypeError('Failed to fetch')))
  render(<App />)
  expect(await screen.findByText(/Cannot reach the server/)).toBeVisible()
  api.off('GET /tickets')
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByRole('article')).toBeVisible()
})

test('filters are sent to the API and reset paging', async () => {
  api.on('GET /tickets', ({ path }) => {
    const offset = Number(new URLSearchParams(path.split('?')[1]).get('offset'))
    return json({ items: [makeTicket({ id: 100 + offset, title: `Ticket at ${offset}` })], total: 25, limit: 10, offset })
  })
  render(<App />)
  await screen.findByText('Ticket at 0')
  const previous = screen.getByRole('button', { name: 'Previous' })
  expect(previous).toHaveAttribute('aria-disabled', 'true')
  await userEvent.click(previous)
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await screen.findByText('Ticket at 10')
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'in_progress')
  await screen.findByText('Ticket at 0')
  await userEvent.selectOptions(screen.getByLabelText('Priority filter'), 'high')
  await waitFor(() => expect(lists().at(-1)).toBe('/tickets?status=in_progress&priority=high&limit=10&offset=0'))
  expect(lists().filter((p) => p === '/tickets?limit=10&offset=0')).toHaveLength(1)
})

test('an older, slower response does not replace a newer one', async () => {
  const slow = deferred()
  api.on('GET /tickets', ({ path }) =>
    path.includes('status=open') ? slow.promise : json({ items: [makeTicket({ title: 'Newest' })], total: 1, limit: 10, offset: 0 }))
  render(<App />)
  await screen.findByText('Newest')
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'open')
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'closed')
  await screen.findByText('Newest')
  slow.resolve(json({ items: [makeTicket({ title: 'Outdated' })], total: 1, limit: 10, offset: 0 }))
  await new Promise((done) => setTimeout(done, 20))
  expect(screen.queryByText('Outdated')).not.toBeInTheDocument()
})

test('client validation shows messages, moves focus and sends nothing', async () => {
  render(<App />)
  await fillForm('  ab ', '')
  const title = screen.getByLabelText('Title')
  expect(title).toHaveFocus()
  expect(title).toBeInvalid()
  expect(title).toHaveAccessibleDescription(/Title needs at least 3 characters/)
  expect(screen.getByLabelText('Description')).toHaveAccessibleDescription(/Description is required/)
  expect(posts()).toHaveLength(0)
})

test('creates a trimmed ticket once, reports it, clears the form and reloads the list', async () => {
  const wait = deferred()
  render(<App />)
  await screen.findByRole('article')
  api.on('POST /tickets', () => wait.promise)
  await fillForm('  New mouse ', ' Broken wheel ')
  const button = screen.getByRole('button', { name: 'Creating…' })
  expect(button).toHaveAttribute('aria-disabled', 'true')
  expect(button).toHaveFocus()
  await userEvent.click(button)
  await userEvent.type(screen.getByLabelText('Title'), '{Enter}')
  const before = lists().length
  wait.resolve(json(makeTicket({ id: 8, title: 'New mouse' }), 201))
  expect(await screen.findByRole('link', { name: 'New mouse' })).toHaveAttribute('href', '#/tickets/8')
  expect(posts().map((c) => c.body)).toEqual([
    { title: 'New mouse', description: 'Broken wheel', priority: 'medium' },
  ])
  expect(screen.getByLabelText('Title')).toHaveValue('')
  await waitFor(() => expect(lists().length).toBe(before + 1))
})

test('server field errors are shown on the field and the input is kept', async () => {
  api.on('POST /tickets', () => problem(422, 'Check the listed fields.', [{ field: 'title', message: 'Title is not allowed' }]))
  render(<App />)
  await fillForm('Forbidden', 'Text')
  expect(await screen.findByText('Check the listed fields.')).toBeVisible()
  const title = screen.getByLabelText('Title')
  expect(title).toHaveAccessibleDescription(/Title is not allowed/)
  expect(title).toHaveFocus()
  expect(title).toHaveValue('Forbidden')
  const wait = deferred()
  api.on('POST /tickets', () => wait.promise)
  await userEvent.click(screen.getByRole('button', { name: 'Create ticket' }))
  expect(title).toBeValid()
  expect(screen.queryByText('Title is not allowed')).not.toBeInTheDocument()
})
