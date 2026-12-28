/**
 * Type contracts mirrored from the Python core's Pydantic DTOs.
 *
 * Keep these in sync with `core/src/pick_tracker/services/dto.py` — the core
 * is the single source of truth and every field here must exist there.
 */

export type SwapStatus = 'accepted' | 'rejected' | 'pending' | 'none'

export interface PingResult {
  status: 'ok'
  version: string
  db_initialized: boolean
  collector: string
  collector_running: boolean
}

export interface OverviewStats {
  total_matches: number
  total_swap_requests: number
  accepted_swaps: number
  rejected_swaps: number
  unknown_swap_outcomes: number
  win_rate_after_accept: number
  win_rate_without_swap: number
  matches_with_accepted_swap: number
  matches_without_accepted_swap: number
  known_results_with_accepted_swap: number
  known_results_without_accepted_swap: number
  wins: number
  losses: number
  unknown_results: number
  overall_win_rate: number
  average_duration_seconds: number
  incoming_swap_requests: number
  outgoing_swap_requests: number
  incoming_acceptance_rate: number
  outgoing_acceptance_rate: number
  most_played_champion_id: number | null
  most_played_champion_games: number
  most_played_position: string | null
  most_played_position_games: number
  recent_matches: RecentMatch[]
}

export interface RecentMatch {
  match_id: number
  riot_match_id: string
  started_at: string | null
  queue_id: number | null
  game_mode: string | null
  duration_seconds: number | null
  user_position: string | null
  user_champion_id: number | null
  opponent_champion_id: number | null
  swap_status: SwapStatus
  player_win: boolean | null
}

export interface MatchReviewParticipant {
  participant_id: number | null
  team_id: number | null
  team_position: string | null
  champion_id: number | null
  is_user: boolean
  kills: number
  deaths: number
  assists: number
  cs: number
  gold_earned: number
  damage_to_champions: number
  vision_score: number
  wards_placed: number
  items: number[]
  win: boolean | null
}

export interface MatchReviewTeam {
  team_id: number | null
  is_user_team: boolean
  win: boolean | null
  kills: number
  towers: number
  inhibitors: number
  dragons: number
  barons: number
  heralds: number
}

export interface MatchReviewDraftPick {
  team_side: 'ally' | 'enemy'
  phase_order: number
  slot_in_phase: number
  champion_id: number
  position_at_pick: string | null
  final_position: string | null
}

export interface MatchReviewSwap {
  request_direction: 'incoming' | 'outgoing' | null
  user_position: string | null
  requester_position: string | null
  user_original_pick_order: number | null
  requester_original_pick_order: number | null
  user_final_pick_order: number | null
  requester_final_pick_order: number | null
  user_champion_id: number | null
  counterpart_champion_id: number | null
  accepted: boolean | null
  created_at: string
}

export type TimelineMetric =
  | 'gold'
  | 'current_gold'
  | 'xp'
  | 'level'
  | 'cs'
  | 'kills'
  | 'deaths'
  | 'assists'
  | 'wards_placed'
  | 'plates_destroyed'
  | 'outer_towers_destroyed'

export interface TimelineMetricPoint {
  time_seconds: number
  value: number | null
}

export interface TimelineParticipantSeries {
  participant_id: number
  team_id: number | null
  team_position: string | null
  champion_id: number | null
  is_user: boolean
  metrics: Record<TimelineMetric, TimelineMetricPoint[]>
}

export type TimelineNotice =
  | 'no_accepted_swap'
  | 'swap_partner_unresolved'
  | 'opponent_not_found'
  | 'participant_mapping_unresolved'

export interface MatchTimelineAnalysis {
  duration_seconds: number
  swap_partner: TimelineParticipantSeries | null
  comparison_target: TimelineParticipantSeries | null
  swap_direction: 'incoming' | 'outgoing' | null
  swap_accepted: boolean | null
  swap_partner_position: string | null
  swap_partner_champion_id: number | null
  unavailable_metrics: string[]
  notice: TimelineNotice | null
}

export interface MatchReview {
  match_id: number
  riot_match_id: string
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  queue_id: number | null
  game_mode: string | null
  patch_version: string | null
  player_win: boolean | null
  participants: MatchReviewParticipant[]
  teams: MatchReviewTeam[]
  draft_picks: MatchReviewDraftPick[]
  swap_requests: MatchReviewSwap[]
  timeline: MatchTimelineAnalysis | null
}

export interface SwapStats {
  total_requests: number
  accepted: number
  rejected: number
  unknown: number
  matches_with_accepted: number
  matches_with_rejected_only: number
  matches_without_requests: number
  known_results_when_accepted: number
  known_results_when_rejected: number
  known_results_without_requests: number
  win_rate_when_accepted: number
  win_rate_when_rejected: number
  win_rate_without_requests: number
}

export interface PositionStat {
  position: string | null
  requests: number
  accepted: number
  rejected: number
  unknown: number
  acceptance_rate: number
  known_results_when_accepted: number
  win_rate_when_accepted: number
}

export interface PositionStats {
  items: PositionStat[]
}

