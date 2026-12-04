import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { installFakeApi, ndjsonStream, problem } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>
let streams: ReturnType<typeof ndjsonStream>[]

beforeEach(() => {
  window.location.hash = '#/assistant'
  api = installFakeApi()
  streams = []
  api.on('POST /chat', ({ signal }) => {
    const stream = ndjsonStream(signal)
    streams.push(stream)
    return stream.response
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const chats = () => api.calls.filter((c) => c.path === '/chat')
const log = () => within(screen.getByRole('list', { name: 'Conversation' }))
const done = { type: 'done', request_id: 'r', usage: { input_tokens: 20, output_tokens: 5 } }

async function ask(text: string) {
  await userEvent.type(await screen.findByLabelText('Your question'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
}

test('the assistant is reachable from the navigation', async () => {
  window.location.hash = ''
  render(<App />)
  await userEvent.click(await screen.findByRole('link', { name: 'Assistant' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Help-desk assistant' })).toBeVisible()
})

test('the answer appears piece by piece while it streams', async () => {
  render(<App />)
  await ask('My VPN drops')
  expect(log().getByText('My VPN drops')).toBeVisible()
  expect(await screen.findByText('The assistant is thinking…')).toBeVisible()
  expect(screen.getByRole('list', { name: 'Conversation' })).toHaveAttribute('aria-busy', 'true')

  streams[0]!.send({ type: 'delta', text: 'Restart ' })
  expect(await log().findByText(/^Restart/)).toBeVisible()
  expect(screen.queryByText('The assistant is thinking…')).toBeNull()
  streams[0]!.send({ type: 'delta', text: 'the VPN client.' })
  expect(await log().findByText(/Restart the VPN client\./)).toBeVisible()
  streams[0]!.send(done)
  streams[0]!.end()
  expect(await screen.findByRole('button', { name: 'Send' })).not.toHaveAttribute('aria-disabled', 'true')
  expect(chats()[0]!.body).toEqual({ messages: [{ role: 'user', content: 'My VPN drops' }] })
})

test('sending is blocked while an answer streams, and the history is sent next time', async () => {
  render(<App />)
  await ask('First')
  const send = await screen.findByRole('button', { name: 'Answering…' })
  expect(send).toHaveAttribute('aria-disabled', 'true')
  await userEvent.type(screen.getByLabelText('Your question'), 'Second')
  await userEvent.click(send)
  await userEvent.click(send)
  expect(chats()).toHaveLength(1)
  expect(screen.getByLabelText('Your question')).toHaveValue('Second') // not lost

  streams[0]!.send({ type: 'delta', text: 'One.' })
  streams[0]!.send(done)
  streams[0]!.end()
  await userEvent.click(await screen.findByRole('button', { name: 'Send' }))
  await waitFor(() => expect(chats()).toHaveLength(2))
  expect(chats()[1]!.body).toEqual({
    messages: [
      { role: 'user', content: 'First' },
      { role: 'assistant', content: 'One.' },
      { role: 'user', content: 'Second' },
    ],
  })
})

test('an error event keeps the partial answer, marks it and Retry asks again without it', async () => {
  render(<App />)
  await ask('Printer?')
  streams[0]!.send({ type: 'delta', text: 'Check the' })
  streams[0]!.send({ type: 'error', message: 'The answer was interrupted. Please try again.' })
  streams[0]!.end()
  expect(await screen.findByText('The answer was interrupted. Please try again.')).toBeVisible()
  expect(log().getByText('This answer was interrupted.')).toBeVisible()
  expect(log().getByText(/Check the/)).toBeVisible()

  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await waitFor(() => expect(chats()).toHaveLength(2))
  expect(chats()[1]!.body).toEqual({ messages: [{ role: 'user', content: 'Printer?' }] })
  streams[1]!.send({ type: 'delta', text: 'Check the paper tray.' })
  streams[1]!.send(done)
  streams[1]!.end()
  expect(await log().findByText('Check the paper tray.')).toBeVisible()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(log().queryByText(/Check the$/)).toBeNull()
})

test('a broken connection during streaming is reported as interrupted', async () => {
  render(<App />)
  await ask('Wi-Fi?')
  streams[0]!.send({ type: 'delta', text: 'Move closer' })
  await log().findByText(/Move closer/)
  streams[0]!.breakConnection()
  expect(await screen.findByText(/The answer was interrupted\. Check your connection/)).toBeVisible()
  expect(log().getByText('This answer was interrupted.')).toBeVisible()
})

test('a 503 before streaming shows the server message and no empty answer', async () => {
  api.on('POST /chat', () => problem(503, 'The AI assistant is not available right now. Try again later.'))
  render(<App />)
  await ask('Hello')
  expect(await screen.findByText('The AI assistant is not available right now. Try again later.')).toBeVisible()
  expect(log().getAllByRole('listitem')).toHaveLength(1) // only the question
  expect(screen.getByRole('button', { name: 'Retry' })).toBeVisible()
})

test('Stop ends the stream and keeps what arrived', async () => {
  render(<App />)
  await ask('Long answer please')
  streams[0]!.send({ type: 'delta', text: 'Part one' })
  await log().findByText(/Part one/)
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(await log().findByText('Stopped.')).toBeVisible()
  expect(chats()[0]!.signal?.aborted).toBe(true)
  expect(screen.getByRole('button', { name: 'Send' })).not.toHaveAttribute('aria-disabled', 'true')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('Clear conversation removes the messages', async () => {
  render(<App />)
  await ask('Hi')
  streams[0]!.send({ type: 'delta', text: 'Hello!' })
  streams[0]!.send(done)
  streams[0]!.end()
  await log().findByText('Hello!')
  await userEvent.click(screen.getByRole('button', { name: 'Clear conversation' }))
  expect(screen.queryByRole('list', { name: 'Conversation' })).toBeNull()
})

test('an empty question is not sent', async () => {
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Send' }))
  expect(screen.getByText('Write a question first.')).toBeVisible()
  expect(chats()).toEqual([])
})
