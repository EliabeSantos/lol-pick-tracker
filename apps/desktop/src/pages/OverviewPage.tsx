import { useCoreQuery } from '../hooks/useCoreQuery'
import type { OverviewStats } from '../types/core'
import { formatPercent } from '../utils/format'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'

export default function OverviewPage() {
  const { data, error, loading, reload } = useCoreQuery<OverviewStats>('stats.overview')

  if (loading && !data) return <LoadingState label="Loading overview…" />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  return (
    <div className="page">
      <header className="page__header">
        <h1>Overview</h1>
        <p className="page__subtitle">All numbers below are computed from your local match database.</p>
      </header>

      <section className="stat-grid" aria-label="Key statistics">
        <StatCard label="Total matches tracked" value={String(data.total_matches)} />
        <StatCard label="Total swap requests" value={String(data.total_swap_requests)} />
        <StatCard
          label="Accepted swaps"
          value={String(data.accepted_swaps)}
          tone="positive"
          hint={`${data.matches_with_accepted_swap} match${data.matches_with_accepted_swap === 1 ? '' : 'es'} affected`}
        />
        <StatCard
          label="Rejected swaps"
          value={String(data.rejected_swaps)}
          tone="negative"
          hint={
            data.unknown_swap_outcomes > 0
              ? `${data.unknown_swap_outcomes} outcome(s) still unknown`
              : 'No pending outcomes'
          }
        />
        <StatCard
          label="Win rate after accepting swaps"
          value={formatPercent(data.win_rate_after_accept)}
          tone="positive"
          hint={`Over ${data.matches_with_accepted_swap} match${data.matches_with_accepted_swap === 1 ? '' : 'es'} with known results`}
        />
        <StatCard
          label="Win rate without swaps"
          value={formatPercent(data.win_rate_without_swap)}
          hint={`Over ${data.matches_without_accepted_swap} match${data.matches_without_accepted_swap === 1 ? '' : 'es'} without accepted swaps`}
        />
      </section>

      <section className="panel" aria-label="Win rate comparison">
        <h2 className="panel__title">Win rate comparison</h2>
        <div className="bar-row">
          <span className="bar-row__label">After accepting a swap</span>
          <div className="bar-row__track">
            <div
              className="bar-row__fill bar-row__fill--positive"
              style={{ width: `${Math.round(data.win_rate_after_accept * 100)}%` }}
            />
          </div>
          <span className="bar-row__value">{formatPercent(data.win_rate_after_accept)}</span>
        </div>
        <div className="bar-row">
          <span className="bar-row__label">Without accepted swaps</span>
          <div className="bar-row__track">
            <div
              className="bar-row__fill"
              style={{ width: `${Math.round(data.win_rate_without_swap * 100)}%` }}
            />
          </div>
          <span className="bar-row__value">{formatPercent(data.win_rate_without_swap)}</span>
        </div>
        <p className="panel__note">
          Matches whose result is not yet known are excluded from both rates.
        </p>
      </section>
    </div>
  )
}
