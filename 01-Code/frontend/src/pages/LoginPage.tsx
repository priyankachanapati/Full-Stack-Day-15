import { useState, type FormEvent } from 'react'
import { FormField } from '../components/FormField'
import { SubmitButton } from '../components/SubmitButton'
import { useSubmit } from '../hooks/useSubmit'
import type { RegisterInput } from '../types/ticket'

export interface LoginPageProps {
  onSignIn: (email: string, password: string) => Promise<void>
  onSignUp: (input: RegisterInput) => Promise<void>
}

export function LoginPage({ onSignIn, onSignUp }: LoginPageProps) {
  const [registering, setRegistering] = useState(false)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { submit, pending, error } = useSubmit()
  const title = registering ? 'Create an account' : 'Sign in'

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    await submit(() => (registering ? onSignUp({ name, email, password }) : onSignIn(email, password)))
  }

  return (
    <div className="narrow">
      <title>{`${title} – Support tickets`}</title>
      <h1>{title}</h1>
      <form onSubmit={handleSubmit} className="panel">
        {error && <p role="alert" className="field-error">{error.detail}</p>}
        {registering && (
          <FormField label="Name" error={error?.fieldErrors.name}>
            {(field) => (
              <input {...field} required maxLength={100} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
            )}
          </FormField>
        )}
        <FormField label="Email" error={error?.fieldErrors.email}>
          {(field) => (
            <input {...field} type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />
          )}
        </FormField>
        <FormField label="Password" hint={registering ? '12 to 128 characters' : undefined} error={error?.fieldErrors.password}>
          {(field) => (
            <input
              {...field}
              type="password"
              required
              minLength={registering ? 12 : undefined}
              maxLength={128}
              autoComplete={registering ? 'new-password' : 'current-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </FormField>
        <SubmitButton pending={pending} label={title} pendingLabel="Please wait…" />
      </form>
      <button type="button" onClick={() => setRegistering((value) => !value)}>
        {registering ? 'I already have an account' : 'Create an account instead'}
      </button>
    </div>
  )
}
