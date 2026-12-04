export interface ErrorStateProps {
  message: string
  onRetry?: () => void
  id?: string
}

export function ErrorState({ message, onRetry, id }: ErrorStateProps) {
  return (
    <div id={id} className="state state--error" role="alert">
      <p>{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}
