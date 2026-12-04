import type {
  Comment,
  CommentCreateInput,
  DashboardSummary,
  PaginationState,
  RegisterInput,
  StatusUpdateInput,
  Ticket,
  TicketCreateInput,
  TicketFilters,
  TicketPage,
  Token,
  User,
} from '../types/ticket'
import { request } from './api'

function ticketPath(id: number): string {
  if (!Number.isInteger(id)) {
    throw new Error('Ticket id must be an integer')
  }
  return `/tickets/${id}`
}

export function login(email: string, password: string): Promise<Token> {
  return request<Token>('/token', { method: 'POST', form: { username: email, password } })
}

export function register(input: RegisterInput): Promise<User> {
  return request<User>('/users', { method: 'POST', body: input })
}

export function getMe(signal?: AbortSignal): Promise<User> {
  return request<User>('/users/me', { signal })
}

export function getDashboard(signal?: AbortSignal): Promise<DashboardSummary> {
  return request<DashboardSummary>('/dashboard', { signal })
}

export function listTickets(
  query: TicketFilters & PaginationState,
  signal?: AbortSignal,
): Promise<TicketPage> {
  const params = new URLSearchParams()
  if (query.status !== undefined) params.set('status', query.status)
  if (query.priority !== undefined) params.set('priority', query.priority)
  params.set('limit', String(query.limit))
  params.set('offset', String(query.offset))

  return request<TicketPage>(`/tickets?${params.toString()}`, { signal })
}

export function createTicket(input: TicketCreateInput, signal?: AbortSignal): Promise<Ticket> {
  return request<Ticket>('/tickets', { method: 'POST', body: input, signal })
}

export function getTicket(id: number, signal?: AbortSignal): Promise<Ticket> {
  return request<Ticket>(ticketPath(id), { signal })
}

export function updateTicketStatus(
  id: number,
  input: StatusUpdateInput,
  signal?: AbortSignal,
): Promise<Ticket> {
  return request<Ticket>(`${ticketPath(id)}/status`, { method: 'PATCH', body: input, signal })
}

export function listComments(id: number, signal?: AbortSignal): Promise<Comment[]> {
  return request<Comment[]>(`${ticketPath(id)}/comments`, { signal })
}

export function createComment(
  id: number,
  input: CommentCreateInput,
  signal?: AbortSignal,
): Promise<Comment> {
  return request<Comment>(`${ticketPath(id)}/comments`, { method: 'POST', body: input, signal })
}
