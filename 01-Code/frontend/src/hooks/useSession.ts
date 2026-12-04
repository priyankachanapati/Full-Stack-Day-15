import { useCallback, useSyncExternalStore } from 'react'
import { getMe, login, register } from '../services/ticketService'
import { getToken, setToken, subscribe } from '../services/session'
import type { RegisterInput } from '../types/ticket'

export function useSession() {
  const signedIn = useSyncExternalStore(subscribe, getToken) !== null

  const signIn = useCallback(async (email: string, password: string) => {
    setToken((await login(email, password)).access_token)
  }, [])

  const signUp = useCallback(
    async (input: RegisterInput) => {
      await register(input)
      await signIn(input.email, input.password)
    },
    [signIn],
  )

  const signOut = useCallback(() => setToken(null), [])

  return { signedIn, signIn, signUp, signOut, loadUser: getMe }
}
