import { useState } from 'react'
import { useCoreQuery } from '../hooks/useCoreQuery'
import type { MatchPage } from '../types/core'
import { formatChampion, formatDate, formatPosition } from '../utils/format'
import Badge, { badgeLabel, type BadgeVariant } from '../components/Badge'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import FilterBar, { DEFAULT_FILTERS, type HistoryFilters } from '../components/FilterBar'
import LoadingState from '../components/LoadingState'
import Pagination from '../components/Pagination'

const PAGE_SIZE = 10

function swapBadgeVariant(status: string): BadgeVariant {
  if (status === 'accepted' || status === 'rejected' || status === 'pending' || status === 'none') {
    return status
  }
  return 'unknown'
}

function resultBadgeVariant(win: boolean | null): BadgeVariant {
  if (win === true) return 'win'
  if (win === false) return 'loss'
  return 'unknown'
}

export default function MatchHistoryPage() {
  const [filters, setFilters] = useState<HistoryFilters>(DEFAULT_FILTERS)
  const [page, setPage] = useState(1)

  const payload = {
    page,
    page_size: PAGE_SIZE,
    swap_status: filters.swapStatus,
    result: filters.result,
    position: filters.position || null,
  }
  const { data, error, loading, reload } = useCoreQuery<MatchPage>('matches.list', payload)

  const handleFilters = (next: HistoryFilters) => {
    setFilters(next)
    setPage(1)
  }

  const header = (
    <header className="page__header">
      <h1>Match History</h1>
      <p className="page__subtitle">Every tracked match, with swap outcome and result.</p>
    </header>
  )

  if (error) {
    return (
      <div className="page">
        {header}
        <ErrorState message={error} onRetry={reload} />
      </div>
    )
  }

  const empty = !data || (data.items.length === 0 && page === 1)

  return (
    <div className="page">
      {header}

      <FilterBar value={filters} onChange={handleFilters} />

      {data?.notice ? (
        <p className="notice" role="status">
          {data.notice}
        </p>
      ) : null}

      {loading && !data ? <LoadingState label="Loading matches…" /> : null}

      {data && data.items.length > 0 ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Match ID</th>
                <th scope="col">Date</th>
                <th scope="col">Position</th>
                <th scope="col">Champion</th>
                <th scope="col">Opponent</th>
                <th scope="col">Swap</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((match) => (
                <tr key={match.match_id}>
                  <td className="mono">{match.riot_match_id}</td>
                  <td>{formatDate(match.started_at)}</td>
                  <td>{formatPosition(match.user_position)}</td>
                  <td className="mono">{formatChampion(match.user_champion_id)}</td>
                  <td className="mono">{formatChampion(match.opponent_champion_id)}</td>
                  <td>
                    <Badge variant={swapBadgeVariant(match.swap_status)}>
                      {badgeLabel(swapBadgeVariant(match.swap_status))}
                    </Badge>
                  </td>
                  <td>
                    <Badge variant={resultBadgeVariant(match.player_win)}>
                      {badgeLabel(resultBadgeVariant(match.player_win))}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {empty && !loading ? (
        <EmptyState
          title="No matches yet"
          description="Matches appear here as soon as the tracker records champion select data. Nothing is fabricated — this table only shows real database rows."
        />
      ) : null}

      {data && data.total > 0 && data.items.length === 0 && page > 1 ? (
        <EmptyState
          title="No matches on this page"
          description="Try going back to the previous page or clearing the active filters."
        />
      ) : null}

      <Pagination
        page={page}
        pages={data?.pages ?? 0}
        total={data?.total ?? 0}
        disabled={loading}
        onChange={setPage}
      />
    </div>
  )
}
