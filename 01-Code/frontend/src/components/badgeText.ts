import type { TicketCategory, TicketPriority } from '../types/ticket'

export function humanise(value: string): string {
  return value.replace(/_/g, ' ')
}

/** The values the API accepts (see docs/ticket-api-openapi.json); shown in this order. */
export const CATEGORIES: TicketCategory[] = ['access', 'hardware', 'software', 'network', 'facilities', 'other']
export const PRIORITIES: TicketPriority[] = ['low', 'medium', 'high']
