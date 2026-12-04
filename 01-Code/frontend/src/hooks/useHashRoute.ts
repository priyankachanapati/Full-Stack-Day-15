import { useSyncExternalStore } from 'react'

export type Route =
  | { name: 'list' }
  | { name: 'detail'; id: number }
  | { name: 'assistant' }
  | { name: 'ticketAgent' }
  | { name: 'notFound' }

const listRoute: Route = { name: 'list' }
const notFoundRoute: Route = { name: 'notFound' }
const assistantRoute: Route = { name: 'assistant' }
const ticketAgentRoute: Route = { name: 'ticketAgent' }
const serverRoute: Route = listRoute

let cachedHash: string | undefined
let cachedRoute: Route = listRoute
const listeners = new Set<() => void>()

function currentHash(): string {
  return typeof window === 'undefined' ? '' : window.location.hash
}

function parseRoute(hash: string): Route {
  const path = hash.startsWith('#') ? hash.slice(1) : hash
  if (path === '' || path === '/') return listRoute
  if (path === '/assistant') return assistantRoute
  if (path === '/ticket-assistant') return ticketAgentRoute

  const match = /^\/tickets\/(\d+)$/.exec(path)
  if (match === null) return notFoundRoute

  const idText = match[1]
  if (idText === undefined) return notFoundRoute

  const id = Number(idText)
  return Number.isInteger(id) ? { name: 'detail', id } : notFoundRoute
}

function getSnapshot(): Route {
  const hash = currentHash()
  if (hash !== cachedHash) {
    cachedHash = hash
    cachedRoute = parseRoute(hash)
  }
  return cachedRoute
}

function handleHashChange(): void {
  const hash = currentHash()
  if (hash === cachedHash) return

  cachedHash = hash
  cachedRoute = parseRoute(hash)
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  if (listeners.size === 1 && typeof window !== 'undefined') {
    window.addEventListener('hashchange', handleHashChange)
  }

  return () => {
    listeners.delete(listener)
    if (listeners.size === 0 && typeof window !== 'undefined') {
      window.removeEventListener('hashchange', handleHashChange)
    }
  }
}

function getServerSnapshot(): Route {
  return serverRoute
}

export function useHashRoute(): Route {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot)
}
