import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError, streamEvents } from './api'
import { getToken, setToken } from './session'

function chunked(...parts: string[]): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const part of parts) controller.enqueue(encoder.encode(part))
      controller.close()
    },
  })
  return new Response(body, { status: 200 })
}

async function collect(iterable: AsyncIterable<unknown>): Promise<unknown[]> {
  const items: unknown[] = []
  for await (const item of iterable) items.push(item)
  return items
}

beforeEach(() => {
  vi.stubEnv('VITE_API_BASE_URL', 'https://api.example.test')
  setToken('token')
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

test('lines split across network chunks are joined before parsing', async () => {
  const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
    chunked('{"type":"delta","te', 'xt":"Hel"}\n{"type":"delta","text":"lo"}\n{"type":', '"done"}'),
  )
  vi.stubGlobal('fetch', fetchMock)
  expect(await collect(streamEvents('/chat', { messages: [] }))).toEqual([
    { type: 'delta', text: 'Hel' },
    { type: 'delta', text: 'lo' },
    { type: 'done' },
  ])
  const [url, init] = fetchMock.mock.calls[0]!
  expect(url).toBe('https://api.example.test/chat')
  expect(init?.method).toBe('POST')
  expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer token')
})

test('an error status becomes an ApiError and a 401 signs the user out', async () => {
  const body = JSON.stringify({ type: '/problems/x', title: 'Not signed in', status: 401, detail: 'Sign in to continue.' })
  vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockResolvedValue(new Response(body, { status: 401 })))
  await expect(collect(streamEvents('/chat', {}))).rejects.toMatchObject({ status: 401, detail: 'Sign in to continue.' })
  expect(getToken()).toBeNull()
})

test('a network failure before the response is a friendly ApiError', async () => {
  vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockRejectedValue(new TypeError('Failed to fetch')))
  const error = await collect(streamEvents('/chat', {})).catch((e: unknown) => e)
  expect(error).toBeInstanceOf(ApiError)
  expect((error as ApiError).detail).toMatch(/Cannot reach the server/)
})
