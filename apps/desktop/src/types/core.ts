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
}

export interface SwapStats {
  total_requests: number
  accepted: number
  rejected: number
  unknown: number
  matches_with_accepted: number
  matches_with_rejected_only: number
  matches_without_requests: number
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
  win_rate_when_accepted: number
}

export interface PositionStats {
  items: PositionStat[]
}

export interface MatchSummary {
  match_id: number
  riot_match_id: string
  started_at: string | null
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
