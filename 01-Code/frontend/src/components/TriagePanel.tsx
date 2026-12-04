import { useState, type FormEvent } from 'react'
import { useSubmit } from '../hooks/useSubmit'
import { useTriage } from '../hooks/useTriage'
import type { Ticket, TicketCategory, TicketPriority, TriageDecision } from '../types/ticket'
import { CATEGORIES, PRIORITIES } from './badgeText'
import { FormField } from './FormField'
import { LoadingState } from './LoadingState'
import { SubmitButton } from './SubmitButton'

export interface TriagePanelProps {
  ticket: Ticket
  onSaved: () => void
}

const DECISION_TEXT: Record<TriageDecision, string> = {
  accepted: 'Saved. You accepted the AI suggestion.',
  edited: 'Saved. You edited the AI suggestion.',
  rejected: 'Saved. You rejected the AI suggestion and triaged manually.',
  manual: 'Saved. Manual triage recorded.',
}

/**
 * The agent's triage form. The AI suggestion is shown next to it and only copied into the form
 * when the agent chooses "Accept suggestion". Only "Save triage" changes the ticket.
 */
export function TriagePanel({ ticket, onSaved }: TriagePanelProps) {
  const { triage, status, error, suggest, save, reset } = useTriage(ticket.id)
  const { submit, pending, error: saveError } = useSubmit()
  const [category, setCategory] = useState<TicketCategory>(ticket.category)
  const [priority, setPriority] = useState<TicketPriority>(ticket.priority)
  const [reply, setReply] = useState('')
  const [rejected, setRejected] = useState(false)
  const [message, setMessage] = useState('')
  const suggestion = status === 'ready' && !rejected ? triage?.suggestion ?? null : null

  function accept() {
    if (!suggestion) return
    setCategory(suggestion.category)
    setPriority(suggestion.priority)
    setReply(suggestion.reply)
    setMessage('Suggestion copied into the form. Review it, edit if needed, then save.')
  }

  function reject() {
    setRejected(true)
    setCategory(ticket.category)
    setPriority(ticket.priority)
    setReply('')
    setMessage('Suggestion rejected. Triage the ticket manually.')
  }

  async function askAgain() {
    setRejected(false)
    setMessage('')
    await suggest()
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setMessage('')
    const result = await submit(async () => {
      const saved = await save({ rejected, category, priority, reply: reply.trim() })
      setMessage(DECISION_TEXT[saved.decision])
    })
    if (result !== true) return
    reset()
    setRejected(false)
    setReply('')
    onSaved()
  }

  return (
    <section aria-labelledby="triage-heading" className="panel">
      <h2 id="triage-heading">Triage</h2>
      <p className="hint">
        The AI can suggest a category, priority and reply. Nothing changes until you save, and your values always win.
      </p>
      <div className="triage-actions">
        <button type="button" onClick={askAgain} aria-disabled={status === 'loading'}>
          {status === 'loading' ? 'Asking the AI…' : triage ? 'Ask the AI again' : 'Suggest with AI'}
        </button>
      </div>
      {status === 'loading' && <LoadingState message="Asking the AI for a suggestion…" />}
      {status === 'unavailable' && triage && (
        <div className="state state--warning" role="alert">
          <p>{triage.message}</p>
          <p className="hint">The form below works without the AI.</p>
        </div>
      )}
      {status === 'error' && error && (
        <div className="state state--error" role="alert">
          <p>{error} You can still triage manually below.</p>
          <button type="button" onClick={askAgain}>Retry</button>
        </div>
      )}
      {suggestion && triage && (
        <aside aria-labelledby="suggestion-heading" className="suggestion">
          <h3 id="suggestion-heading">AI suggestion</h3>
          <dl>
            <dt>Category</dt>
            <dd>{suggestion.category}</dd>
            <dt>Priority</dt>
            <dd>{suggestion.priority}</dd>
            <dt>Reply</dt>
            <dd className="description">{suggestion.reply}</dd>
            <dt>Why</dt>
            <dd>{suggestion.reason}</dd>
            <dt>Confidence</dt>
            <dd>{Math.round(suggestion.confidence * 100)}%</dd>
          </dl>
          <p className="meta">
            {triage.model} · {triage.latency_ms} ms · {triage.usage.input_tokens + triage.usage.output_tokens} tokens
            {triage.pii_masked.emails + triage.pii_masked.phones > 0 &&
              ` · ${triage.pii_masked.emails} email(s) and ${triage.pii_masked.phones} phone number(s) masked before sending`}
          </p>
          <div className="triage-actions">
            <button type="button" className="primary" onClick={accept}>Accept suggestion</button>
            <button type="button" onClick={reject}>Reject suggestion</button>
          </div>
        </aside>
      )}
      <form onSubmit={handleSubmit} noValidate aria-label="Triage decision">
        <output>{message}</output>
        {saveError && <p role="alert" className="field-error">{saveError.detail}</p>}
        <FormField label="Category">
          {(field) => (
            <select {...field} value={category} onChange={(e) => setCategory(CATEGORIES.find((c) => c === e.target.value) ?? 'other')}>
              {CATEGORIES.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          )}
        </FormField>
        <FormField label="Triage priority">
          {(field) => (
            <select {...field} value={priority} onChange={(e) => setPriority(PRIORITIES.find((p) => p === e.target.value) ?? 'medium')}>
              {PRIORITIES.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          )}
        </FormField>
        <FormField
          label="Reply to requester"
          hint="Posted as a comment when you save. Leave empty to post nothing."
          error={saveError?.fieldErrors.reply}
        >
          {(field) => <textarea {...field} rows={4} maxLength={1000} value={reply} onChange={(e) => setReply(e.target.value)} />}
        </FormField>
        <SubmitButton pending={pending} label="Save triage" pendingLabel="Saving…" />
      </form>
    </section>
  )
}
