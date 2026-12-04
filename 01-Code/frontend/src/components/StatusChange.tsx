import { useState, type FormEvent } from 'react'
import { useSubmit } from '../hooks/useSubmit'
import type { Ticket, TicketStatus } from '../types/ticket'
import { humanise } from './badgeText'
import { FormField } from './FormField'
import { SubmitButton } from './SubmitButton'

export interface StatusChangeProps {
  ticket: Ticket
  onChange: (status: TicketStatus) => Promise<void>
}

export function StatusChange({ ticket, onChange }: StatusChangeProps) {
  const [choice, setChoice] = useState<TicketStatus | null>(null)
  const [message, setMessage] = useState('')
  const { submit, pending, error } = useSubmit()
  const allowed = ticket.allowed_transitions
  const selected = allowed.find((status) => status === choice) ?? allowed[0]

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (selected === undefined) return
    setMessage('')
    const result = await submit(() => onChange(selected))
    if (result === true) setMessage(`Status changed to ${humanise(selected)}.`)
  }

  return (
    <section aria-labelledby="status-heading" className="panel">
      <h2 id="status-heading">Change status</h2>
      <output>{message}</output>
      {error && <p role="alert" className="field-error">{error.detail}</p>}
      {selected === undefined ? (
        <p>This ticket is {humanise(ticket.status)}. No status changes are available.</p>
      ) : (
        <form onSubmit={handleSubmit}>
          <FormField label="New status">
            {(field) => (
              <select
                {...field}
                value={selected}
                onChange={(e) => setChoice(allowed.find((s) => s === e.target.value) ?? null)}
              >
                {allowed.map((status) => <option key={status} value={status}>{humanise(status)}</option>)}
              </select>
            )}
          </FormField>
          <SubmitButton pending={pending} label="Update status" pendingLabel="Updating…" />
        </form>
      )}
    </section>
  )
}
