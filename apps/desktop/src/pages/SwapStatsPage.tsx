import { useCoreQuery } from '../hooks/useCoreQuery'
import type {
  DraftStats,
  PositionStats,
  SwapLanePickImpact,
  SwapLaneMatchReport,
  SwapStats,
} from '../types/core'
import { formatNumber, formatPercent, formatPosition } from '../utils/format'
import ChampionLabel from '../components/ChampionLabel'
import { championInfo, useGameData } from '../services/gameData'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'
import {
  CheckpointLineChart,
  ConfidenceIntervalChart,
  GroupedRateChart,
  LineRateChart,
  RequestMixChart,
  VerticalRateChart,
} from '../components/StatisticsCharts'
import { t, type TranslationKey } from '../i18n'

function LaneImpactCell({ value, samples }: { value: number | null; samples: number }) {
  if (value === null) return <span className="cell-placeholder">—</span>
  const sign = value > 0 ? '+' : ''
  const tone = value > 0 ? 'positive' : value < 0 ? 'negative' : 'neutral'
  return (
    <span className="lane-impact-cell">
      <strong className={`lane-impact-cell__value lane-impact-cell__value--${tone}`}>
        {sign}{formatNumber(value)}
      </strong>
      <small>{t('stats.impactSamples', { count: samples })}</small>
    </span>
  )
}

function LaneWinRateCell({ item }: { item: SwapLanePickImpact }) {
  return (
    <span className="lane-impact-cell">
      <strong>{formatPercent(item.win_rate)}</strong>
      <small>{formatPercent(item.win_rate_ci_low)}–{formatPercent(item.win_rate_ci_high)} · {t('stats.confidenceInterval')}</small>
    </span>
  )
}

function LaneGoldLeadCell({ item }: { item: SwapLanePickImpact }) {
  if (item.gold_lead_rate_15 === null) return <span className="cell-placeholder">—</span>
  return (
    <span className="lane-impact-cell">
      <strong>{formatPercent(item.gold_lead_rate_15)}</strong>
      <small>
        {formatPercent(item.gold_lead_ci_low_15)}–{formatPercent(item.gold_lead_ci_high_15)} · {t('stats.confidenceInterval')} · {t('stats.impactSamples', { count: item.gold_lead_samples })}
      </small>
    </span>
  )
}

const SWAP_PICK_TIMING_KEYS: Record<SwapLanePickImpact['timing'], TranslationKey> = {
  ally_after: 'stats.allyAfterEnemy',
  same_phase: 'stats.samePhase',
  ally_before: 'stats.allyBeforeEnemy',
}

const SWAP_OUTCOME_KEYS: Record<SwapLanePickImpact['swap_outcome'], TranslationKey> = {
  accepted: 'stats.swapAccepted',
  rejected: 'stats.swapRejected',
}

const QUEUE_LABEL_KEYS: Record<number, TranslationKey> = {
  400: 'stats.queueDraft',
  420: 'stats.queueSoloDuo',
  430: 'stats.queueBlind',
  440: 'stats.queueFlex',
  450: 'stats.queueAram',
}

const WEEKDAY_LABEL_KEYS: Record<number, TranslationKey> = {
  0: 'stats.weekdayMonday',
  1: 'stats.weekdayTuesday',
  2: 'stats.weekdayWednesday',
  3: 'stats.weekdayThursday',
  4: 'stats.weekdayFriday',
  5: 'stats.weekdaySaturday',
  6: 'stats.weekdaySunday',
}

