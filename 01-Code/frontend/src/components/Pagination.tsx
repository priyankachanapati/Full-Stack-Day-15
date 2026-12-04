export interface PaginationProps {
  total: number
  limit: number
  offset: number
  onOffsetChange: (offset: number) => void
}

export function Pagination({ total, limit, offset, onOffsetChange }: PaginationProps) {
  const atStart = offset === 0
  const atEnd = offset + limit >= total

  return (
    <nav className="pagination" aria-label="Pages">
      <button type="button" aria-disabled={atStart} onClick={() => !atStart && onOffsetChange(Math.max(0, offset - limit))}>
        Previous
      </button>
      <button type="button" aria-disabled={atEnd} onClick={() => !atEnd && onOffsetChange(offset + limit)}>
        Next
      </button>
    </nav>
  )
}
