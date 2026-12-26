import type { MatchReviewParticipant, MatchReviewSwap } from '../types/core'

type SwapStatsChartsProps = {
  participants: MatchReviewParticipant[]
  swapRequests: MatchReviewSwap[]
  userTeamId: number | null
}

/* @ts-expect-error: userTeamId prop is received from parent but not used in this component */
function SwapStatsCharts({ participants, swapRequests, _userTeamId }: SwapStatsChartsProps) {
  // Encontrar o participante do usuário
  const userParticipant = participants.find(
    (p: MatchReviewParticipant): boolean => p.is_user
  )
  if (!userParticipant) return null

  // Encontrar solicitação de swap
  const swapRequest = swapRequests.find((sr) => sr.accepted !== undefined)

  // Encontrar o oponente da mesma lane do swap
  const swapOpponent = swapRequest
    ? participants.find(
        (p: MatchReviewParticipant): boolean =>
          p.team_position === userParticipant.team_position &&
          !p.is_user &&
          p.champion_id !== userParticipant.champion_id
      )
    : null

  // Se não houver dados de swap, não mostrar gráficos
  if (!swapRequest || !swapOpponent) return null

  // Dados para os gráficos do usuário
  const userStats = {
    kills: userParticipant.kills,
    deaths: userParticipant.deaths,
    assists: userParticipant.assists,
    cs: userParticipant.cs,
    gold_earned: userParticipant.gold_earned,
    damage_to_champions: userParticipant.damage_to_champions,
  }

  // Dados para os gráficos do oponente
  const opponentStats = {
    kills: swapOpponent.kills,
    deaths: swapOpponent.deaths,
    assists: swapOpponent.assists,
    cs: swapOpponent.cs,
    gold_earned: swapOpponent.gold_earned,
    damage_to_champions: swapOpponent.damage_to_champions,
  }

  return (
    <section className="review-section" aria-labelledby="swap-stats-title">
      <div className="review-section__heading">
        <div>
          <h3 id="swap-stats-title">Swap Stats</h3>
          <p>Comparative stats for swap analysis</p>
        </div>
      </div>
      <div className="review-stats-charts">
        {/* Estatísticas do Usuário */}
        <div className="stats-grid">
          <div className="stat-card">
            <span>Kills: {userStats.kills}</span>
          </div>
          <div className="stat-card">
            <span>Kills: {opponentStats.kills}</span>
          </div>
        </div>
        <div className="stats-grid">
          <div className="stat-card">
            <span>Deaths: {userStats.deaths}</span>
          </div>
          <div className="stat-card">
            <span>Deaths: {opponentStats.deaths}</span>
          </div>
        </div>
        <div className="stats-grid">
          <div className="stat-card">
            <span>Assists: {userStats.assists}</span>
          </div>
          <div className="stat-card">
            <span>Assists: {opponentStats.assists}</span>
          </div>
        </div>
        <div className="stats-grid">
          <div className="stat-card">
            <span>CS: {userStats.cs.toLocaleString()}</span>
          </div>
          <div className="stat-card">
            <span>CS: {opponentStats.cs.toLocaleString()}</span>
          </div>
        </div>
        <div className="stats-grid">
          <div className="stat-card">
            <span>Gold: {userStats.gold_earned.toLocaleString()} Gold</span>
          </div>
          <div className="stat-card">
            <span>Gold: {opponentStats.gold_earned.toLocaleString()} Gold</span>
          </div>
        </div>
        <div className="stats-grid">
          <div className="stat-card">
            <span>Damage: {userStats.damage_to_champions.toLocaleString()} Damage</span>
          </div>
          <div className="stat-card">
            <span>Damage: {opponentStats.damage_to_champions.toLocaleString()} Damage</span>
          </div>
        </div>
      </div>
    </section>
  )
}

export default SwapStatsCharts
