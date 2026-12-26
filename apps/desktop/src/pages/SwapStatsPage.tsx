import { useCoreQuery } from '../hooks/useCoreQuery'
import type {
  DraftStats,
  PositionStats,
  SwapLanePickImpact,
  SwapLaneMatchReport,
  SwapStats,
  TimingBreakdown,
} from '../types/core'
import { formatNumber, formatPercent, formatPosition } from '../utils/format'
import ChampionLabel from '../components/ChampionLabel'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import StatCard from '../components/StatCard'
import { t, type TranslationKey } from '../i18n'

interface RateRow {
  label: string
  value: number
  tone?: '' | 'positive' | 'negative'
}

function RateBars({ rows }: { rows: RateRow[] }) {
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

function WinRateBars({ stats }: { stats: SwapStats }) {
  return (
    <RateBars
      rows={[
        { label: t('swaps.whenAccepted'), value: stats.win_rate_when_accepted, tone: 'positive' },
        { label: t('swaps.whenRejected'), value: stats.win_rate_when_rejected, tone: 'negative' },
        { label: t('swaps.noRequests'), value: stats.win_rate_without_requests, tone: '' },
      ]}
    />
  )
}

function gamesLabel(games: number): string {
  return `${games} ${t(games === 1 ? 'common.game' : 'common.games')}`
}

function TimingCell({ breakdown }: { breakdown: TimingBreakdown }) {
  if (breakdown.games === 0) return <span className="cell-placeholder">—</span>
  return (
    <span className="timing-cell">
      <strong>{formatPercent(breakdown.win_rate)}</strong>
      <small>{gamesLabel(breakdown.games)}</small>
    </span>
  )
}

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

const SWAP_PICK_TIMING_KEYS: Record<SwapLanePickImpact['timing'], TranslationKey> = {
  ally_after: 'stats.allyAfterEnemy',
  same_phase: 'stats.samePhase',
  ally_before: 'stats.allyBeforeEnemy',
}

function downloadLaneReport(rows: SwapLaneMatchReport[]) {
  const headers = [
    t('stats.reportDate'),
    t('stats.reportMatchId'),
    t('stats.reportQueue'),
    t('stats.position'),
    t('stats.reportAllyChampion'),
    t('stats.reportEnemyChampion'),
    t('stats.reportTiming'),
    t('stats.reportAllyPickPhase'),
    t('stats.reportEnemyPickPhase'),
    t('stats.reportGameResult'),
    t('stats.goldDiff15'),
    t('stats.csDiff15'),
    t('stats.xpDiff15'),
  ]
  const csvCell = (value: string | number | null) => `"${String(value ?? '').replace(/"/g, '""')}"`
  const lines = [
    headers,
    ...rows.map((row) => [
      row.started_at,
      row.riot_match_id,
      row.queue_id,
      formatPosition(row.position),
      row.ally_champion_id,
      row.enemy_champion_id,
      t(SWAP_PICK_TIMING_KEYS[row.timing]),
      row.ally_pick_phase,
      row.enemy_pick_phase,
      t(row.player_win ? 'common.win' : 'common.loss'),
      row.gold_diff_15,
      row.cs_diff_15,
      row.xp_diff_15,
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
    draft.champion_win_rates.length === 0

  if (isEmpty) {
    return (
      <section className="panel" aria-label={t('stats.emptyTitle')}>
        <EmptyState title={t('stats.emptyTitle')} description={t('stats.emptyDescription')} />
      </section>
    )
  }

  return (
    <>
      {draft.position_win_rates.length > 0 ? (
        <section className="panel" aria-label={t('stats.positionWinRates')}>
          <h2 className="panel__title">{t('stats.positionWinRates')}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('stats.position')}</th>
                  <th scope="col">{t('stats.games')}</th>
                  <th scope="col">{t('stats.winRate')}</th>
                </tr>
              </thead>
              <tbody>
                {draft.position_win_rates.map((item) => (
                  <tr key={item.position}>
                    <td>{formatPosition(item.position)}</td>
                    <td>{item.games}</td>
                    <td>{formatPercent(item.win_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="panel__note">{t('stats.positionWinRatesNote')}</p>
        </section>
      ) : null}

      {draft.pick_order_stats.length > 0 ? (
        <section className="panel" aria-label={t('stats.pickOrder')}>
          <h2 className="panel__title">{t('stats.pickOrder')}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('stats.pickOrderColumn')}</th>
                  <th scope="col">{t('stats.games')}</th>
                  <th scope="col">{t('stats.winRate')}</th>
                </tr>
              </thead>
              <tbody>
                {draft.pick_order_stats.map((item) => (
                  <tr key={item.pick_order}>
                    <td>{t('stats.pickOrderValue', { n: item.pick_order })}</td>
                    <td>{item.games}</td>
                    <td>{formatPercent(item.win_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="panel__note">{t('stats.pickOrderNote')}</p>
        </section>
      ) : null}

      {timingGames > 0 ? (
        <section className="panel" aria-label={t('stats.pickTiming')}>
          <h2 className="panel__title">{t('stats.pickTiming')}</h2>
          <h3 className="panel__subtitle">{t('stats.timingOverall')}</h3>
          <RateBars
            rows={[
              {
                label: t('stats.beforeEnemy'),
                value: draft.timing_overall.before.win_rate,
              },
              {
                label: t('stats.samePhase'),
                value: draft.timing_overall.same_phase.win_rate,
              },
              {
                label: t('stats.afterEnemy'),
                value: draft.timing_overall.after.win_rate,
              },
            ]}
          />
          {draft.timing_by_position.length > 0 ? (
            <div className="table-wrap timing-table">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">{t('stats.position')}</th>
                    <th scope="col">{t('stats.before')}</th>
                    <th scope="col">{t('stats.samePhase')}</th>
                    <th scope="col">{t('stats.after')}</th>
                  </tr>
                </thead>
                <tbody>
                  {draft.timing_by_position.map((item) => (
                    <tr key={item.position}>
                      <td>{formatPosition(item.position)}</td>
                      <td>
                        <TimingCell breakdown={item.before} />
                      </td>
                      <td>
                        <TimingCell breakdown={item.same_phase} />
                      </td>
                      <td>
                        <TimingCell breakdown={item.after} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <p className="panel__note">{t('stats.pickTimingNote')}</p>
        </section>
      ) : null}

      {draft.swap_lane_pick_impact.length > 0 ? (
        <section className="panel" aria-label={t('stats.swapLaneImpact')}>
          <div className="lane-impact-heading">
            <h2 className="panel__title">{t('stats.swapLaneImpact')}</h2>
            <button className="button button--ghost" type="button" onClick={() => downloadLaneReport(draft.swap_lane_matches)}>
              {t('stats.exportLaneReport')}
            </button>
          </div>
          <p className="panel__note">{t('stats.swapLaneImpactNote')}</p>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('stats.position')}</th>
                  <th scope="col">{t('stats.swapPickTiming')}</th>
                  <th scope="col">{t('stats.games')}</th>
                  <th scope="col">{t('stats.winRate')}</th>
                  <th scope="col">{t('stats.goldDiff15')}</th>
                  <th scope="col">{t('stats.csDiff15')}</th>
                  <th scope="col">{t('stats.xpDiff15')}</th>
                </tr>
              </thead>
              <tbody>
                {draft.swap_lane_pick_impact.map((item) => (
                  <tr key={`${item.position}-${item.timing}`}>
                    <td>{formatPosition(item.position)}</td>
                    <td>{t(SWAP_PICK_TIMING_KEYS[item.timing])}</td>
                    <td>{item.games}</td>
                    <td>{formatPercent(item.win_rate)}</td>
                    <td><LaneImpactCell value={item.avg_gold_diff_15} samples={item.gold_samples} /></td>
                    <td><LaneImpactCell value={item.avg_cs_diff_15} samples={item.cs_samples} /></td>
                    <td><LaneImpactCell value={item.avg_xp_diff_15} samples={item.xp_samples} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {draft.champion_win_rates.length > 0 ? (
        <section className="panel" aria-label={t('stats.championWinRates')}>
          <h2 className="panel__title">{t('stats.championWinRates')}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t('review.champion')}</th>
                  <th scope="col">{t('stats.games')}</th>
                  <th scope="col">{t('stats.winRate')}</th>
                </tr>
              </thead>
              <tbody>
                {draft.champion_win_rates.map((item) => (
                  <tr key={item.champion_id}>
                    <td>
                      <ChampionLabel id={item.champion_id} />
                    </td>
                    <td>{item.games}</td>
                    <td>{formatPercent(item.win_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="panel__note">{t('stats.championWinRatesNote')}</p>
        </section>
      ) : null}
    </>
  )
}

export default function SwapStatsPage() {
  const swapQuery = useCoreQuery<SwapStats>('stats.swaps')
  const positionQuery = useCoreQuery<PositionStats>('stats.positions')
  const draftQuery = useCoreQuery<DraftStats>('stats.draft')

  const loading = swapQuery.loading || positionQuery.loading || draftQuery.loading
  const error = swapQuery.error ?? positionQuery.error ?? draftQuery.error
  const reload = () => {
    swapQuery.reload()
    positionQuery.reload()
    draftQuery.reload()
  }

  if (loading && !swapQuery.data) return <LoadingState label={t('common.loadingSwapStats')} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  const stats = swapQuery.data
  const positions = positionQuery.data
  const draft = draftQuery.data
  if (!stats || !positions || !draft) return null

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
        <p className="panel__note">{t('swaps.positionNote')}</p>
        {positions.items.length === 0 ? (
          <EmptyState title={t('swaps.emptyTitle')} description={t('swaps.emptyDescription')} />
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

      <DraftStatistics draft={draft} />
    </div>
  )
}
