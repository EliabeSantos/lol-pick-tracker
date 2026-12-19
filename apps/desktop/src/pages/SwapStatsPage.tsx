import { useCoreQuery } from '../hooks/useCoreQuery'
import type { PositionStats, SwapStats } from '../types/core'
import { formatPercent, formatPosition } from '../utils/format'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'

function WinRateBars({ stats }: { stats: SwapStats }) {
  const rows = [
    { label: 'When the swap was accepted', value: stats.win_rate_when_accepted, tone: 'positive' },
    { label: 'When the swap was rejected', value: stats.win_rate_when_rejected, tone: 'negative' },
    { label: 'Matches with no swap requests', value: stats.win_rate_without_requests, tone: '' },
  ]
  return (
    <div className="bar-list">
      {rows.map((row) => (
        <div className="bar-row" key={row.label}>
          <span className="bar-row__label">{row.label}</span>
          <div className="bar-row__track">
            <div
              className={`bar-row__fill${row.tone ? ` bar-row__fill--${row.tone}` : ''}`}
              style={{ width: `${Math.round(row.value * 100)}%` }}
            />
          </div>
          <span className="bar-row__value">{formatPercent(row.value)}</span>
        </div>
      ))}
    </div>
  )
}

export default function SwapStatsPage() {
  const swapQuery = useCoreQuery<SwapStats>('stats.swaps')
  const positionQuery = useCoreQuery<PositionStats>('stats.positions')

  const loading = swapQuery.loading || positionQuery.loading
  const error = swapQuery.error ?? positionQuery.error
  const reload = () => {
    swapQuery.reload()
    positionQuery.reload()
  }

  if (loading && !swapQuery.data) return <LoadingState label="Loading swap statistics…" />
  if (error) return <ErrorState message={error} onRetry={reload} />
  const stats = swapQuery.data
  const positions = positionQuery.data
  if (!stats || !positions) return null

  return (
    <div className="page">
      <header className="page__header">
        <h1>Swap Statistics</h1>
        <p className="page__subtitle">How often swap requests are accepted, and what happens next.</p>
      </header>

      <section className="stat-grid" aria-label="Swap request totals">
        <StatCard label="Total requests" value={String(stats.total_requests)} />
        <StatCard label="Accepted" value={String(stats.accepted)} tone="positive" />
        <StatCard label="Rejected" value={String(stats.rejected)} tone="negative" />
        <StatCard
          label="Unknown outcomes"
          value={String(stats.unknown)}
          tone={stats.unknown > 0 ? 'muted' : 'default'}
        />
      </section>

      <section className="panel" aria-label="Win rate comparison">
        <h2 className="panel__title">Win rate by swap outcome</h2>
        <WinRateBars stats={stats} />
        <p className="panel__note">
          Groups are disjoint: {stats.matches_with_accepted} match
          {stats.matches_with_accepted === 1 ? '' : 'es'} with an accepted request,{' '}
          {stats.matches_with_rejected_only} with only rejected requests and{' '}
          {stats.matches_without_requests} without any request.
        </p>
      </section>

      <section className="panel" aria-label="Position statistics">
        <h2 className="panel__title">Position-based statistics</h2>
        <p className="panel__note">
          Positions come from the requester of each swap request.
        </p>
        {positions.items.length === 0 ? (
          <EmptyState
            title="No swap data yet"
            description="Position statistics appear once swap requests have been recorded."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Position</th>
                  <th scope="col">Requests</th>
                  <th scope="col">Accepted</th>
                  <th scope="col">Rejected</th>
                  <th scope="col">Acceptance rate</th>
                  <th scope="col">Win rate (accepted)</th>
                </tr>
              </thead>
              <tbody>
                {positions.items.map((item) => (
                  <tr key={item.position ?? 'unknown'}>
                    <td>{formatPosition(item.position)}</td>
                    <td>{item.requests}</td>
                    <td>{item.accepted}</td>
                    <td>{item.rejected}</td>
                    <td>{formatPercent(item.acceptance_rate)}</td>
                    <td>{formatPercent(item.win_rate_when_accepted)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