function hourLabel(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

function checkpointAverages(
  matches: SwapLaneMatchReport[],
  metric: 'gold' | 'cs' | 'xp',
) {
  return ([10, 15, 20] as const).map((minute) => {
    const valueFor = (row: SwapLaneMatchReport) => {
      if (metric === 'gold') return minute === 10 ? row.gold_diff_10 : minute === 15 ? row.gold_diff_15 : row.gold_diff_20
      if (metric === 'cs') return minute === 10 ? row.cs_diff_10 : minute === 15 ? row.cs_diff_15 : row.cs_diff_20
      return minute === 10 ? row.xp_diff_10 : minute === 15 ? row.xp_diff_15 : row.xp_diff_20
    }
    const averageFor = (outcome: 'accepted' | 'rejected') => {
      const values = matches
        .filter((row) => row.swap_outcome === outcome)
        .map(valueFor)
        .filter((value): value is number => value !== null && Number.isFinite(value))
      return {
        value: values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null,
        samples: values.length,
      }
    }
    const accepted = averageFor('accepted')
    const rejected = averageFor('rejected')
    return {
      minute,
      accepted: accepted.value,
      acceptedSamples: accepted.samples,
      rejected: rejected.value,
      rejectedSamples: rejected.samples,
    }
  })
}

function ChampionRateChart({ rows }: { rows: DraftStats['champion_win_rates'] }) {
  useGameData()
  return (
    <ConfidenceIntervalChart
      label={t('stats.championWinRates')}
      rows={[...rows]
        .sort((left, right) => right.games - left.games || left.champion_id - right.champion_id)
        .slice(0, 12)
        .map((item) => ({
          label: championInfo(item.champion_id)?.name ?? `#${item.champion_id}`,
          value: item.win_rate,
          low: item.win_rate_ci_low,
          high: item.win_rate_ci_high,
          games: item.games,
        }))}
    />
  )
}

function queueLabel(queueId: number | null): string {
  if (queueId === null) return '—'
  const label = QUEUE_LABEL_KEYS[queueId]
  return label ? t(label) : String(queueId)
}

function downloadLaneReport(rows: SwapLaneMatchReport[]) {
  const headers = [
    t('stats.reportDate'),
    t('stats.reportMatchId'),
    t('stats.reportQueue'),
    t('stats.teamSide'),
    t('stats.position'),
    t('stats.reportAllyChampion'),
    t('stats.reportEnemyChampion'),
    t('stats.patch'),
    t('stats.swapOutcome'),
    t('stats.reportTiming'),
    t('stats.reportAllyPickPhase'),
    t('stats.reportEnemyPickPhase'),
    t('stats.reportGameResult'),
    t('stats.platesDiff14'),
    t('stats.outerTowerDiff20'),
    ...([10, 15, 20] as const).flatMap((minute) => [
      t('stats.goldDiffAtMinute', { minute }),
      t('stats.csDiffAtMinute', { minute }),
      t('stats.xpDiffAtMinute', { minute }),
    ]),
  ]
  const csvCell = (value: string | number | null) => `"${String(value ?? '').replace(/"/g, '""')}"`
  const lines = [
    headers,
    ...rows.map((row) => [
      row.started_at,
      row.riot_match_id,
      row.queue_id,
      row.team_side ? t(row.team_side === 'blue' ? 'stats.blueSide' : 'stats.redSide') : '',
      formatPosition(row.position),
      row.ally_champion_id,
      row.enemy_champion_id,
      row.patch_version,
      t(SWAP_OUTCOME_KEYS[row.swap_outcome]),
      t(SWAP_PICK_TIMING_KEYS[row.timing]),
      row.ally_pick_phase,
      row.enemy_pick_phase,
      t(row.player_win ? 'common.win' : 'common.loss'),
      row.plates_diff_14,
      row.outer_towers_diff_20,
      row.gold_diff_10,
      row.cs_diff_10,
      row.xp_diff_10,
      row.gold_diff_15,
      row.cs_diff_15,
      row.xp_diff_15,
      row.gold_diff_20,
      row.cs_diff_20,
      row.xp_diff_20,
    ]),
  ].map((line) => line.map(csvCell).join(',')).join('\r\n')

  const url = URL.createObjectURL(new Blob([`\uFEFF${lines}`], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'lol-pick-tracker-lane-pick-impact.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

function DraftStatistics({ draft }: { draft: DraftStats }) {
  const timingGames =
    draft.timing_overall.before.games +
    draft.timing_overall.same_phase.games +
    draft.timing_overall.after.games
  const isEmpty =
    draft.position_win_rates.length === 0 &&
    draft.pick_order_stats.length === 0 &&
    timingGames === 0 &&
    draft.swap_lane_pick_impact.length === 0 &&
    draft.champion_win_rates.length === 0 &&
    !draft.weekday_win_rates.some((item) => item.games > 0) &&
    !draft.hour_win_rates.some((item) => item.games > 0)

  if (isEmpty) {
    return (
      <section className="panel" aria-label={t('stats.emptyTitle')}>
        <EmptyState title={t('stats.emptyTitle')} description={t('stats.emptyDescription')} />
      </section>
    )
  }

  return (
    <div className="draft-statistics">
      {draft.weekday_win_rates.some((item) => item.games > 0) || draft.hour_win_rates.some((item) => item.games > 0) ? (
        <section className="panel draft-stats__play-time" aria-label={t('stats.playTimeTitle')}>
          <h2 className="panel__title">{t('stats.playTimeTitle')}</h2>
          <p className="panel__note">{t('stats.playTimeNote')}</p>
          <div className="play-time-charts">
            <section aria-label={t('stats.weekdayWinRate')}>
              <h3 className="panel__subtitle">{t('stats.weekdayWinRate')}</h3>
              <VerticalRateChart
                label={t('stats.weekdayWinRate')}
                categoryLabel={t('stats.weekdayWinRate')}
                rows={draft.weekday_win_rates.map((item) => ({
                  label: t(WEEKDAY_LABEL_KEYS[item.bucket]),
                  value: item.win_rate,
                  games: item.games,
                }))}
              />
            </section>
            <section aria-label={t('stats.hourWinRate')}>
              <h3 className="panel__subtitle">{t('stats.hourWinRate')}</h3>
              <LineRateChart
                label={t('stats.hourWinRate')}
                categoryLabel={t('stats.hourWinRate')}
                rows={draft.hour_win_rates.map((item) => ({
                  label: hourLabel(item.bucket),
                  value: item.win_rate,
                  games: item.games,
                }))}
              />
            </section>
          </div>
        </section>
      ) : null}

      {draft.position_win_rates.length > 0 ? (
        <section className="panel draft-stats__position" aria-label={t('stats.positionWinRates')}>
          <div className="stats-panel-heading">
            <h2 className="panel__title">{t('stats.positionWinRates')}</h2>
            <span>{t('stats.positionWinRatesNote')}</span>
          </div>
          <VerticalRateChart
            label={t('stats.positionWinRates')}
            categoryLabel={t('stats.position')}
            rows={draft.position_win_rates.map((item) => ({
              label: formatPosition(item.position),
              value: item.win_rate,
              games: item.games,
            }))}
          />
        </section>
      ) : null}

      {draft.pick_order_stats.length > 0 ? (
        <section className="panel draft-stats__pick-order" aria-label={t('stats.pickOrder')}>
          <div className="stats-panel-heading">
            <h2 className="panel__title">{t('stats.pickOrder')}</h2>
            <span>{t('stats.pickOrderNote')}</span>
          </div>
          <LineRateChart
            label={t('stats.pickOrder')}
            categoryLabel={t('stats.pickOrderColumn')}
            rows={draft.pick_order_stats.map((item) => ({
              label: t('stats.pickOrderValue', { n: item.pick_order }),
              value: item.win_rate,
              games: item.games,
            }))}
          />
        </section>
      ) : null}

      {timingGames > 0 ? (
        <section className="panel draft-stats__pick-timing" aria-label={t('stats.pickTiming')}>
          <h2 className="panel__title">{t('stats.pickTiming')}</h2>
          <div className="timing-chart-grid">
            <section aria-label={t('stats.timingOverall')}>
              <h3 className="panel__subtitle">{t('stats.timingOverall')}</h3>
              <VerticalRateChart
                label={t('stats.timingOverall')}
                categoryLabel={t('stats.pickTiming')}
                rows={[
                  { label: t('stats.beforeEnemy'), value: draft.timing_overall.before.games ? draft.timing_overall.before.win_rate : null, games: draft.timing_overall.before.games },
                  { label: t('stats.samePhase'), value: draft.timing_overall.same_phase.games ? draft.timing_overall.same_phase.win_rate : null, games: draft.timing_overall.same_phase.games },
                  { label: t('stats.afterEnemy'), value: draft.timing_overall.after.games ? draft.timing_overall.after.win_rate : null, games: draft.timing_overall.after.games },
                ]}
              />
            </section>
            {draft.timing_by_position.length > 0 ? (
              <section aria-label={t('stats.pickTimingByLane')}>
                <h3 className="panel__subtitle">{t('stats.position')}</h3>
                <GroupedRateChart
                  label={t('stats.pickTiming')}
                  categoryLabel={t('stats.position')}
                  categories={draft.timing_by_position.map((item) => formatPosition(item.position))}
                  series={[
                    {
                      key: 'before',
                      label: t('stats.beforeEnemy'),
                      color: 'mint',
                      values: draft.timing_by_position.map((item) => ({ label: formatPosition(item.position), value: item.before.games ? item.before.win_rate : null, games: item.before.games })),
                    },
                    {
                      key: 'same-phase',
                      label: t('stats.samePhase'),
                      color: 'amber',
                      values: draft.timing_by_position.map((item) => ({ label: formatPosition(item.position), value: item.same_phase.games ? item.same_phase.win_rate : null, games: item.same_phase.games })),
                    },
                    {
                      key: 'after',
                      label: t('stats.afterEnemy'),
                      color: 'coral',
                      values: draft.timing_by_position.map((item) => ({ label: formatPosition(item.position), value: item.after.games ? item.after.win_rate : null, games: item.after.games })),
                    },
                  ]}
                />
              </section>
            ) : null}
          </div>
          <p className="panel__note">{t('stats.pickTimingNote')}</p>
        </section>
      ) : null}

      {draft.swap_lane_pick_impact.length > 0 ? (
        <section className="panel draft-stats__lane-impact" aria-label={t('stats.swapLaneImpact')}>
          <div className="lane-impact-heading">
            <h2 className="panel__title">{t('stats.swapLaneImpact')}</h2>
            <button className="button button--ghost" type="button" onClick={() => downloadLaneReport(draft.swap_lane_matches)}>
              {t('stats.exportLaneReport')}
            </button>
          </div>
          <p className="panel__note">{t('stats.swapLaneImpactNote')}</p>
          <p className="panel__note" data-testid="lane-impact-coverage">
            {t('stats.swapLaneCoverage', {
              analyzed: draft.swap_lane_coverage.analyzed_matches,
              accepted: draft.swap_lane_coverage.accepted_swap_matches,
              result: draft.swap_lane_coverage.with_known_result,
              pair: draft.swap_lane_coverage.with_resolved_lane_pair,
              rejectedAnalyzed: draft.swap_lane_coverage.rejected_analyzed_matches,
              rejected: draft.swap_lane_coverage.rejected_swap_matches,
              rejectedResult: draft.swap_lane_coverage.rejected_with_known_result,
              rejectedPair: draft.swap_lane_coverage.rejected_with_resolved_lane_pair,
            })}
          </p>
          <div className="lane-impact-charts">
            <section aria-label={t('review.metricGold')}>
              <h3 className="panel__subtitle">{t('review.metricGold')}</h3>
              <CheckpointLineChart
                label={t('review.metricGold')}
                points={checkpointAverages(draft.swap_lane_matches, 'gold')}
                formatValue={(value) => `${value > 0 ? '+' : ''}${formatNumber(value)}`}
                unitLabel={t('review.metricGold')}
              />
            </section>
            <section aria-label={t('review.metricCs')}>
              <h3 className="panel__subtitle">{t('review.metricCs')}</h3>
              <CheckpointLineChart
                label={t('review.metricCs')}
                points={checkpointAverages(draft.swap_lane_matches, 'cs')}
                formatValue={(value) => `${value > 0 ? '+' : ''}${formatNumber(value)}`}
                unitLabel={t('review.metricCs')}
              />
            </section>
            <section aria-label={t('review.metricXp')}>
              <h3 className="panel__subtitle">{t('review.metricXp')}</h3>
              <CheckpointLineChart
                label={t('review.metricXp')}
                points={checkpointAverages(draft.swap_lane_matches, 'xp')}
                formatValue={(value) => `${value > 0 ? '+' : ''}${formatNumber(value)}`}
                unitLabel={t('review.metricXp')}
              />
            </section>
          </div>
          <details className="stats-details">
            <summary>{t('stats.detailedBreakdown')}</summary>
            <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col" rowSpan={2}>{t('stats.reportQueue')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.patch')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.position')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.teamSide')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.matchup')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.swapOutcome')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.swapPickTiming')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.games')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.winRate')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.goldLead15')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.platesAt14')}</th>
                  <th scope="col" rowSpan={2}>{t('stats.outerTowerAt20')}</th>
                  {([10, 15, 20] as const).map((minute) => (
                    <th key={minute} scope="colgroup" colSpan={3}>{t('review.minuteMark', { minute })}</th>
                  ))}
                </tr>
                <tr>
                  {([10, 15, 20] as const).flatMap((minute) => [
                    <th key={`gold-${minute}`} scope="col">{t('review.metricGold')}</th>,
                    <th key={`cs-${minute}`} scope="col">{t('review.metricCs')}</th>,
                    <th key={`xp-${minute}`} scope="col">{t('review.metricXp')}</th>,
                  ])}
                </tr>
              </thead>
              <tbody>
                {draft.swap_lane_pick_impact.map((item) => (
                  <tr key={`${item.queue_id ?? 'unknown'}-${item.patch_version ?? 'unknown'}-${item.position}-${item.team_side ?? 'unknown'}-${item.ally_champion_id}-${item.enemy_champion_id}-${item.swap_outcome}-${item.timing}`}>
                    <td>{queueLabel(item.queue_id)}</td>
                    <td>{item.patch_version ?? t('stats.unknownPatch')}</td>
                    <td>{formatPosition(item.position)}</td>
                    <td>{item.team_side ? t(item.team_side === 'blue' ? 'stats.blueSide' : 'stats.redSide') : '—'}</td>
                    <td>
                      <span className="lane-impact-matchup">
                        <ChampionLabel id={item.ally_champion_id} />
                        <span aria-hidden="true">→</span>
                        <ChampionLabel id={item.enemy_champion_id} />
                      </span>
                    </td>
                    <td>{t(SWAP_OUTCOME_KEYS[item.swap_outcome])}</td>
                    <td>{t(SWAP_PICK_TIMING_KEYS[item.timing])}</td>
                    <td>{item.games}</td>
                    <td><LaneWinRateCell item={item} /></td>
                    <td><LaneGoldLeadCell item={item} /></td>
                    <td><LaneImpactCell value={item.avg_plates_diff_14} samples={item.plates_samples} /></td>
                    <td><LaneImpactCell value={item.avg_outer_towers_diff_20} samples={item.outer_towers_samples} /></td>
                    {item.checkpoints.flatMap((checkpoint) => [
                      <td key={`gold-${checkpoint.minute}`}><LaneImpactCell value={checkpoint.avg_gold_diff} samples={checkpoint.gold_samples} /></td>,
                      <td key={`cs-${checkpoint.minute}`}><LaneImpactCell value={checkpoint.avg_cs_diff} samples={checkpoint.cs_samples} /></td>,
                      <td key={`xp-${checkpoint.minute}`}><LaneImpactCell value={checkpoint.avg_xp_diff} samples={checkpoint.xp_samples} /></td>,
                    ])}
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </details>
        </section>
      ) : null}

      {draft.champion_win_rates.length > 0 ? (
        <section className="panel draft-stats__champions" aria-label={t('stats.championWinRates')}>
          <div className="stats-panel-heading">
            <h2 className="panel__title">{t('stats.championWinRates')}</h2>
            <span>{t('stats.championChartScope')}</span>
          </div>
          <ChampionRateChart rows={draft.champion_win_rates} />
          <details className="stats-details">
            <summary>{t('stats.openDetailedData')}</summary>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">{t('stats.championWinRates')}</th>
                    <th scope="col">{t('stats.games')}</th>
                    <th scope="col">{t('stats.championRecordHeader')}</th>
                    <th scope="col">{t('stats.winRate')}</th>
                    <th scope="col">{t('stats.confidenceInterval')}</th>
                  </tr>
                </thead>
                <tbody>
                  {draft.champion_win_rates.map((item) => (
                    <tr key={item.champion_id}>
                      <td><ChampionLabel id={item.champion_id} /></td>
                      <td>{item.games}</td>
                      <td>{t('stats.championRecord', { wins: item.wins, losses: item.games - item.wins })}</td>
                      <td>{formatPercent(item.win_rate)}</td>
                      <td>{t('stats.confidenceRange', { low: formatPercent(item.win_rate_ci_low), high: formatPercent(item.win_rate_ci_high) })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <p className="panel__note">{t('stats.championWinRatesNote')}</p>
        </section>
      ) : null}
    </div>
  )
}

export default function SwapStatsPage() {
  const swapQuery = useCoreQuery<SwapStats>('stats.swaps')
  const positionQuery = useCoreQuery<PositionStats>('stats.positions')
  const draftQuery = useCoreQuery<DraftStats>('stats.draft')
  const stats = swapQuery.data
  const positions = positionQuery.data
  const draft = draftQuery.data

  return (
    <div className="page">
      <header className="page__header">
        <div>
          <h1>{t('page.swaps')}</h1>
          <p className="page__subtitle">{t('swaps.subtitle')}</p>
        </div>
      </header>

      <section className="panel stats-outcomes" aria-label={t('swaps.winRateOutcome')}>
        <div className="section-heading">
          <div>
            <h2>{t('swaps.winRateOutcome')}</h2>
            <p>{t('swaps.outcomeSummary')}</p>
          </div>
          {stats ? <span className="section-heading__count">{t('swaps.requestCount', { count: stats.total_requests })}</span> : null}
        </div>
        {swapQuery.error ? <ErrorState message={swapQuery.error} onRetry={swapQuery.reload} /> : null}
        {!stats && swapQuery.loading ? <LoadingState label={t('common.loadingSwapStats')} /> : null}
        {!stats && !swapQuery.loading && !swapQuery.error ? <EmptyState title={t('common.noDataTitle')} description={t('common.noDataDescription')} /> : null}
        {stats ? (
          <>
            <div className="stats-outcome-layout">
              <div className="stats-outcome-layout__chart">
                {stats.known_results_when_accepted + stats.known_results_when_rejected + stats.known_results_without_requests > 0 ? (
                  <VerticalRateChart
                    label={t('swaps.winRateOutcome')}
                    categoryLabel={t('swaps.winRateOutcome')}
                    rows={[
                      { label: t('swaps.whenAccepted'), value: stats.known_results_when_accepted ? stats.win_rate_when_accepted : null, games: stats.known_results_when_accepted },
                      { label: t('swaps.whenRejected'), value: stats.known_results_when_rejected ? stats.win_rate_when_rejected : null, games: stats.known_results_when_rejected },
                      { label: t('swaps.noRequests'), value: stats.known_results_without_requests ? stats.win_rate_without_requests : null, games: stats.known_results_without_requests },
                    ]}
                  />
                ) : <p className="stats-chart__empty">{t('common.noDataDescription')}</p>}
              </div>
              <div className="stat-grid stats-request-grid" aria-label={t('swaps.requestTotals')}>
                <StatCard label={t('swaps.totalRequests')} value={String(stats.total_requests)} />
                <StatCard label={t('common.accepted')} value={String(stats.accepted)} tone="positive" />
                <StatCard label={t('common.rejected')} value={String(stats.rejected)} tone="negative" />
                <StatCard label={t('swaps.unknownOutcomes')} value={String(stats.unknown)} tone={stats.unknown > 0 ? 'muted' : 'default'} />
              </div>
            </div>
            <p className="panel__note">
              {t('swaps.groupsDisjoint')}{' '}
              {t('swaps.withAccepted', { count: stats.matches_with_accepted })}{' '}
              {t('swaps.withRejectedOnly', { count: stats.matches_with_rejected_only })}{' '}
              {t('swaps.withoutRequests', { count: stats.matches_without_requests })}
            </p>
          </>
        ) : null}
      </section>

      <section className="panel" aria-label={t('swaps.positionStatistics')}>
        <div className="section-heading">
          <div>
            <h2>{t('swaps.positionStatistics')}</h2>
            <p>{t('swaps.positionNote')}</p>
          </div>
          {positions ? <span className="section-heading__count">{t('swaps.positionCount', { count: positions.items.length })}</span> : null}
        </div>
        {positionQuery.error ? <ErrorState message={positionQuery.error} onRetry={positionQuery.reload} /> : null}
        {!positions && positionQuery.loading ? <LoadingState label={t('common.loadingPositionStats')} /> : null}
        {!positions && !positionQuery.loading && !positionQuery.error ? <EmptyState title={t('common.noDataTitle')} description={t('common.noDataDescription')} /> : null}
        {positions && positions.items.length === 0 ? (
          <EmptyState title={t('swaps.emptyTitle')} description={t('swaps.emptyDescription')} />
        ) : null}
        {positions && positions.items.length > 0 ? (
          <>
            <RequestMixChart
              label={t('swaps.positionStatistics')}
              segmentLabels={[t('common.accepted'), t('common.rejected'), t('swaps.unknownOutcomes')]}
              rows={positions.items.map((item) => ({
                label: formatPosition(item.position),
                accepted: item.accepted,
                rejected: item.rejected,
                unknown: item.unknown,
                acceptanceRate: item.acceptance_rate,
                winRate: item.known_results_when_accepted ? item.win_rate_when_accepted : null,
                games: item.known_results_when_accepted,
              }))}
            />
            <details className="stats-details">
              <summary>{t('stats.openDetailedData')}</summary>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">{t('swaps.position')}</th>
                      <th scope="col">{t('swaps.requests')}</th>
                      <th scope="col">{t('common.accepted')}</th>
                      <th scope="col">{t('common.rejected')}</th>
                      <th scope="col">{t('swaps.unknownOutcomes')}</th>
                      <th scope="col">{t('swaps.acceptanceRate')}</th>
                      <th scope="col">{t('stats.knownResults')}</th>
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
                        <td>{item.unknown}</td>
                        <td>{formatPercent(item.acceptance_rate)}</td>
                        <td>{item.known_results_when_accepted}</td>
                        <td>{item.known_results_when_accepted ? formatPercent(item.win_rate_when_accepted) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        ) : null}
      </section>

      {draftQuery.error ? <section className="panel"><ErrorState message={draftQuery.error} onRetry={draftQuery.reload} /></section> : null}
      {!draft && draftQuery.loading ? <section className="panel"><LoadingState label={t('common.loadingDraftStats')} /></section> : null}
      {!draft && !draftQuery.loading && !draftQuery.error ? <section className="panel"><EmptyState title={t('common.noDataTitle')} description={t('common.noDataDescription')} /></section> : null}
      {draft ? <DraftStatistics draft={draft} /> : null}
    </div>
  )
}
