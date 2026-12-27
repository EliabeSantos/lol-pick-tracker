import { useEffect, useRef, useState } from 'react'
import { useCoreQuery } from '../hooks/useCoreQuery'
import { useInfiniteCoreQuery } from '../hooks/useInfiniteCoreQuery'
import type { MatchReview, MatchReviewDraftPick, MatchSummary } from '../types/core'
import { formatDate, formatNumber, formatPosition, formatQueue, formatTeam, formatGameMode } from '../utils/format'
import { useGameData } from '../services/gameData'
import Badge, { badgeLabel, type BadgeVariant } from '../components/Badge'
import ChampionLabel from '../components/ChampionLabel'
import SwapStatsCharts from "../components/SwapStatsCharts"
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import FilterBar, { DEFAULT_FILTERS, type HistoryFilters } from '../components/FilterBar'
import ItemIcons from '../components/ItemIcons'
import LoadingState from '../components/LoadingState'
import { t, type TranslationKey } from '../i18n'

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
  const [reviewId, setReviewId] = useState<number | null>(null)
  const sentinelRef = useRef<HTMLDivElement>(null)
  useGameData() // queue names for the match list

  const {
    items,
    total,
    notice,
    error,
    loading,
    loadingMore,
    hasMore,
    loadedPage,
    loadMore,
    retry,
  } = useInfiniteCoreQuery<MatchSummary>(
    'matches.list',
    {
      swap_status: filters.swapStatus,
      result: filters.result,
      position: filters.position || null,
    },
    PAGE_SIZE,
  )

  const canObserve = typeof IntersectionObserver !== 'undefined'

  useEffect(() => {
    if (!hasMore || loadingMore || error || items.length === 0) return
    const target = sentinelRef.current
    if (!target || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) loadMore()
      },
      { rootMargin: '240px 0px' },
    )
    observer.observe(target)
    return () => observer.disconnect()
  }, [hasMore, loadingMore, error, items.length, loadedPage, loadMore])

  const header = (
    <header className="page__header">
      <h1>{t('page.history')}</h1>
      <p className="page__subtitle">{t('history.subtitle')}</p>
    </header>
  )

  if (error && items.length === 0) {
    return (
      <div className="page">
        {header}
        <ErrorState message={error} onRetry={retry} />
      </div>
    )
  }

  const endUnit = t(total === 1 ? 'common.match' : 'common.matches')

  return (
    <div className="page">
      {header}

      <FilterBar value={filters} onChange={setFilters} />

      {notice ? (
        <p className="notice" role="status">
          {notice}
        </p>
      ) : null}

      {loading && items.length === 0 ? <LoadingState label={t('common.loadingMatches')} /> : null}

      {items.length > 0 ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">{t('history.queue')}</th>
                <th scope="col">{t('history.date')}</th>
                <th scope="col">{t('history.position')}</th>
                <th scope="col">{t('history.champion')}</th>
                <th scope="col">{t('history.opponent')}</th>
                <th scope="col">{t('history.swap')}</th>
                <th scope="col">{t('history.result')}</th>
                <th scope="col">{t('history.review')}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((match) => (
                <tr
                  key={match.match_id}
                  className="match-history-row"
                  tabIndex={0}
                  aria-label={t('history.openReviewForMatch', { matchId: match.riot_match_id })}
                  aria-haspopup="dialog"
                  onClick={() => setReviewId(match.match_id)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      setReviewId(match.match_id)
                    }
                  }}
                >
                  <td title={match.riot_match_id}>{formatQueue(match.queue_id)}</td>
                  <td>{formatDate(match.started_at)}</td>
                  <td>{formatPosition(match.user_position)}</td>
                  <td><ChampionLabel id={match.user_champion_id} /></td>
                  <td><ChampionLabel id={match.opponent_champion_id} /></td>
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
                  <td>{t('history.openReview')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {reviewId !== null ? <MatchReviewPanel matchId={reviewId} onClose={() => setReviewId(null)} /> : null}

      {!loading && !error && items.length === 0 ? (
        <EmptyState
          title={t('history.emptyTitle')}
          description={t('history.emptyDescription')}
        />
      ) : null}

      {items.length > 0 ? (
        <div className="history-footer">
          {hasMore || loadingMore || error ? (
            <div ref={sentinelRef} className="history-sentinel" data-testid="history-sentinel">
              {loadingMore ? <LoadingState label={t('common.loadingMoreMatches')} /> : null}
              {error ? <ErrorState message={error} onRetry={retry} /> : null}
              {!loadingMore && !error ? (
                canObserve ? (
                  <p className="history-sentinel__hint">{t('history.scrollForMore')}</p>
                ) : (
                  <button type="button" className="button" onClick={loadMore}>
                    {t('history.loadMore')}
                  </button>
                )
              ) : null}
            </div>
          ) : null}
          {!hasMore && !loadingMore && !error ? (
            <p className="history-end" role="status">
              {t('history.endOfList', { total: formatNumber(total), unit: endUnit })}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}

function MatchReviewPanel({ matchId, onClose }: { matchId: number; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const { data, error, loading, reload } = useCoreQuery<MatchReview>('matches.review', { match_id: matchId })
  useGameData() // champion and queue labels below
  const userTeamId = data?.teams.find((team) => team.is_user_team)?.team_id ?? null
  const queueLabel = data && data.queue_id !== null ? formatQueue(data.queue_id) : null
  const modeLabel = queueLabel ?? (data && data.game_mode ? formatGameMode(data.game_mode) : null) ?? t('review.gameName')
  const resultLabel = data?.player_win === true ? t('common.victory') : data?.player_win === false ? t('common.defeat') : t('common.resultPending')
  const resultVariant = resultBadgeVariant(data?.player_win ?? null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'Hidden'
    if (typeof dialog.showModal === 'function') dialog.showModal()
    else dialog.setAttribute('open', '')
    return () => {
      if (dialog.open && typeof dialog.close === 'function') dialog.close()
      else dialog.removeAttribute('open')
      document.body.style.overflow = previousOverflow
    }
  }, [])

  return <dialog
    ref={dialogRef}
    className="review-dialog"
    aria-labelledby="match-review-title"
    onCancel={(event) => { event.preventDefault(); onClose() }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose() }}
  >
    <section className="panel review-panel">
    <header className="review-panel__masthead">
      <div className="review-panel__masthead-main">
        <div className="review-panel__status-line">
          <Badge variant={resultVariant}>{resultLabel}</Badge>
          <span>{modeLabel}</span>
        </div>
        <h2 id="match-review-title">{t('review.title')}</h2>
        <p>{data ? `${formatDate(data.started_at)} · ${formatDuration(data.duration_seconds)}` : t('review.postGameDetails')}</p>
      </div>
      <button type="button" className="text-button review-panel__close" onClick={onClose}>{t('common.close')}</button>
    </header>

    {loading ? <div className="review-panel__body"><LoadingState label={t('common.loadingReview')} /></div> : error ? <div className="review-panel__body"><ErrorState message={error} onRetry={reload} /></div> : !data ? <p className="panel__note review-panel__body">{t('review.unavailable')}</p> : <div className="review-panel__body">
      {data.participants.length ? <MatchupSummary participants={data.participants} /> : <p className="review-panel__notice">{t('review.noScoreboard')}</p>}
      {data.draft_picks.length ? <DraftPickReview picks={data.draft_picks} /> : null}
      {data.swap_requests.length ? <SwapRequestReview swaps={data.swap_requests} /> : null}
      {data.teams.length ? <TeamObjectiveSummary teams={data.teams} userTeamId={userTeamId} /> : null}
      {data.participants.length ? <Scoreboard participants={data.participants} userTeamId={userTeamId} /> : null}
      {data.participants.length && data.swap_requests.length ? <SwapStatsCharts timeline={data.timeline} /> : null}
    </div>}
    </section>
  </dialog>
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) return t('common.durationUnavailable')
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}

function MatchupSummary({ participants }: { participants: MatchReview['participants'] }) {
  const user = participants.find((player) => player.is_user)
  const opponent = user?.team_id === null || !user
    ? undefined
    : participants.find((player) => player.team_id !== user.team_id && player.team_position === user.team_position)
  if (!user && !opponent) return null

  return <section className="review-matchup" aria-label={t('review.laneMatchup')}>
    <div className="review-matchup__side review-matchup__side--user">
      <span className="review-matchup__caption">{`${t('review.yourPick')} · ${formatPosition(user?.team_position ?? null)}`}</span>
      <div className="review-matchup__champion"><ChampionLabel id={user?.champion_id} /></div>
    </div>
    <span className="review-matchup__versus" aria-hidden="true">{t('review.vs')}</span>
    <div className="review-matchup__side review-matchup__side--opponent">
      <span className="review-matchup__caption">{t('review.laneOpponent')}</span>
      <div className="review-matchup__champion"><ChampionLabel id={opponent?.champion_id} /></div>
    </div>
  </section>
}

const DRAFT_POSITIONS = ['TOP', 'JUNGLE', 'MID', 'BOTTOM', 'SUPPORT']

type LaterSideKey = 'review.samePhase' | 'review.yourTeamLater' | 'review.opponentsLater'

function laterSideKey(ally: MatchReviewDraftPick, enemy: MatchReviewDraftPick): LaterSideKey {
  if (ally.phase_order === enemy.phase_order) return 'review.samePhase'
  if (ally.phase_order > enemy.phase_order) return 'review.yourTeamLater'
  return 'review.opponentsLater'
}

function DraftPickReview({ picks }: { picks: MatchReviewDraftPick[] }) {
  const phases = [...new Set(picks.map((pick) => pick.phase_order))].sort((a, b) => a - b)
  const lanePicks = DRAFT_POSITIONS.flatMap((position) => {
    const ally = picks.find((pick) => pick.team_side === 'ally' && pick.final_position === position)
    const enemy = picks.find((pick) => pick.team_side === 'enemy' && pick.final_position === position)
    if (!ally || !enemy) return []
    return [{ position, ally, enemy, laterSideKey: laterSideKey(ally, enemy) }]
  })

  return <section className="review-section review-draft" aria-labelledby="review-draft-title">
    <div className="review-section__heading">
      <div><h3 id="review-draft-title">{t('review.draftRead')}</h3><p>{t('review.draftSubtitle')}</p></div>
      <span className="review-section__count">{picks.length === 1 ? t('review.pickCountOne') : t('review.pickCount', { count: picks.length })}</span>
    </div>

    {lanePicks.length ? <>
      <h4 className="review-subheading">{t('review.laneTiming')}</h4>
      <div className="review-lane-list">
        {lanePicks.map(({ position, ally, enemy, laterSideKey }) => <div className="review-lane" key={position}>
          <strong className="review-lane__position">{formatPosition(position)}</strong>
          <div className="review-lane__champion"><ChampionLabel id={ally.champion_id} /></div>
          <div className="review-lane__champion"><ChampionLabel id={enemy.champion_id} /></div>
          <span className={`review-lane__timing${laterSideKey === 'review.samePhase' ? ' review-lane__timing--even' : ''}`}>{t(laterSideKey)}</span>
        </div>)}
      </div>
    </> : <p className="review-panel__notice">{t('review.finalPositionsMissing')}</p>}

    <h4 className="review-subheading">{t('review.fullSequence')}</h4>
    <p className="review-section__note">{t('review.simultaneousNote')}</p>
    <div className="review-draft__columns"><span>{t('review.phase')}</span><span>{t('review.yourTeam')}</span><span>{t('review.opponents')}</span></div>
    <div className="review-draft__timeline">
      {phases.map((phase) => {
        const phasePicks = picks.filter((pick) => pick.phase_order === phase)
        return <div className="review-draft__row" key={phase}>
          <span className="review-draft__phase">{phase}</span>
          <DraftPickList picks={phasePicks.filter((pick) => pick.team_side === 'ally')} />
          <DraftPickList picks={phasePicks.filter((pick) => pick.team_side === 'enemy')} />
        </div>
      })}
    </div>
  </section>
}

function DraftPickList({ picks }: { picks: MatchReviewDraftPick[] }) {
  if (!picks.length) return <span className="cell-placeholder">—</span>
  return <div className="draft-pick-list">{picks.map((pick) => <span className="draft-pick" key={`${pick.phase_order}-${pick.slot_in_phase}-${pick.team_side}`}><ChampionLabel id={pick.champion_id} /><small>{t('review.draftPickLine', { phase: String(pick.phase_order), position: formatPosition(pick.final_position ?? pick.position_at_pick) })}</small></span>)}</div>
}

function SwapRequestReview({ swaps }: { swaps: MatchReview['swap_requests'] }) {
  return <section className="review-section" aria-labelledby="review-swaps-title">
    <div className="review-section__heading"><div><h3 id="review-swaps-title">{t('review.swapRequests')}</h3><p>{t('review.swapSubtitle')}</p></div></div>
    <div className="review-swap-list">
      {swaps.map((swap, index) => {
        // Define o status do badge: accepted, rejected ou pending (se ainda não resolvido)
        const isAccepted = swap.accepted === true
        const isRejected = swap.accepted === false
        const status: BadgeVariant = isAccepted
          ? 'accepted'
          : isRejected
            ? 'rejected'
            : 'pending'
        // Rótulo do contrapartida baseado na direção da solicitação
        const counterpartLabel = swap.request_direction === 'incoming' ? t('review.requester') : t('review.teammate')
        return <article className={`review-swap review-swap--${status}`} key={`${swap.created_at}-${index}`}>
          <header className="review-swap__header">
            <div>
              {/* Badge com rótulo adequado */}
              <Badge variant={status}>{badgeLabel(status)}</Badge>
              {/* Mostra se a solicitação foi enviada pelo usuário ou recebida */}
              <span>{swap.request_direction === 'incoming' ? t('review.incomingRequest') : t('review.requestSent')}</span>
            </div>
            <span className="review-swap__position">{formatPosition(swap.user_position ?? swap.requester_position)}</span>
          </header>
          <div className="review-swap__exchange">
            <div className="review-swap__side">
              <span className="review-swap__role">{t('review.you')}</span>
              <ChampionLabel id={swap.user_champion_id} />
              <small>{t('review.pick', { before: String(swap.user_original_pick_order ?? '—'), after: String(swap.user_final_pick_order ?? '—')})}</small>
            </div>
            <span className="review-swap__symbol" aria-hidden="true">↔</span>
            <div className="review-swap__side">
              <span className="review-swap__role">{counterpartLabel}</span>
              <ChampionLabel id={swap.counterpart_champion_id} />
              {swap.request_direction === 'incoming' ? <small>{t('review.pick', { before: String(swap.requester_original_pick_order ?? '—'), after: String(swap.requester_final_pick_order ?? '—')})}</small> : null}
            </div>
          </div>
        </article>
      })}
    </div>
  </section>
}

const TEAM_METRICS: Array<{ key: TranslationKey; field: 'kills' | 'towers' | 'inhibitors' | 'dragons' | 'barons' | 'heralds' }> = [
  { key: 'review.kills', field: 'kills' },
  { key: 'review.towers', field: 'towers' },
  { key: 'review.inhibitors', field: 'inhibitors' },
  { key: 'review.dragons', field: 'dragons' },
  { key: 'review.barons', field: 'barons' },
  { key: 'review.heralds', field: 'heralds' },
]

function TeamObjectiveSummary({ teams, userTeamId }: { teams: MatchReview['teams']; userTeamId: number | null }) {
  return <section className="review-section" aria-labelledby="review-objectives-title">
    <div className="review-section__heading"><div><h3 id="review-objectives-title">{t('review.teamObjectives')}</h3><p>{t('review.objectivesSubtitle')}</p></div></div>
    <div className="review-objectives">
      {teams.map((team, index) => <article className="review-objectives__team" key={`${team.team_id}-${index}`}>
        <div className="review-objectives__header">
          <strong>{formatTeam(team.team_id, userTeamId)}</strong>
          <Badge variant={resultBadgeVariant(team.win)}>{team.win === true ? t('common.win') : team.win === false ? t('common.defeat') : t('common.unknown')}</Badge>
        </div>
        <dl className="review-objectives__metrics">
          {TEAM_METRICS.map(({ key, field }) => <div key={field}><dt>{t(key)}</dt><dd>{team[field]}</dd></div>)}
        </dl>
      </article>)}
    </div>
  </section>
}

function Scoreboard({ participants, userTeamId }: { participants: MatchReview['participants']; userTeamId: number | null }) {
  return <section className="review-section review-scoreboard" aria-labelledby="review-scoreboard-title">
    <div className="review-section__heading"><div><h3 id="review-scoreboard-title">{t('review.scoreboard')}</h3><p>{t('review.scoreboardSubtitle')}</p></div></div>
    <div className="table-wrap"><table className="data-table"><thead><tr><th>{t('common.team')}</th><th>{t('common.position')}</th><th>{t('review.champion')}</th><th>{t('review.kda')}</th><th>{t('review.cs')}</th><th>{t('review.gold')}</th><th>{t('review.championDamage')}</th><th>{t('review.vision')}</th><th>{t('review.items')}</th></tr></thead><tbody>{participants.map((player, index) => <tr key={`${player.team_id}-${player.team_position}-${index}`} className={player.is_user ? 'review-player--user' : undefined}><td>{formatTeam(player.team_id, userTeamId)}{player.win === true ? ` · ${t('common.win')}` : player.win === false ? ` · ${t('common.loss')}` : ''}</td><td>{formatPosition(player.team_position)}</td><td><ChampionLabel id={player.champion_id} /></td><td>{player.kills}/{player.deaths}/{player.assists}</td><td>{player.cs}</td><td>{player.gold_earned.toLocaleString()}</td><td>{player.damage_to_champions.toLocaleString()}</td><td>{player.vision_score}</td><td><ItemIcons items={player.items} /></td></tr>)}</tbody></table></div>
  </section>
}
