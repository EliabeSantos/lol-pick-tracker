import { useCoreQuery } from '../hooks/useCoreQuery'
import type { OverviewStats } from '../types/core'
import { formatDate, formatPercent, formatPosition, SWAP_STATUS_LABELS } from '../utils/format'
import ChampionLabel from '../components/ChampionLabel'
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
        <StatCard label="Overall win rate" value={formatPercent(data.overall_win_rate)} hint={`${data.wins} wins · ${data.losses} losses`} />
        <StatCard label="Average match length" value={formatDuration(data.average_duration_seconds)} />
        <StatCard label="Incoming requests accepted" value={formatPercent(data.incoming_acceptance_rate)} hint={`${data.incoming_swap_requests} incoming requests`} />
        <StatCard label="Outgoing requests accepted" value={formatPercent(data.outgoing_acceptance_rate)} hint={`${data.outgoing_swap_requests} outgoing requests`} />
        <StatCard label="Most played champion" value={<ChampionLabel id={data.most_played_champion_id} />} hint={`${data.most_played_champion_games} games`} />
        <StatCard label="Most played position" value={formatPosition(data.most_played_position)} hint={`${data.most_played_position_games} games`} />
      </section>

      <section className="panel" aria-label="Recent matches">
        <h2 className="panel__title">Recent matches</h2>
        {data.recent_matches.length ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Date</th><th>Position</th><th>Champion</th><th>Opponent</th><th>Duration</th><th>Swap</th><th>Result</th></tr></thead>
              <tbody>{data.recent_matches.map((match) => <tr key={match.match_id}>
                <td>{formatDate(match.started_at)}</td><td>{formatPosition(match.user_position)}</td>
                <td><ChampionLabel id={match.user_champion_id} /></td><td><ChampionLabel id={match.opponent_champion_id} /></td>
                <td>{formatDuration(match.duration_seconds ?? 0)}</td><td>{SWAP_STATUS_LABELS[match.swap_status] ?? match.swap_status}</td>
                <td>{match.player_win === true ? 'Win' : match.player_win === false ? 'Loss' : 'Pending'}</td>
              </tr>)}</tbody>
            </table>
          </div>
        ) : <p className="panel__note">Post-game reviews will appear here after a match is completed.</p>}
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

function formatDuration(seconds: number) {
  if (!seconds) return '—'
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}
