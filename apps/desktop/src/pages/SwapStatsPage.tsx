import { useCoreQuery } from '../hooks/useCoreQuery'
import type { PositionStats, SwapStats } from '../types/core'
import { formatPercent, formatPosition } from '../utils/format'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'
import { t } from '../i18n'

function WinRateBars({ stats }: { stats: SwapStats }) {
  const rows = [
    { label: t('swaps.whenAccepted'), value: stats.win_rate_when_accepted, tone: 'positive' },
    { label: t('swaps.whenRejected'), value: stats.win_rate_when_rejected, tone: 'negative' },
    { label: t('swaps.noRequests'), value: stats.win_rate_without_requests, tone: '' },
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

  if (loading && !swapQuery.data) return <LoadingState label={t('common.loadingSwapStats')} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  const stats = swapQuery.data
  const positions = positionQuery.data
  if (!stats || !positions) return null

  return (
    <div className="page">
      <header className="page__header">
        <h1>{t('page.swaps')}</h1>
        <p className="page__subtitle">{t('swaps.subtitle')}</p>
      </header>

      <section className="stat-grid" aria-label={t('swaps.requestTotals')}>
        <StatCard label={t('swaps.totalRequests')} value={String(stats.total_requests)} />
        <StatCard label={t('common.accepted')} value={String(stats.accepted)} tone="positive" />
        <StatCard label={t('common.rejected')} value={String(stats.rejected)} tone="negative" />
        <StatCard
          label={t('swaps.unknownOutcomes')}
          value={String(stats.unknown)}
          tone={stats.unknown > 0 ? 'muted' : 'default'}
        />
      </section>

      <section className="panel" aria-label={t('swaps.winRateOutcome')}>
        <h2 className="panel__title">{t('swaps.winRateOutcome')}</h2>
        <WinRateBars stats={stats} />
        <p className="panel__note">
          {t('swaps.groupsDisjoint')}{' '}
          {t('swaps.withAccepted', { count: stats.matches_with_accepted })}{' '}
          {t('swaps.withRejectedOnly', { count: stats.matches_with_rejected_only })}{' '}
          {t('swaps.withoutRequests', { count: stats.matches_without_requests })}
        </p>
      </section>

      <section className="panel" aria-label={t('swaps.positionStatistics')}>
        <h2 className="panel__title">{t('swaps.positionStatistics')}</h2>
        <p className="panel__note">
          {t('swaps.positionNote')}
        </p>
        {positions.items.length === 0 ? (
          <EmptyState
            title={t('swaps.emptyTitle')}
            description={t('swaps.emptyDescription')}
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('swaps.position')}</th>
                  <th scope="col">{t('swaps.requests')}</th>
                  <th scope="col">{t('common.accepted')}</th>
                  <th scope="col">{t('common.rejected')}</th>
                  <th scope="col">{t('swaps.acceptanceRate')}</th>
                  <th scope="col">{t('swaps.winRateAccepted')}</th>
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