export interface PositionWinRateStat {
  position: string
  games: number
  wins: number
  win_rate: number
}

export interface PickOrderStat {
  pick_order: number
  games: number
  wins: number
  win_rate: number
}

export interface TimeBucketWinRateStat {
  bucket: number
  games: number
  wins: number
  win_rate: number | null
}

export interface TimingBreakdown {
  games: number
  wins: number
  win_rate: number
}

export interface PickTimingStats {
  before: TimingBreakdown
  same_phase: TimingBreakdown
  after: TimingBreakdown
}

export interface PositionPickTimingStat extends PickTimingStats {
  position: string
}

export interface ChampionWinRateStat {
  champion_id: number
  games: number
  wins: number
  win_rate: number
  win_rate_ci_low: number
  win_rate_ci_high: number
}

export interface SwapLanePickImpact {
  position: string
  team_side: 'blue' | 'red' | null
  queue_id: number | null
  swap_outcome: 'accepted' | 'rejected'
  timing: 'ally_after' | 'same_phase' | 'ally_before'
  patch_version: string | null
  ally_champion_id: number
  enemy_champion_id: number
  games: number
  wins: number
  win_rate: number
  win_rate_ci_low: number
  win_rate_ci_high: number
  gold_lead_samples: number
  gold_lead_rate_15: number | null
  gold_lead_ci_low_15: number
  gold_lead_ci_high_15: number
  plates_samples: number
  avg_plates_diff_14: number | null
  outer_towers_samples: number
  avg_outer_towers_diff_20: number | null
  gold_samples: number
  avg_gold_diff_15: number | null
  cs_samples: number
  avg_cs_diff_15: number | null
  xp_samples: number
  avg_xp_diff_15: number | null
  checkpoints: SwapLaneCheckpointStat[]
}

export interface SwapLaneCheckpointStat {
  minute: 10 | 15 | 20
  gold_samples: number
  avg_gold_diff: number | null
  cs_samples: number
  avg_cs_diff: number | null
  xp_samples: number
  avg_xp_diff: number | null
}

export interface SwapLaneImpactCoverage {
  accepted_swap_matches: number
  with_known_result: number
  with_resolved_lane_pair: number
  analyzed_matches: number
  rejected_swap_matches: number
  rejected_with_known_result: number
  rejected_with_resolved_lane_pair: number
  rejected_analyzed_matches: number
}

export interface SwapLaneMatchReport {
  riot_match_id: string
  started_at: string | null
  queue_id: number | null
  team_side: 'blue' | 'red' | null
  position: string
  swap_outcome: 'accepted' | 'rejected'
  ally_champion_id: number
  enemy_champion_id: number
  patch_version: string | null
  timing: 'ally_after' | 'same_phase' | 'ally_before'
  ally_pick_phase: number
  enemy_pick_phase: number
  player_win: boolean
  plates_diff_14: number | null
  outer_towers_diff_20: number | null
  gold_diff_10: number | null
  gold_diff_15: number | null
  gold_diff_20: number | null
  cs_diff_10: number | null
  cs_diff_15: number | null
  cs_diff_20: number | null
  xp_diff_10: number | null
  xp_diff_15: number | null
  xp_diff_20: number | null
}

export interface DraftStats {
  position_win_rates: PositionWinRateStat[]
  pick_order_stats: PickOrderStat[]
  weekday_win_rates: TimeBucketWinRateStat[]
  hour_win_rates: TimeBucketWinRateStat[]
  timing_overall: PickTimingStats
  timing_by_position: PositionPickTimingStat[]
  champion_win_rates: ChampionWinRateStat[]
  swap_lane_pick_impact: SwapLanePickImpact[]
  swap_lane_matches: SwapLaneMatchReport[]
  swap_lane_coverage: SwapLaneImpactCoverage
}

export interface MatchSummary {
  match_id: number
  riot_match_id: string
  started_at: string | null
  queue_id: number | null
  user_position: string | null
  user_champion_id: number | null
  opponent_champion_id: number | null
  swap_status: SwapStatus
  player_win: boolean | null
}

export interface MatchPage {
  items: MatchSummary[]
  total: number
  page: number
  page_size: number
  pages: number
  notice: string | null
}

export type SwapStatusFilter = 'any' | 'accepted' | 'rejected' | 'pending' | 'none'
export type ResultFilter = 'any' | 'win' | 'loss'

export interface MatchesListPayload {
  position?: string | null
  swap_status?: SwapStatusFilter
  result?: ResultFilter
  page?: number
  page_size?: number
}

export interface MatchReviewPayload {
  match_id: number
}

export interface LcuStatus {
  lockfile_path: string
  lockfile_found: boolean
  running: boolean
}

export interface AppSettings {
  app_version: string
  data_dir: string
  db_path: string
  user_puuid: string | null
  collector: string
  collector_running: boolean
  collector_detail?: string | null
  lcu: LcuStatus
}

export interface SettingsUpdatePayload {
  user_puuid?: string | null
  collector?: 'none' | 'mock' | 'lcu'
}
