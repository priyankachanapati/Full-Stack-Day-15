import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { getToken } from '../services/session'
import { installFakeApi, problem } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = ''
  localStorage.clear()
  sessionStorage.clear()
  api = installFakeApi(false)
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

async function signIn() {
  await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
  await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

test('shows only the sign-in page and loads nothing without a token', () => {
  render(<App />)
  expect(screen.getByRole('heading', { level: 1, name: 'Sign in' })).toBeVisible()
  expect(api.calls).toHaveLength(0)
})

test('signs in, sends the token with requests and keeps it out of browser storage', async () => {
  render(<App />)
  await signIn()
  expect(await screen.findByRole('article')).toBeVisible()
  expect(api.calls[0]).toMatchObject({
    path: '/token',
    body: 'username=ada%40example.com&password=correct-horse-battery',
    authorization: null,
  })
  expect(api.calls.slice(1).every((c) => c.authorization === 'Bearer test-token')).toBe(true)
  expect(localStorage).toHaveLength(0)
  expect(sessionStorage).toHaveLength(0)
})

test('a wrong password shows the message and stays on the page', async () => {
  api.on('POST /token', () => problem(401, 'Email or password is not correct.'))
  render(<App />)
  await signIn()
  expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is not correct.')
  expect(getToken()).toBeNull()
})

test('registers, then signs in', async () => {
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: 'Create an account instead' }))
  await userEvent.type(screen.getByLabelText('Name'), 'Ada')
  await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
  await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
  await userEvent.click(screen.getByRole('button', { name: 'Create an account' }))
  expect(await screen.findByRole('article')).toBeVisible()
  expect(api.calls.slice(0, 2).map((c) => c.path)).toEqual(['/users', '/token'])
})

test('sign out and an expired session both return to the sign-in page', async () => {
  render(<App />)
  await signIn()
  await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
  expect(screen.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(getToken()).toBeNull()
  api.on('GET /tickets', () => problem(401, 'Your session has expired. Sign in again.'))
  await signIn()
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(getToken()).toBeNull()
})
