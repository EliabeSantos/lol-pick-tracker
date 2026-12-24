import { useState } from 'react'
import { useCoreQuery } from '../hooks/useCoreQuery'
import type { MatchPage, MatchReview, MatchReviewDraftPick } from '../types/core'
import { formatDate, formatPosition, formatQueue, formatTeam } from '../utils/format'
import { useGameData } from '../services/gameData'
import Badge, { badgeLabel, type BadgeVariant } from '../components/Badge'
import ChampionLabel from '../components/ChampionLabel'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import FilterBar, { DEFAULT_FILTERS, type HistoryFilters } from '../components/FilterBar'
import ItemIcons from '../components/ItemIcons'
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
  const [reviewId, setReviewId] = useState<number | null>(null)
  useGameData() // queue names for the match list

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
                <th scope="col">Queue</th>
                <th scope="col">Date</th>
                <th scope="col">Position</th>
                <th scope="col">Champion</th>
                <th scope="col">Opponent</th>
                <th scope="col">Swap</th>
                <th scope="col">Result</th>
                <th scope="col">Review</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((match) => (
                <tr key={match.match_id}>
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
                  <td><button type="button" className="text-button" onClick={() => setReviewId(match.match_id)}>Open review</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {reviewId !== null ? <MatchReviewPanel matchId={reviewId} onClose={() => setReviewId(null)} /> : null}

      {empty && !loading ? (
        <EmptyState
          title="No matches yet"
          description="Finished matches appear here as soon as the tracker records their result."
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

function MatchReviewPanel({ matchId, onClose }: { matchId: number; onClose: () => void }) {
  const { data, error, loading, reload } = useCoreQuery<MatchReview>('matches.review', { match_id: matchId })
  useGameData() // queue/team labels below
  const userTeamId = data?.teams.find((team) => team.is_user_team)?.team_id ?? null
  const queueLabel = data && data.queue_id !== null ? formatQueue(data.queue_id) : null
  return <section className="panel review-panel" aria-label="Match review">
    <div className="review-panel__heading"><h2 className="panel__title">Match review</h2><button type="button" className="text-button" onClick={onClose}>Close</button></div>
    {loading ? <LoadingState label="Loading review…" /> : error ? <ErrorState message={error} onRetry={reload} /> : !data ? <p className="panel__note">Match review is unavailable.</p> : <>
      <p className="panel__note">{formatDate(data.started_at)} · {queueLabel ?? data.game_mode ?? 'League of Legends'} · {data.duration_seconds ? `${Math.floor(data.duration_seconds / 60)}m ${data.duration_seconds % 60}s` : 'Duration unavailable'}</p>
      {data.participants.length === 0 ? <p className="panel__note">No post-game scoreboard was captured for this match. Reviews are collected while the League client remains open after the game.</p> : null}
      {data.teams.length ? <><h3>Team objectives</h3><div className="table-wrap"><table className="data-table"><thead><tr><th>Team</th><th>Result</th><th>Kills</th><th>Towers</th><th>Inhibitors</th><th>Dragons</th><th>Barons</th><th>Heralds</th></tr></thead><tbody>{data.teams.map((team, index) => <tr key={`${team.team_id}-${index}`}><td>{formatTeam(team.team_id, userTeamId)}</td><td>{team.win === true ? 'Win' : team.win === false ? 'Loss' : 'Unknown'}</td><td>{team.kills}</td><td>{team.towers}</td><td>{team.inhibitors}</td><td>{team.dragons}</td><td>{team.barons}</td><td>{team.heralds}</td></tr>)}</tbody></table></div></> : null}
      {data.swap_requests.length ? <><h3>Swap requests</h3><div className="table-wrap"><table className="data-table"><thead><tr><th>Direction</th><th>Position</th><th>Champions</th><th>Pick order</th><th>Outcome</th></tr></thead><tbody>{data.swap_requests.map((swap, index) => <tr key={`${swap.created_at}-${index}`}><td>{swap.request_direction ?? 'Unknown'}</td><td>{formatPosition(swap.user_position ?? swap.requester_position)}</td><td><ChampionLabel id={swap.user_champion_id} /> ↔ <ChampionLabel id={swap.counterpart_champion_id} /></td><td className="swap-pick-orders"><span>You: {swap.user_original_pick_order ?? '—'} → {swap.user_final_pick_order ?? '—'}</span>{swap.request_direction === 'incoming' ? <small>Requester: {swap.requester_original_pick_order ?? '—'} → {swap.requester_final_pick_order ?? '—'}</small> : null}</td><td>{swap.accepted === true ? 'Accepted' : swap.accepted === false ? 'Declined' : 'Unknown'}</td></tr>)}</tbody></table></div></> : null}
      {data.draft_picks.length ? <DraftPickReview picks={data.draft_picks} /> : null}
      {data.participants.length ? <><h3>Scoreboard</h3><div className="table-wrap"><table className="data-table"><thead><tr><th>Team</th><th>Position</th><th>Champion</th><th>K / D / A</th><th>CS</th><th>Gold</th><th>Champion damage</th><th>Vision</th><th>Items</th></tr></thead><tbody>{data.participants.map((player, index) => <tr key={`${player.team_id}-${player.team_position}-${index}`} className={player.is_user ? 'review-player--user' : undefined}><td>{formatTeam(player.team_id)}{player.win === true ? ' · Win' : player.win === false ? ' · Loss' : ''}</td><td>{formatPosition(player.team_position)}</td><td><ChampionLabel id={player.champion_id} /></td><td>{player.kills}/{player.deaths}/{player.assists}</td><td>{player.cs}</td><td>{player.gold_earned.toLocaleString()}</td><td>{player.damage_to_champions.toLocaleString()}</td><td>{player.vision_score}</td><td><ItemIcons items={player.items} /></td></tr>)}</tbody></table></div></> : null}
    </>}
  </section>
}

const DRAFT_POSITIONS = ['TOP', 'JUNGLE', 'MID', 'BOTTOM', 'SUPPORT']

function DraftPickReview({ picks }: { picks: MatchReviewDraftPick[] }) {
  const phases = [...new Set(picks.map((pick) => pick.phase_order))].sort((a, b) => a - b)
  const lanePicks = DRAFT_POSITIONS.flatMap((position) => {
    const ally = picks.find((pick) => pick.team_side === 'ally' && pick.final_position === position)
    const enemy = picks.find((pick) => pick.team_side === 'enemy' && pick.final_position === position)
    if (!ally || !enemy) return []
    const laterSide = ally.phase_order === enemy.phase_order
      ? 'Same phase'
      : ally.phase_order > enemy.phase_order
        ? 'Your team picked later'
        : 'Opponents picked later'
    return [{ position, ally, enemy, laterSide }]
  })

  return <>
    <h3>Lane pick timing</h3>
    <p className="panel__note">Later picks have the counterpick opportunity. Picks in the same phase are treated as simultaneous.</p>
    {lanePicks.length ? <div className="table-wrap"><table className="data-table"><thead><tr><th>Position</th><th>Your team</th><th>Opponents</th><th>Pick timing</th></tr></thead><tbody>{lanePicks.map(({ position, ally, enemy, laterSide }) => <tr key={position}><td>{formatPosition(position)}</td><td><ChampionLabel id={ally.champion_id} /></td><td><ChampionLabel id={enemy.champion_id} /></td><td>{laterSide}</td></tr>)}</tbody></table></div> : <p className="panel__note">Final positions are not available for enough picks to compare lane timing.</p>}
    <h3>Champion pick order</h3>
    <p className="panel__note">Groups preserve draft phases; champions listed in the same phase are not assumed to have been picked in sequence.</p>
    <div className="table-wrap"><table className="data-table"><thead><tr><th>Phase</th><th>Your team</th><th>Opponents</th></tr></thead><tbody>{phases.map((phase) => {
      const phasePicks = picks.filter((pick) => pick.phase_order === phase)
      return <tr key={phase}><td>{phase}</td><td><DraftPickList picks={phasePicks.filter((pick) => pick.team_side === 'ally')} /></td><td><DraftPickList picks={phasePicks.filter((pick) => pick.team_side === 'enemy')} /></td></tr>
    })}</tbody></table></div>
  </>
}

function DraftPickList({ picks }: { picks: MatchReviewDraftPick[] }) {
  if (!picks.length) return <span className="cell-placeholder">—</span>
  return <div className="draft-pick-list">{picks.map((pick) => <span className="draft-pick" key={`${pick.phase_order}-${pick.slot_in_phase}-${pick.team_side}`}><ChampionLabel id={pick.champion_id} /><small>#{pick.phase_order} · {formatPosition(pick.final_position ?? pick.position_at_pick)}</small></span>)}</div>
}
