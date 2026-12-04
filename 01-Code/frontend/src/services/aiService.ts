import type { ChatEvent, ChatMessage, Triage, TriageDecisionInput, TriageDecisionResult } from '../types/ticket'
import { request, streamEvents } from './api'

export function requestTriage(ticketId: number, signal?: AbortSignal): Promise<Triage> {
  return request<Triage>(`/tickets/${ticketId}/triage`, { method: 'POST', signal })
}

export function saveTriageDecision(ticketId: number, input: TriageDecisionInput): Promise<TriageDecisionResult> {
  return request<TriageDecisionResult>(`/tickets/${ticketId}/triage/decision`, { method: 'POST', body: input })
}

function isChatEvent(value: unknown): value is ChatEvent {
  if (typeof value !== 'object' || value === null || !('type' in value)) return false
  const { type } = value
  return type === 'delta' || type === 'done' || type === 'error'
}

/** Yields chat events; unknown lines are skipped. */
export async function* streamChat(messages: ChatMessage[], signal?: AbortSignal): AsyncGenerator<ChatEvent> {
  for await (const event of streamEvents('/chat', { messages }, signal)) {
    if (isChatEvent(event)) yield event
  }
}
