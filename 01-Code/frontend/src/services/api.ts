import { getToken, setToken } from './session'

export interface ApiErrorInit {
  status: number
  title: string
  detail: string
  fieldErrors?: Record<string, string>
}

export class ApiError extends Error {
  readonly status: number
  readonly title: string
  readonly detail: string
  readonly fieldErrors: Record<string, string>

  constructor(init: ApiErrorInit) {
    super(init.detail)
    this.name = 'ApiError'
    this.status = init.status
    this.title = init.title
    this.detail = init.detail
    this.fieldErrors = init.fieldErrors ?? {}
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH'
  body?: unknown
  form?: Record<string, string>
  signal?: AbortSignal
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function readString(value: unknown): string | undefined {
  return typeof value === 'string' ? value : undefined
}

function readFieldErrors(value: unknown): Record<string, string> {
  const fieldErrors: Record<string, string> = {}
  if (!Array.isArray(value)) return fieldErrors

  for (const item of value) {
    if (!isRecord(item)) continue
    const field = readString(item.field)
    const message = readString(item.message)
    if (field !== undefined && message !== undefined) {
      fieldErrors[field] = message
    }
  }
  return fieldErrors
}

function buildUrl(path: string): string {
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? ''
  return `${baseUrl.replace(/\/+$/, '')}${path}`
}

function buildInit(options: RequestOptions): RequestInit {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const init: RequestInit = { method: options.method ?? 'GET', headers }

  const token = getToken()
  if (token !== null) headers.Authorization = `Bearer ${token}`
  if (options.form !== undefined) {
    init.body = new URLSearchParams(options.form)
  }
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(options.body)
  }
  if (options.signal !== undefined) {
    init.signal = options.signal
  }
  return init
}

async function readJson(response: Response): Promise<{ hasJson: boolean; payload: unknown }> {
  try {
    const payload: unknown = await response.json()
    return { hasJson: true, payload }
  } catch {
    return { hasJson: false, payload: undefined }
  }
}

function problemError(response: Response, hasJson: boolean, payload: unknown): ApiError {
  const problem = hasJson && isRecord(payload) ? payload : undefined
  const fallback = response.statusText || `Request failed (${response.status})`

  return new ApiError({
    status: response.status,
    title: readString(problem?.title) ?? fallback,
    detail: readString(problem?.detail) ?? fallback,
    fieldErrors: problem === undefined ? {} : readFieldErrors(problem.errors),
  })
}

function networkError(): ApiError {
  const detail = 'Cannot reach the server. Check that the API is running, then try again.'
  return new ApiError({ status: 0, title: 'Network error', detail })
}

export function isAbortError(error: unknown): error is { name: string } {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  if (!import.meta.env.VITE_API_BASE_URL) {
    throw new ApiError({ status: 0, title: 'Configuration error', detail: 'VITE_API_BASE_URL is not set.', fieldErrors: {} })
  }
  let response: Response
  try {
    response = await fetch(buildUrl(path), buildInit(options))
  } catch (error: unknown) {
    if (isAbortError(error)) throw error
    throw networkError()
  }

  const { hasJson, payload } = await readJson(response)
  if (response.status === 401 && getToken() !== null) setToken(null)
  if (!response.ok) {
    throw problemError(response, hasJson, payload)
  }
  if (!hasJson) {
    throw new ApiError({
      status: response.status,
      title: 'Invalid response',
      detail: 'The API response was not valid JSON.',
      fieldErrors: {},
    })
  }

  // The OpenAPI contract defines the JSON shape for each endpoint.
  return payload as T
}

function interrupted(): ApiError {
  return new ApiError({
    status: 0,
    title: 'Stream interrupted',
    detail: 'The answer was interrupted. Check your connection and try again.',
  })
}

/** POSTs JSON and yields each line of a newline-delimited JSON response as soon as it arrives. */
export async function* streamEvents(path: string, body: unknown, signal?: AbortSignal): AsyncGenerator<unknown> {
  if (!import.meta.env.VITE_API_BASE_URL) {
    throw new ApiError({ status: 0, title: 'Configuration error', detail: 'VITE_API_BASE_URL is not set.' })
  }
  let response: Response
  try {
    response = await fetch(buildUrl(path), buildInit({ method: 'POST', body, signal }))
  } catch (error: unknown) {
    if (isAbortError(error)) throw error
    throw networkError()
  }
  if (!response.ok || response.body === null) {
    const { hasJson, payload } = await readJson(response)
    if (response.status === 401 && getToken() !== null) setToken(null)
    throw problemError(response, hasJson, payload)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      let end = buffer.indexOf('\n')
      while (end >= 0) {
        const line = buffer.slice(0, end).trim()
        buffer = buffer.slice(end + 1)
        if (line) yield JSON.parse(line) as unknown
        end = buffer.indexOf('\n')
      }
      if (done) break
    }
    if (buffer.trim()) yield JSON.parse(buffer) as unknown
  } catch (error: unknown) {
    if (isAbortError(error)) throw error
    throw interrupted()
  } finally {
    reader.cancel().catch(() => undefined)
  }
}
