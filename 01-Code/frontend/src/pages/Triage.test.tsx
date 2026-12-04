import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { deferred, installFakeApi, json, makeTicket, me, problem } from '../test/fakeApi'
import type { Triage, TriageDecisionInput } from '../types/ticket'

let api: ReturnType<typeof installFakeApi>

const TRIAGE: Triage = {
  request_id: 'a'.repeat(32),
  status: 'ok',
  suggestion: {
    category: 'network',
    priority: 'medium',
    reply: 'Please restart the router and tell us if the light stays red.',
    reason: 'The problem is the connection, not the laptop.',
    confidence: 0.82,
  },
  message: 'AI suggestion ready. Review it: nothing changes until you save.',
  provider: 'groq',
  model: 'openai/gpt-oss-20b',
  prompt_version: 'triage-v1',
  attempts: 1,
  latency_ms: 812,
  usage: { input_tokens: 610, output_tokens: 140 },
  pii_masked: { emails: 1, phones: 0 },
}
const UNAVAILABLE: Triage = {
  ...TRIAGE,
  status: 'unavailable',
  suggestion: null,
  message: 'AI triage is unavailable right now. Triage this ticket manually.',
}

beforeEach(() => {
  window.location.hash = '#/tickets/7'
  api = installFakeApi()
  api.on('GET /users/me', () => json({ ...me, role: 'agent' }))
  api.on('POST /tickets/7/triage', () => json(TRIAGE))
  api.on('POST /tickets/7/triage/decision', ({ body }) => {
    const input = body as TriageDecisionInput
    const decision = input.request_id === undefined ? 'manual' : input.rejected ? 'rejected' : 'edited'
    const ticket = makeTicket({ category: input.category, priority: input.priority })
    api.state.tickets = [ticket]
    return json({ request_id: input.request_id ?? 'b'.repeat(32), decision, ticket, comment_id: input.reply ? 1 : null })
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const panel = () => within(screen.getByRole('region', { name: 'Triage' }))
const suggestionBox = () => within(screen.getByRole('complementary', { name: 'AI suggestion' }))
const decisions = () => api.calls.filter((c) => c.path === '/tickets/7/triage/decision').map((c) => c.body)
const triageCalls = () => api.calls.filter((c) => c.path === '/tickets/7/triage')

async function open() {
  render(<App />)
  return within(await screen.findByRole('region', { name: 'Triage' }))
}

test('employees do not see the triage panel', async () => {
  api.off('GET /users/me')
  render(<App />)
  await screen.findByRole('heading', { level: 1, name: 'Laptop does not start' })
  await waitFor(() => expect(api.calls.some((c) => c.path === '/users/me')).toBe(true))
  expect(screen.queryByRole('region', { name: 'Triage' })).toBeNull()
})

test('shows the suggestion with loading state, and does not change the form by itself', async () => {
  const wait = deferred()
  api.on('POST /tickets/7/triage', () => wait.promise)
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  expect(triage.getByText('Asking the AI for a suggestion…')).toBeVisible()
  expect(triage.getByRole('button', { name: 'Asking the AI…' })).toHaveAttribute('aria-disabled', 'true')
  wait.resolve(json(TRIAGE))

  const box = await screen.findByRole('complementary', { name: 'AI suggestion' })
  expect(within(box).getByText('network')).toBeVisible()
  expect(within(box).getByText('medium')).toBeVisible()
  expect(within(box).getByText(TRIAGE.suggestion!.reply)).toBeVisible()
  expect(within(box).getByText('82%')).toBeVisible()
  expect(within(box).getByText(/1 email\(s\) and 0 phone number\(s\) masked/)).toBeVisible()
  // The ticket's own values stay in the form until the agent accepts.
  expect(triage.getByLabelText('Category')).toHaveValue('hardware')
  expect(triage.getByLabelText('Triage priority')).toHaveValue('high')
  expect(triage.getByLabelText('Reply to requester')).toHaveValue('')
  expect(decisions()).toEqual([])
})

test('accept copies the suggestion into the form; save sends it with the request id', async () => {
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  await userEvent.click(suggestionBox().getByRole('button', { name: 'Accept suggestion' }))
  expect(triage.getByLabelText('Category')).toHaveValue('network')
  expect(triage.getByLabelText('Triage priority')).toHaveValue('medium')
  expect(triage.getByLabelText('Reply to requester')).toHaveValue(TRIAGE.suggestion!.reply)
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(decisions()).toEqual([
    { request_id: TRIAGE.request_id, rejected: false, category: 'network', priority: 'medium', reply: TRIAGE.suggestion!.reply },
  ])
  // The fake server answers "edited" for any non-rejected AI decision; the page shows what the server decided.
  expect(await triage.findByText('Saved. You edited the AI suggestion.')).toBeVisible()
  await waitFor(() => expect(within(screen.getByRole('region', { name: 'Details' })).getByText('network')).toBeVisible())
})

test('the agent can edit the suggested category, priority and reply before saving', async () => {
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  await userEvent.click(suggestionBox().getByRole('button', { name: 'Accept suggestion' }))
  await userEvent.selectOptions(triage.getByLabelText('Category'), 'access')
  await userEvent.selectOptions(triage.getByLabelText('Triage priority'), 'high')
  const reply = triage.getByLabelText('Reply to requester')
  await userEvent.clear(reply)
  await userEvent.type(reply, 'I reset your access; try again.')
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(decisions()).toEqual([
    { request_id: TRIAGE.request_id, rejected: false, category: 'access', priority: 'high', reply: 'I reset your access; try again.' },
  ])
})

test('rejecting hides the suggestion, keeps the ticket values and records a rejection', async () => {
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  await userEvent.click(suggestionBox().getByRole('button', { name: 'Accept suggestion' }))
  await userEvent.click(suggestionBox().getByRole('button', { name: 'Reject suggestion' }))
  expect(screen.queryByRole('complementary', { name: 'AI suggestion' })).toBeNull()
  expect(triage.getByText('Suggestion rejected. Triage the ticket manually.')).toBeVisible()
  expect(triage.getByLabelText('Category')).toHaveValue('hardware')
  expect(triage.getByLabelText('Reply to requester')).toHaveValue('')
  await userEvent.selectOptions(triage.getByLabelText('Category'), 'software')
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(decisions()).toEqual([
    { request_id: TRIAGE.request_id, rejected: true, category: 'software', priority: 'high', reply: '' },
  ])
  expect(await triage.findByText('Saved. You rejected the AI suggestion and triaged manually.')).toBeVisible()
})

test('when the AI is unavailable the message is clear and manual triage still saves', async () => {
  api.on('POST /tickets/7/triage', () => json(UNAVAILABLE))
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  expect(await triage.findByText(UNAVAILABLE.message)).toBeVisible()
  expect(screen.queryByRole('complementary', { name: 'AI suggestion' })).toBeNull()
  await userEvent.selectOptions(triage.getByLabelText('Category'), 'facilities')
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(decisions()).toEqual([
    { request_id: TRIAGE.request_id, rejected: false, category: 'facilities', priority: 'high', reply: '' },
  ])
})

test('manual triage works without asking the AI at all', async () => {
  const triage = await open()
  await userEvent.selectOptions(triage.getByLabelText('Category'), 'network')
  await userEvent.type(triage.getByLabelText('Reply to requester'), 'Looking into it.')
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(decisions()).toEqual([{ rejected: false, category: 'network', priority: 'high', reply: 'Looking into it.' }])
  expect(await triage.findByText('Saved. Manual triage recorded.')).toBeVisible()
  expect(triageCalls()).toEqual([])
})

test('a server or network error shows a message, keeps the form, and Retry asks again', async () => {
  api.on('POST /tickets/7/triage', () => problem(500, 'An unexpected error occurred.'))
  const triage = await open()
  await userEvent.click(triage.getByRole('button', { name: 'Suggest with AI' }))
  expect(await triage.findByText(/An unexpected error occurred\. You can still triage manually below\./)).toBeVisible()
  expect(triage.getByRole('button', { name: 'Save triage' })).toBeVisible()
  api.on('POST /tickets/7/triage', () => json(TRIAGE))
  await userEvent.click(triage.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByRole('complementary', { name: 'AI suggestion' })).toBeVisible()
  expect(triageCalls()).toHaveLength(2)
})

test('repeated clicks while waiting send only one AI request', async () => {
  const wait = deferred()
  api.on('POST /tickets/7/triage', () => wait.promise)
  const triage = await open()
  const button = triage.getByRole('button', { name: 'Suggest with AI' })
  await userEvent.click(button)
  await userEvent.click(triage.getByRole('button', { name: 'Asking the AI…' }))
  await userEvent.click(triage.getByRole('button', { name: 'Asking the AI…' }))
  wait.resolve(json(TRIAGE))
  await screen.findByRole('complementary', { name: 'AI suggestion' })
  expect(triageCalls()).toHaveLength(1)
})

test('a failed save shows the error and keeps the values', async () => {
  api.on('POST /tickets/7/triage/decision', () =>
    problem(422, 'Check the listed fields.', [{ field: 'reply', message: 'String should have at most 1000 characters' }]),
  )
  const triage = await open()
  await userEvent.selectOptions(triage.getByLabelText('Category'), 'access')
  await userEvent.click(triage.getByRole('button', { name: 'Save triage' }))
  expect(await triage.findByText('Check the listed fields.')).toBeVisible()
  expect(triage.getByText('String should have at most 1000 characters')).toBeVisible()
  expect(triage.getByLabelText('Category')).toHaveValue('access')
})

test('ticket creation does not depend on the AI being available', async () => {
  window.location.hash = ''
  api.on('POST /tickets/7/triage', () => problem(503, 'AI unavailable'))
  api.on('POST /chat', () => problem(503, 'The AI assistant is not available right now.'))
  render(<App />)
  await userEvent.type(await screen.findByLabelText('Title'), 'Mouse broken')
  await userEvent.type(screen.getByLabelText('Description'), 'Left button')
  await userEvent.click(screen.getByRole('button', { name: 'Create ticket' }))
  expect(await screen.findByText('Ticket created:')).toBeVisible()
  expect(api.calls.filter((c) => c.path.includes('triage') || c.path === '/chat')).toEqual([])
})

test('the ticket details show the category', async () => {
  await open()
  expect(within(screen.getByRole('region', { name: 'Details' })).getByText('hardware')).toBeVisible()
  expect(panel().getByLabelText('Category')).toHaveValue('hardware')
})
