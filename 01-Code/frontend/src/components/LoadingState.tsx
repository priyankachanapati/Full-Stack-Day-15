export interface LoadingStateProps {
  message?: string
  id?: string
}

export function LoadingState({ message = 'Loading…', id }: LoadingStateProps) {
  return (
    <output id={id} className="state state--loading">
      {message}
    </output>
  )
}
