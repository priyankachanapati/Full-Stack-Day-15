import { act, renderHook, waitFor } from '@testing-library/react'
import { ApiError } from '../services/api'
import { useRequest } from './useRequest'

test('goes from loading to success and requests only once', async () => {
  const load = vi.fn<(signal: AbortSignal) => Promise<string>>(async () => 'data')
  const { result } = renderHook(() => useRequest('a', load))
  expect(result.current.status).toBe('loading')
  await waitFor(() => expect(result.current.status).toBe('success'))
  expect(result.current.data).toBe('data')
  await new Promise((done) => setTimeout(done, 20))
  expect(load).toHaveBeenCalledTimes(1)
})

test('reports an error and recovers on reload', async () => {
  const load = vi.fn<(signal: AbortSignal) => Promise<string>>()
  load.mockRejectedValueOnce(new ApiError({ status: 500, title: 'x', detail: 'Broken' })).mockResolvedValue('ok')
  const { result } = renderHook(() => useRequest('a', load))
  await waitFor(() => expect(result.current.error?.detail).toBe('Broken'))
  act(() => result.current.reload())
  expect(result.current.error).toBeNull()
  await waitFor(() => expect(result.current.data).toBe('ok'))
})

test('a key change aborts and ignores the old request', async () => {
  const signals: AbortSignal[] = []
  const finish: ((value: string) => void)[] = []
  const load = (signal: AbortSignal) => {
    signals.push(signal)
    return new Promise<string>((resolve) => finish.push(resolve))
  }
  const { result, rerender, unmount } = renderHook(({ key }) => useRequest(key, load), { initialProps: { key: 'a' } })
  rerender({ key: 'b' })
  expect(signals[0]?.aborted).toBe(true)
  await act(async () => finish[1]?.('new'))
  await act(async () => finish[0]?.('old'))
  expect(result.current.data).toBe('new')
  unmount()
  expect(signals[1]?.aborted).toBe(true)
})

test('keeps previous data only when asked', async () => {
  const load = async () => 'data'
  for (const keep of [true, false]) {
    const { result } = renderHook(() => useRequest('a', load, keep))
    await waitFor(() => expect(result.current.status).toBe('success'))
    act(() => result.current.reload())
    expect(result.current.data).toBe(keep ? 'data' : undefined)
    await waitFor(() => expect(result.current.status).toBe('success'))
  }
})

test("'same-key' keeps data during a reload but not for another key", async () => {
  const load = async () => 'data'
  const { result, rerender } = renderHook(({ key }) => useRequest(key, load, 'same-key'), { initialProps: { key: 'a' } })
  await waitFor(() => expect(result.current.status).toBe('success'))
  act(() => result.current.reload())
  expect(result.current.data).toBe('data')
  await waitFor(() => expect(result.current.status).toBe('success'))
  rerender({ key: 'b' })
  expect(result.current.data).toBeUndefined()
  await waitFor(() => expect(result.current.status).toBe('success'))
})
