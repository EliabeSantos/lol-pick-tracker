import type { ResultFilter, SwapStatusFilter } from '../types/core'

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
    <div className="filter-bar" role="group" aria-label="Match filters">
      <label className="filter-bar__field">
        <span>Position</span>
        <select
          value={value.position}
          onChange={(event) => update({ position: event.target.value })}
          aria-label="Filter by position"
        >
          <option value="">All positions</option>
          {POSITIONS.map((position) => (
            <option key={position} value={position}>
              {position}
            </option>
          ))}
        </select>
      </label>

      <label className="filter-bar__field">
        <span>Swap</span>
        <select
          value={value.swapStatus}
          onChange={(event) => update({ swapStatus: event.target.value as SwapStatusFilter })}
          aria-label="Filter by swap status"
        >
          <option value="any">Any swap status</option>
          <option value="accepted">Accepted</option>
          <option value="rejected">Rejected</option>
          <option value="pending">Pending</option>
          <option value="none">No swap</option>
        </select>
      </label>

      <label className="filter-bar__field">
        <span>Result</span>
        <select
          value={value.result}
          onChange={(event) => update({ result: event.target.value as ResultFilter })}
          aria-label="Filter by result"
        >
          <option value="any">Any result</option>
          <option value="win">Win</option>
          <option value="loss">Loss</option>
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
        Reset
      </button>
    </div>
  )
}
