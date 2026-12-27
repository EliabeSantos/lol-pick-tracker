import { useCoreQuery } from '../hooks/useCoreQuery'
import type { OverviewStats } from '../types/core'
import { formatDate, formatNumber, formatPercent, formatPosition, formatQueue, swapStatusLabel } from '../utils/format'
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

  const acceptedHasResults = data.known_results_with_accepted_swap > 0
  const noAcceptedHasResults = data.known_results_without_accepted_swap > 0
  const delta = data.win_rate_after_accept - data.win_rate_without_swap
  const deltaPoints = Math.round(Math.abs(delta) * 1000) / 10
  const deltaText = !acceptedHasResults || !noAcceptedHasResults
    ? t('overview.comparisonUnavailable')
    : delta > 0.0005
      ? t('overview.pointsHigher', { value: formatNumber(deltaPoints) })
      : delta < -0.0005
        ? t('overview.pointsLower', { value: formatNumber(deltaPoints) })
        : t('overview.sameRate')

  const recentMatches = data.recent_matches
  const secondaryStats = (
    <section className="stat-grid overview-secondary-grid" aria-label={t('overview.keyStatistics')}>
      <StatCard label={t('overview.totalMatches')} value={String(data.total_matches)} />
      <StatCard label={t('overview.totalRequests')} value={String(data.total_swap_requests)} />
      <StatCard
        label={t('overview.acceptedSwaps')}
        value={String(data.accepted_swaps)}
        tone="positive"
        hint={t(data.matches_with_accepted_swap === 1 ? 'overview.matchAffected' : 'overview.matchesAffected', { count: data.matches_with_accepted_swap })}
      />
      <StatCard
        label={t('overview.rejectedSwaps')}
        value={String(data.rejected_swaps)}
        tone="negative"
        hint={
          data.unknown_swap_outcomes > 0
            ? t(data.unknown_swap_outcomes === 1 ? 'overview.oneUnknownOutcome' : 'overview.manyUnknownOutcomes', { count: data.unknown_swap_outcomes })
            : t('overview.noPendingOutcomes')
        }
      />
      <StatCard
        label={t('overview.winRateAccepted')}
        value={acceptedHasResults ? formatPercent(data.win_rate_after_accept) : '—'}
        tone="positive"
        hint={t(data.known_results_with_accepted_swap === 1 ? 'overview.knownResultMatch' : 'overview.knownResultMatches', { count: data.known_results_with_accepted_swap })}
      />
      <StatCard
        label={t('overview.winRateNoSwap')}
        value={noAcceptedHasResults ? formatPercent(data.win_rate_without_swap) : '—'}
        hint={t(data.known_results_without_accepted_swap === 1 ? 'overview.noSwapMatch' : 'overview.noSwapMatches', { count: data.known_results_without_accepted_swap })}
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
        hint={t(data.most_played_champion_games === 1 ? 'overview.game' : 'overview.games', { count: data.most_played_champion_games })}
      />
      <StatCard
        label={t('overview.mostPlayedPosition')}
        value={formatPosition(data.most_played_position)}
        hint={t(data.most_played_position_games === 1 ? 'overview.game' : 'overview.games', { count: data.most_played_position_games })}
      />
    </section>
  )

  return (
    <div className="page page--overview">
      <header className="page__header">
        <div>
          <h1>{t('page.overview')}</h1>
          <p className="page__subtitle">{t('overview.subtitle')}</p>
        </div>
        <span className="page__source-status" role="status">{t('app.localData')}</span>
      </header>

      <section className="panel impact-board" aria-labelledby="overview-impact-title" data-testid="swap-impact-summary">
        <div className="impact-board__heading">
          <div>
            <h2 id="overview-impact-title">{t('overview.winRateComparison')}</h2>
            <p>{t('overview.impactSummary')}</p>
          </div>
          <span className="impact-board__delta" aria-live="polite">{deltaText}</span>
        </div>

        <div className="impact-board__groups">
          <article className="impact-group impact-group--accepted">
            <div className="impact-group__meta">
              <span className="impact-group__label">{t('overview.afterAccepting')}</span>
              <span className="impact-group__sample">{t('overview.sampleMatches', { count: data.known_results_with_accepted_swap })}</span>
            </div>
            <strong className="impact-group__value" data-testid="impact-rate-accepted">
              {acceptedHasResults ? formatPercent(data.win_rate_after_accept) : '—'}
            </strong>
            <div className="impact-group__track" aria-hidden="true">
              <span style={{ width: `${acceptedHasResults ? Math.min(100, Math.max(0, data.win_rate_after_accept * 100)) : 0}%` }} />
            </div>
          </article>

          <div className="impact-board__versus" aria-hidden="true">{t('review.vs')}</div>

          <article className="impact-group impact-group--comparison">
            <div className="impact-group__meta">
              <span className="impact-group__label">{t('overview.withoutAccepted')}</span>
              <span className="impact-group__sample">{t('overview.sampleMatches', { count: data.known_results_without_accepted_swap })}</span>
            </div>
            <strong className="impact-group__value" data-testid="impact-rate-no-swap">
              {noAcceptedHasResults ? formatPercent(data.win_rate_without_swap) : '—'}
            </strong>
            <div className="impact-group__track" aria-hidden="true">
              <span style={{ width: `${noAcceptedHasResults ? Math.min(100, Math.max(0, data.win_rate_without_swap * 100)) : 0}%` }} />
            </div>
          </article>
        </div>

        <p className="panel__note impact-board__note">{t('overview.unknownExcluded')}</p>
      </section>

      <section className="panel overview-recent" aria-label={t('overview.recentMatches')}>
        <div className="section-heading">
          <div>
            <h2>{t('overview.recentMatches')}</h2>
            <p>{t('overview.recentMatchesHint')}</p>
          </div>
          <span className="section-heading__count">{formatNumber(recentMatches.length)}</span>
        </div>
        {recentMatches.length ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('history.queue')}</th>
                  <th scope="col">{t('history.date')}</th>
                  <th scope="col">{t('history.position')}</th>
                  <th scope="col">{t('history.champion')}</th>
                  <th scope="col">{t('history.opponent')}</th>
                  <th scope="col">{t('overview.duration')}</th>
                  <th scope="col">{t('history.swap')}</th>
                  <th scope="col">{t('history.result')}</th>
                </tr>
              </thead>
              <tbody>
                {recentMatches.map((match) => (
                  <tr key={match.match_id}>
                    <td>{formatQueue(match.queue_id)}</td>
                    <td>{formatDate(match.started_at)}</td>
                    <td>{formatPosition(match.user_position)}</td>
                    <td><ChampionLabel id={match.user_champion_id} /></td>
                    <td><ChampionLabel id={match.opponent_champion_id} /></td>
                    <td>{formatDuration(match.duration_seconds ?? 0)}</td>
                    <td>{swapStatusLabel(match.swap_status)}</td>
                    <td>{match.player_win === true ? t('common.win') : match.player_win === false ? t('common.loss') : t('common.unknown')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="panel__note">{t('overview.postGameReviews')}</p>}
      </section>

      <details className="overview-secondary">
        <summary>{t('overview.showAllStatistics')}</summary>
        <p className="overview-secondary__note">{t('overview.secondaryNote')}</p>
        {secondaryStats}
      </details>
    </div>
  )
}

function formatDuration(seconds: number) {
  if (!seconds) return '—'
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}
