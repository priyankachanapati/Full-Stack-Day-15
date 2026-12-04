import { useState, type FormEvent, type RefObject } from 'react'
import { ErrorState } from '../components/ErrorState'
import { FormField } from '../components/FormField'
import { LoadingState } from '../components/LoadingState'
import { PendingCommentCard } from '../components/PendingCommentCard'
import { ToolActivity } from '../components/ToolActivity'
import { useTicketAgent } from '../hooks/useTicketAgent'

export interface TicketAgentPageProps {
  headingRef: RefObject<HTMLHeadingElement | null>
}

const MAX_LENGTH = 1000
const EXAMPLES = ['What is the status of my laptop ticket?', 'Show my open tickets', 'Draft a comment asking for an update']
const STATUS_NOTE: Record<string, string> = {
  limit_reached: 'Stopped at the step limit.',
  failed: 'The assistant could not finish.',
}

export function TicketAgentPage({ headingRef }: TicketAgentPageProps) {
  const { turns, busy, error, ask, decide, clear } = useTicketAgent()
  const [draft, setDraft] = useState('')
  const [fieldError, setFieldError] = useState<string | undefined>()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const text = draft.trim()
    if (!text) return setFieldError('Write a question first.')
    if (text.length > MAX_LENGTH) return setFieldError(`Use at most ${MAX_LENGTH} characters.`)
    setFieldError(undefined)
    if (busy === null) {
      setDraft('')
      await ask(text)
    }
  }

  return (
    <>
      <title>Ticket Assistant – Support tickets</title>
      <h1 ref={headingRef} tabIndex={-1}>Ticket Assistant</h1>
      <section aria-labelledby="agent-heading" className="panel">
        <h2 id="agent-heading">Ask about your tickets</h2>
        <p className="hint">
          An AI agent looks up tickets with read-only tools and only sees what you may see. It can draft a comment, but a
          comment is added only after you approve it here. Examples: {EXAMPLES.join(' · ')}
        </p>
        {turns.length > 0 && (
          <ol className="chat-log" aria-label="Ticket Assistant conversation" aria-live="polite">
            {turns.map((turn) => (
              <li key={turn.reply.trace_id} className="agent-turn">
                <p className="from-user"><span className="who">You</span>{turn.question}</p>
                <div className="from-assistant">
                  <span className="who">Ticket Assistant</span>
                  {STATUS_NOTE[turn.reply.status] && <strong className="ended">{STATUS_NOTE[turn.reply.status]} </strong>}
                  {turn.reply.answer}
                </div>
                {turn.reply.pending_action && (
                  <PendingCommentCard
                    action={turn.reply.pending_action}
                    decision={turn.decision}
                    busy={busy !== null}
                    onDecide={(decision) => void decide(turn.reply.pending_action!.id, decision)}
                  />
                )}
                <ToolActivity calls={turn.decision?.tool_calls ?? turn.reply.tool_calls} traceId={turn.reply.trace_id} />
              </li>
            ))}
          </ol>
        )}
        {busy === 'asking' && <LoadingState message="The assistant is working…" />}
        {busy === 'deciding' && <LoadingState message="Saving your decision…" />}
        {error && <ErrorState message={error} />}
        <form onSubmit={handleSubmit} noValidate aria-label="Ask the Ticket Assistant">
          <FormField label="Your question" hint={`Up to ${MAX_LENGTH} characters`} error={fieldError}>
            {(field) => <textarea {...field} rows={2} value={draft} onChange={(e) => setDraft(e.target.value)} />}
          </FormField>
          <div className="chat-controls">
            <button type="submit" className="primary" aria-disabled={busy !== null}>
              {busy === 'asking' ? 'Working…' : 'Ask'}
            </button>
            {turns.length > 0 && <button type="button" onClick={clear}>Clear conversation</button>}
          </div>
        </form>
      </section>
    </>
  )
}
