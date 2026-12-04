export interface EmptyStateProps {
  message: string
  id?: string
}

export function EmptyState({ message, id }: EmptyStateProps) {
  return (
    <p id={id} className="state state--empty">
      {message}
    </p>
  )
}
