interface PaginationProps {
  page: number
  pages: number
  total: number
  disabled?: boolean
  onChange: (page: number) => void
}

export default function Pagination({ page, pages, total, disabled = false, onChange }: PaginationProps) {
  if (total === 0) return null
  const hasPrevious = page > 1
  const hasNext = page < pages
  return (
    <nav className="pagination" aria-label="Pagination">
      <button
        type="button"
        className="button"
        disabled={disabled || !hasPrevious}
        onClick={() => onChange(page - 1)}
      >
        Previous
      </button>
      <span className="pagination__info" data-testid="pagination-info">
        Page {page} of {Math.max(pages, 1)} · {total} match{total === 1 ? '' : 'es'}
      </span>
      <button
        type="button"
        className="button"
        disabled={disabled || !hasNext}
        onClick={() => onChange(page + 1)}
      >
        Next
      </button>
    </nav>
  )
}
