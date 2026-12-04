import type { AgentAskResponse, AgentDecisionResult, ChatMessage } from '../types/ticket'
import { request } from './api'

export function askAgent(message: string, history: ChatMessage[], signal?: AbortSignal): Promise<AgentAskResponse> {
  return request<AgentAskResponse>('/agent/ask', { method: 'POST', body: { message, history }, signal })
}

/** The person's own decision. The backend checks that the request is theirs and still pending. */
export function decideAgentAction(actionId: string, decision: 'approve' | 'reject'): Promise<AgentDecisionResult> {
  return request<AgentDecisionResult>(`/agent/actions/${actionId}/decision`, {
    method: 'POST',
    body: { decision, execute: true },
  })
}
