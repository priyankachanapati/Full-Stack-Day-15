/** Keeps the access token in memory only: it is never written to browser storage. */
let token: string | null = null
const listeners = new Set<() => void>()

export const getToken = (): string | null => token

export function setToken(next: string | null): void {
  token = next
  for (const listener of listeners) listener()
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
