import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { useHashRoute } from './useHashRoute'

function setHash(hash: string): void {
  act(() => {
    window.location.hash = hash
    window.dispatchEvent(new Event('hashchange'))
  })
}

describe('useHashRoute', () => {
  beforeEach(() => {
    window.location.hash = ''
  })

  it('uses the list route for the default hash', () => {
    const { result } = renderHook(() => useHashRoute())

    expect(result.current).toEqual({ name: 'list' })
  })

  it('parses ticket detail routes', () => {
    setHash('#/tickets/7')
    const { result } = renderHook(() => useHashRoute())

    expect(result.current).toEqual({ name: 'detail', id: 7 })
  })

  it('re-renders when the hash changes', () => {
    const { result } = renderHook(() => useHashRoute())

    setHash('#/tickets/7')
    expect(result.current).toEqual({ name: 'detail', id: 7 })

    setHash('#/')
    expect(result.current).toEqual({ name: 'list' })
  })

  it('treats unknown hashes as not found', () => {
    setHash('#/not-a-route')
    const { result } = renderHook(() => useHashRoute())

    expect(result.current).toEqual({ name: 'notFound' })
  })

  it('keeps the same snapshot for an unchanged hash', () => {
    const { result, rerender } = renderHook(() => useHashRoute())
    const snapshot = result.current

    rerender()

    expect(result.current).toBe(snapshot)
  })
})
