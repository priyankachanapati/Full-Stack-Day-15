import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { deferred, installFakeApi, json, problem } from '../test/fakeApi'
import type { AgentAskResponse, AgentToolCall } from '../types/ticket'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = '#/ticket-assistant'
  api = installFakeApi()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const ACTION = 'a'.repeat(32)
const DECISION = `POST /agent/actions/${ACTION}/decision`

function call(changes: Partial<AgentToolCall>): AgentToolCall {
  return {
    tool: 'search_tickets',
    source: 'agent',
    status: 'ok',
    approval: 'not_required',
    wrote: false,
    duration_ms: 3,
    error: null,
    arguments: { query: 'laptop' },
    created_at: '2026-12-04T10:00:00Z',
    ...changes,
  }
}

function reply(changes: Partial<AgentAskResponse> = {}): AgentAskResponse {
  return {
    trace_id: 'f'.repeat(32),
    status: 'answered',
    answer: 'Ticket #7 Laptop does not start is in progress.',
    pending_action: null,
    tool_calls: [call({}), call({ tool: 'get_ticket', arguments: { ticket_id: 7 } }), call({ tool: 'agent_run' })],
    error_kind: null,
    ...changes,
  }
}

const pending = reply({
  status: 'approval_required',
  answer: 'I prepared a comment for ticket #7. It has NOT been added.',
  pending_action: {
    id: ACTION,
    ticket_id: 7,
    ticket_title: 'Laptop does not start',
    body: 'Could you share an update, please?',
    status: 'pending',
    expires_at: '2026-12-04T10:10:00Z',
  },
  tool_calls: [call({ tool: 'add_comment', status: 'paused', approval: 'requested', arguments: { ticket_id: 7 } })],
})

async function ask(text: string) {
  await userEvent.type(await screen.findByLabelText('Your question'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
}

const asks = () => api.calls.filter((c) => c.path === '/agent/ask')
const decisions = () => api.calls.filter((c) => c.path.startsWith('/agent/actions/'))

test('the Ticket Assistant is in the navigation', async () => {
  window.location.hash = ''
  render(<App />)
  await userEvent.click(await screen.findByRole('link', { name: 'Ticket Assistant' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Ticket Assistant' })).toBeVisible()
})

test('a question shows the answer and the tool activity of its trace', async () => {
  api.on('POST /agent/ask', () => json(reply()))
  render(<App />)
  await ask('What is the status of my laptop ticket?')
  expect(await screen.findByText(/is in progress/)).toBeVisible()
  expect(asks()[0]!.body).toEqual({ message: 'What is the status of my laptop ticket?', history: [] })
  expect(asks()[0]!.authorization).toBe('Bearer test-token')
  await userEvent.click(screen.getByText(/Tool activity \(2\)/))
  const table = screen.getByRole('table')
  expect(within(table).getByText('search_tickets')).toBeVisible()
  expect(within(table).getByText('{"ticket_id":7}')).toBeVisible()
  expect(within(table).queryByText('agent_run')).toBeNull()
})

test('a follow-up question sends the earlier turn as history', async () => {
  api.on('POST /agent/ask', () => json(reply()))
  render(<App />)
  await ask('Find my laptop ticket')
  await screen.findByText(/is in progress/)
  api.on('POST /agent/ask', () => json(reply({ trace_id: 'e'.repeat(32), answer: 'Summary.' })))
  await ask('Summarize this ticket')
  await screen.findByText('Summary.')
  expect(asks()[1]!.body).toEqual({
    message: 'Summarize this ticket',
    history: [
      { role: 'user', content: 'Find my laptop ticket' },
      { role: 'assistant', content: 'Ticket #7 Laptop does not start is in progress.' },
    ],
  })
})

test('a proposed comment is shown and written only after Approve', async () => {
  api.on('POST /agent/ask', () => json(pending))
  api.on(DECISION, () =>
    json({
      action_id: ACTION,
      trace_id: pending.trace_id,
      status: 'executed',
      comment_id: 12,
      message: 'The comment was added to the ticket.',
      tool_calls: [
        ...pending.tool_calls,
        call({ tool: 'approval_decision', source: 'human', approval: 'approved' }),
        call({ tool: 'add_comment', source: 'app-approval', approval: 'approved', wrote: true }),
      ],
    }),
  )
  render(<App />)
  await ask('Add a comment asking for an update on ticket 7')
  const card = await screen.findByRole('region', { name: 'Approve this comment?' })
  expect(within(card).getByText('Could you share an update, please?')).toBeVisible()
  expect(within(card).getByText('Nothing has been written. The comment is added only if you approve it.')).toBeVisible()
  expect(decisions()).toHaveLength(0)

  await userEvent.click(within(card).getByRole('button', { name: 'Approve and add comment' }))
  expect(await within(card).findByText(/The comment was added to the ticket\. \(comment #12\)/)).toBeVisible()
  expect(decisions()[0]!.body).toEqual({ decision: 'approve', execute: true })
  expect(within(card).queryByRole('button', { name: 'Approve and add comment' })).toBeNull()
})

test('Reject sends a rejection and nothing is written', async () => {
  api.on('POST /agent/ask', () => json(pending))
  api.on(DECISION, () =>
    json({
      action_id: ACTION,
      trace_id: pending.trace_id,
      status: 'rejected',
      comment_id: null,
      message: 'The comment was rejected; nothing written.',
      tool_calls: pending.tool_calls,
    }),
  )
  render(<App />)
  await ask('Add a comment asking for an update')
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  expect(await screen.findByText('The comment was rejected; nothing written.')).toBeVisible()
  expect(decisions()[0]!.body).toEqual({ decision: 'reject', execute: true })
})

test('a refused decision shows the server message', async () => {
  api.on('POST /agent/ask', () => json(pending))
  api.on(DECISION, () => problem(409, 'This request is already expired.'))
  render(<App />)
  await ask('Add a comment')
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and add comment' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This request is already expired.')
  expect(screen.getByRole('button', { name: 'Approve and add comment' })).toBeVisible()
})

test('refused tool calls and step limits are visible', async () => {
  api.on('POST /agent/ask', () =>
    json(
      reply({
        status: 'limit_reached',
        answer: 'I stopped because this request needed more steps than I am allowed (6 steps).',
        tool_calls: [call({ tool: 'add_comment', status: 'denied', approval: 'missing', error: 'the person did not ask' })],
      }),
    ),
  )
  render(<App />)
  await ask('Summarize ticket 9')
  expect(await screen.findByText('Stopped at the step limit.')).toBeVisible()
  await userEvent.click(screen.getByText(/Tool activity \(1\)/))
  expect(screen.getByText('refused')).toBeVisible()
  expect(screen.getByText(/the person did not ask/)).toBeVisible()
})

test('errors, validation and one request at a time', async () => {
  const slow = deferred()
  api.on('POST /agent/ask', () => slow.promise)
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask' }))
  expect(await screen.findByText('Write a question first.')).toBeVisible()
  await ask('Show my open tickets')
  expect(await screen.findByText('The assistant is working…')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Working…' })).toHaveAttribute('aria-disabled', 'true')
  await userEvent.type(screen.getByLabelText('Your question'), 'again')
  await userEvent.click(screen.getByRole('button', { name: 'Working…' }))
  expect(asks()).toHaveLength(1)
  slow.resolve(problem(503, 'The Ticket Assistant is not configured on this server.'))
  expect(await screen.findByRole('alert')).toHaveTextContent('not configured')
  await waitFor(() => expect(screen.getByRole('button', { name: 'Ask' })).not.toHaveAttribute('aria-disabled', 'true'))
})
