import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, request } from './api'

const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(body: unknown, init?: ResponseInit): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
}

async function rejected(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error: unknown) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('Expected the request to reject')
}

describe('request with API base URL', () => {
  beforeEach(() => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.example.test')
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockReset()
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it('parses JSON successes from the configured base URL', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }))

    await expect(request<{ ok: boolean }>('/users')).resolves.toEqual({ ok: true })
    expect(fetchMock).toHaveBeenCalledWith(
      'https://api.example.test/users',
      expect.objectContaining({ method: 'GET', headers: { Accept: 'application/json' } }),
    )
  })

  it('maps Problem Details and field errors to ApiError', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(
        {
          type: 'about:validation',
          title: 'Validation error',
          status: 422,
          detail: 'Check the ticket fields',
          errors: [
            { field: 'title', message: 'Title is required' },
            { field: 'priority', message: 'Unknown priority' },
          ],
        },
        { status: 422, statusText: 'Unprocessable Entity' },
      ),
    )

    const error = await rejected(request('/tickets', { method: 'POST', body: { title: '' } }))

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      title: 'Validation error',
      detail: 'Check the ticket fields',
      fieldErrors: { title: 'Title is required', priority: 'Unknown priority' },
    })
    expect(error.message).toBe('Check the ticket fields')

    const init = fetchMock.mock.calls[0]?.[1]
    expect(init).toMatchObject({
      method: 'POST',
      body: JSON.stringify({ title: '' }),
    })
  })

  it('falls back to the status text when the error body is not JSON', async () => {
    fetchMock.mockResolvedValue(
      new Response('down', { status: 503, statusText: 'Service Unavailable' }),
    )

    const error = await rejected(request('/users'))

    expect(error.status).toBe(503)
    expect(error.title).toBe('Service Unavailable')
    expect(error.detail).toBe('Service Unavailable')
    expect(error.fieldErrors).toEqual({})
  })

  it('wraps network failures in a readable ApiError', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    const error = await rejected(request('/users'))

    expect(error.status).toBe(0)
    expect(error.title).toBe('Network error')
    expect(error.detail).toContain('Cannot reach the server')
  })

  it('rethrows abort errors untouched', async () => {
    const abortError = new DOMException('Aborted', 'AbortError')
    fetchMock.mockRejectedValue(abortError)

    await expect(request('/users')).rejects.toBe(abortError)
  })
})

describe('request without API base URL', () => {
  beforeEach(() => {
    // Set VITE_API_BASE_URL to empty string so the check triggers
    vi.stubEnv('VITE_API_BASE_URL', '')
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockReset()
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it('throws ApiError when VITE_API_BASE_URL is not set', async () => {
    const error = await rejected(request('/users'))
    expect(error).toBeInstanceOf(ApiError)
    expect(error.detail).toBe('VITE_API_BASE_URL is not set.')
  })
})