import type { ResultFilter, SwapStatusFilter } from '../types/core'
import { t } from '../i18n'
import { formatPosition } from '../utils/format'

export interface HistoryFilters {
  position: string
  swapStatus: SwapStatusFilter
  result: ResultFilter
}

export const DEFAULT_FILTERS: HistoryFilters = {
  position: '',
  swapStatus: 'any',
  result: 'any',
}

const POSITIONS = ['TOP', 'JUNGLE', 'MID', 'BOTTOM', 'SUPPORT']

interface FilterBarProps {
  value: HistoryFilters
  onChange: (value: HistoryFilters) => void
}

export default function FilterBar({ value, onChange }: FilterBarProps) {
  const update = (patch: Partial<HistoryFilters>) => onChange({ ...value, ...patch })

  return (
    <div className="filter-bar" role="group" aria-label={t('filters.label')}>
      <label className="filter-bar__field">
        <span>{t('filters.position')}</span>
        <select
          value={value.position}
          onChange={(event) => update({ position: event.target.value })}
          aria-label={t('filters.position')}
        >
          <option value="">{t('filters.allPositions')}</option>
          {POSITIONS.map((position) => (
            <option key={position} value={position}>
              {formatPosition(position)}
            </option>
          ))}
        </select>
      </label>

      <label className="filter-bar__field">
        <span>{t('filters.swap')}</span>
        <select
          value={value.swapStatus}
          onChange={(event) => update({ swapStatus: event.target.value as SwapStatusFilter })}
          aria-label={t('filters.filterSwap')}
        >
          <option value="any">{t('filters.anySwap')}</option>
          <option value="accepted">{t('common.accepted')}</option>
          <option value="rejected">{t('common.rejected')}</option>
          <option value="pending">{t('common.pending')}</option>
          <option value="none">{t('common.noSwap')}</option>
        </select>
      </label>

      <label className="filter-bar__field">
        <span>{t('filters.result')}</span>
        <select
          value={value.result}
          onChange={(event) => update({ result: event.target.value as ResultFilter })}
          aria-label={t('filters.filterResult')}
        >
          <option value="any">{t('filters.anyResult')}</option>
          <option value="win">{t('common.win')}</option>
          <option value="loss">{t('common.loss')}</option>
        </select>
      </label>

      <button
        type="button"
        className="button button--ghost"
        onClick={() => onChange(DEFAULT_FILTERS)}
        disabled={
          value.position === '' && value.swapStatus === 'any' && value.result === 'any'
        }
      >
        {t('common.reset')}
      </button>
    </div>
  )
}
