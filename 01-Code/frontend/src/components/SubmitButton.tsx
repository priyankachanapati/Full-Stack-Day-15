export interface SubmitButtonProps {
  pending: boolean
  label: string
  pendingLabel: string
}

/** Stays focusable while saving; useSubmit ignores repeated submissions. */
export function SubmitButton({ pending, label, pendingLabel }: SubmitButtonProps) {
  return (
    <button type="submit" className="primary" aria-disabled={pending}>
      {pending ? pendingLabel : label}
    </button>
  )
}
