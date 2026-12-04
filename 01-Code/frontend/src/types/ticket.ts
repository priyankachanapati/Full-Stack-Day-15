export type TicketStatus = 'open' | 'in_progress' | 'resolved' | 'closed'
export type TicketPriority = 'low' | 'medium' | 'high'
export type TicketCategory = 'access' | 'hardware' | 'software' | 'network' | 'facilities' | 'other'

export interface Ticket {
  id: number
  title: string
  description: string
  status: TicketStatus
  priority: TicketPriority
  category: TicketCategory
  requester_id: number
  requester_name: string
  due_at: string
  is_overdue: boolean
  allowed_transitions: TicketStatus[]
  created_at: string
  updated_at: string
}

export interface DashboardSummary {
  total: number
  open: number
  in_progress: number
  resolved: number
  closed: number
  overdue: number
  sla_hours: Record<TicketPriority, number>
}

export interface TicketPage {
  items: Ticket[]
  total: number
  limit: number
  offset: number
}

export interface Comment {
  id: number
  ticket_id: number
  author_id: number
  author_name: string
  body: string
  created_at: string
}

export interface User {
  id: number
  name: string
  email: string
  role: 'employee' | 'agent'
}

export interface RegisterInput {
  name: string
  email: string
  password: string
}

export interface Token {
  access_token: string
  token_type: string
  expires_in: number
}

export interface TicketCreateInput {
  title: string
  description: string
  priority?: TicketPriority
  category?: TicketCategory
}

export interface CommentCreateInput {
  body: string
}

export interface StatusUpdateInput {
  status: TicketStatus
}

export interface FieldError {
  field: string
  message: string
}

export interface ProblemDetails {
  type: string
  title: string
  status: number
  detail: string
  errors?: FieldError[]
}

export interface TicketFilters {
  status?: TicketStatus
  priority?: TicketPriority
}

export interface PaginationState {
  limit: number
  offset: number
}

export interface TriageSuggestion {
  category: TicketCategory
  priority: TicketPriority
  reply: string
  reason: string
  confidence: number
}

export interface Triage {
  request_id: string
  status: 'ok' | 'unavailable'
  suggestion: TriageSuggestion | null
  message: string
  provider: string
  model: string
  prompt_version: string
  attempts: number
  latency_ms: number
  usage: { input_tokens: number; output_tokens: number }
  pii_masked: { emails: number; phones: number }
}

export type TriageDecision = 'accepted' | 'edited' | 'rejected' | 'manual'

export interface TriageDecisionInput {
  request_id?: string
  rejected: boolean
  category: TicketCategory
  priority: TicketPriority
  reply: string
}

export interface TriageDecisionResult {
  request_id: string
  decision: TriageDecision
  ticket: Ticket
  comment_id: number | null
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export type ChatEvent =
  | { type: 'delta'; text: string }
  | { type: 'done'; request_id: string; usage: { input_tokens: number; output_tokens: number } }
  | { type: 'error'; message: string }

// Day 15: Ticket Assistant agent (shapes from the OpenAPI contract)
export interface AgentToolCall {
  tool: string
  source: string
  status: string
  approval: string
  wrote: boolean
  duration_ms: number
  error: string | null
  arguments: Record<string, unknown>
  created_at: string
}

export interface AgentPendingAction {
  id: string
  ticket_id: number
  ticket_title: string
  body: string
  status: string
  expires_at: string
}

export type AgentStatus = 'answered' | 'approval_required' | 'limit_reached' | 'failed'

export interface AgentAskResponse {
  trace_id: string
  status: AgentStatus
  answer: string
  pending_action: AgentPendingAction | null
  tool_calls: AgentToolCall[]
  error_kind: string | null
}

export interface AgentDecisionResult {
  action_id: string
  trace_id: string
  status: 'approved' | 'rejected' | 'executed' | 'failed'
  comment_id: number | null
  message: string
  tool_calls: AgentToolCall[]
}
