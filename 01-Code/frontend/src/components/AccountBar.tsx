import { useRequest } from '../hooks/useRequest'
import type { User } from '../types/ticket'

export interface AccountBarProps {
  loadUser: (signal: AbortSignal) => Promise<User>
  onSignOut: () => void
}

export function AccountBar({ loadUser, onSignOut }: AccountBarProps) {
  const { data: user } = useRequest('me', loadUser)

  return (
    <div className="account">
      {user && <span>{user.name} ({user.role})</span>}
      <button type="button" onClick={onSignOut}>Sign out</button>
    </div>
  )
}
