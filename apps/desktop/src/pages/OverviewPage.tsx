import { useCoreQuery } from '../hooks/useCoreQuery'
import type { OverviewStats } from '../types/core'
import { formatDate, formatPercent, formatPosition, swapStatusLabel } from '../utils/format'
import ChampionLabel from '../components/ChampionLabel'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'
import { t } from '../i18n'

export default function OverviewPage() {
  const { data, error, loading, reload } = useCoreQuery<OverviewStats>('stats.overview')

  if (loading && !data) return <LoadingState label={t('common.loadingOverview')} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const affectedCount = data.matches_with_accepted_swap
  const noSwapCount = data.matches_without_accepted_swap
  const unknownOutcomeCount = data.unknown_swap_outcomes

  return (
    <div className="page">
      <header className="page__header">
        <h1>{t('page.overview')}</h1>
        <p className="page__subtitle">{t('overview.subtitle')}</p>
      </header>

      <section className="stat-grid" aria-label={t('overview.keyStatistics')}>
        <StatCard label={t('overview.totalMatches')} value={String(data.total_matches)} />
        <StatCard label={t('overview.totalRequests')} value={String(data.total_swap_requests)} />
        <StatCard
          label={t('overview.acceptedSwaps')}
          value={String(data.accepted_swaps)}
          tone="positive"
          hint={t(affectedCount === 1 ? 'overview.matchAffected' : 'overview.matchesAffected', { count: affectedCount })}
        />
        <StatCard
          label={t('overview.rejectedSwaps')}
          value={String(data.rejected_swaps)}
          tone="negative"
          hint={
            unknownOutcomeCount > 0
              ? t(unknownOutcomeCount === 1 ? 'overview.oneUnknownOutcome' : 'overview.manyUnknownOutcomes', { count: unknownOutcomeCount })
              : t('overview.noPendingOutcomes')
          }
        />
        <StatCard
          label={t('overview.winRateAccepted')}
          value={formatPercent(data.win_rate_after_accept)}
          tone="positive"
          hint={t(affectedCount === 1 ? 'overview.knownResultMatch' : 'overview.knownResultMatches', { count: affectedCount })}
        />
        <StatCard
          label={t('overview.winRateNoSwap')}
          value={formatPercent(data.win_rate_without_swap)}
          hint={t(noSwapCount === 1 ? 'overview.noSwapMatch' : 'overview.noSwapMatches', { count: noSwapCount })}
        />
        <StatCard label={t('overview.overallWinRate')} value={formatPercent(data.overall_win_rate)} hint={t('overview.record', { wins: data.wins, losses: data.losses })} />
        <StatCard label={t('overview.averageLength')} value={formatDuration(data.average_duration_seconds)} />
        <StatCard
          label={t('overview.incomingAccepted')}
          value={formatPercent(data.incoming_acceptance_rate)}
          hint={t('overview.incomingRequests', { count: data.incoming_swap_requests })}
        />
        <StatCard
          label={t('overview.outgoingAccepted')}
          value={formatPercent(data.outgoing_acceptance_rate)}
          hint={t('overview.outgoingRequests', { count: data.outgoing_swap_requests })}
        />
        <StatCard
          label={t('overview.mostPlayedChampion')}
          value={<ChampionLabel id={data.most_played_champion_id} />}
          hint={t('overview.games', { count: data.most_played_champion_games })}
        />
        <StatCard
          label={t('overview.mostPlayedPosition')}
          value={formatPosition(data.most_played_position)}
          hint={t('overview.games', { count: data.most_played_position_games })}
        />
      </section>

      <section className="panel" aria-label={t('overview.recentMatches')}>
        <h2 className="panel__title">{t('overview.recentMatches')}</h2>
        {data.recent_matches.length ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>{t('history.queue')}</th><th>{t('history.date')}</th><th>{t('history.position')}</th><th>{t('history.champion')}</th><th>{t('history.opponent')}</th><th>{t('overview.duration')}</th><th>{t('history.swap')}</th><th>{t('history.result')}</th></tr></thead>
              <tbody>{data.recent_matches.map((match) => <tr key={match.match_id}>
                <td>{formatDate(match.started_at)}</td><td>{formatPosition(match.user_position)}</td>
                <td><ChampionLabel id={match.user_champion_id} /></td><td><ChampionLabel id={match.opponent_champion_id} /></td>
                <td>{formatDuration(match.duration_seconds ?? 0)}</td><td>{swapStatusLabel(match.swap_status)}</td>
                <td>{match.player_win === true ? t('common.win') : match.player_win === false ? t('common.loss') : t('common.unknown')}</td>
              </tr>)}</tbody>
            </table>
          </div>
        ) : <p className="panel__note">{t('overview.postGameReviews')}</p>}
      </section>

      <section className="panel" aria-label={t('overview.winRateComparison')}>
        <h2 className="panel__title">{t('overview.winRateComparison')}</h2>
        <div className="bar-row">
          <span className="bar-row__label">{t('overview.afterAccepting')}</span>
          <div className="bar-row__track">
            <div
              className="bar-row__fill bar-row__fill--positive"
              style={{ width: `${Math.round(data.win_rate_after_accept * 100)}%` }}
            />
          </div>
          <span className="bar-row__value">{formatPercent(data.win_rate_after_accept)}</span>
        </div>
        <div className="bar-row">
          <span className="bar-row__label">{t('overview.withoutAccepted')}</span>
          <div className="bar-row__track">
            <div
              className="bar-row__fill"
              style={{ width: `${Math.round(data.win_rate_without_swap * 100)}%` }}
            />
          </div>
          <span className="bar-row__value">{formatPercent(data.win_rate_without_swap)}</span>
        </div>
        <p className="panel__note">
          {t('overview.unknownExcluded')}
        </p>
      </section>
    </div>
  )
}

function formatDuration(seconds: number) {
  if (!seconds) return '—'
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}
