import { t } from '../i18n'
import { formatNumber } from '../utils/format'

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
    <nav className="pagination" aria-label={t('pagination.label')}>
      <button
        type="button"
        className="button"
        disabled={disabled || !hasPrevious}
        onClick={() => onChange(page - 1)}
      >
        {t('common.previous')}
      </button>
      <span className="pagination__info" data-testid="pagination-info">
        {t('pagination.page', {
          page: formatNumber(page),
          pages: formatNumber(Math.max(pages, 1)),
          total: formatNumber(total),
          unit: t(total === 1 ? 'common.match' : 'common.matches'),
        })}
      </span>
      <button
        type="button"
        className="button"
        disabled={disabled || !hasNext}
        onClick={() => onChange(page + 1)}
      >
        {t('common.next')}
      </button>
    </nav>
  )
}
