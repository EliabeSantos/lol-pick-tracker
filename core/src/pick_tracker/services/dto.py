"""Service-layer DTOs: the exact shapes returned over IPC.

These are internal contracts between the core and the desktop shell.  They are
independent from Riot API payloads (see ``pick_tracker.integrations``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "AppSettings",
    "ChampionWinRateStat",
    "DraftStats",
    "LcuStatus",
    "MatchPage",
    "MatchReview",
    "MatchReviewDraftPick",
    "MatchReviewParticipant",
    "MatchReviewSwap",
    "MatchReviewTeam",
    "MatchSummary",
    "MatchTimelineAnalysis",
    "OverviewStats",
    "PickOrderStat",
    "PickTimingStats",
    "PingResult",
    "PositionPickTimingStat",
    "PositionStat",
    "PositionStats",
    "PositionWinRateStat",
    "SwapLaneCheckpointStat",
    "SwapLaneImpactCoverage",
    "SwapLaneMatchReport",
    "SwapLanePickImpact",
    "SwapStats",
    "TimelineMetric",
    "TimelineMetricPoint",
    "TimelineParticipantSeries",
    "TimingBreakdown",
]

SwapStatus = Literal["accepted", "rejected", "pending", "none"]


class _Dto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PingResult(_Dto):
    status: Literal["ok"]
    version: str
    db_initialized: bool
    collector: str
    collector_running: bool


class RecentMatch(_Dto):
    match_id: int
    riot_match_id: str
    started_at: datetime | None
    queue_id: int | None
    game_mode: str | None
    duration_seconds: int | None
    user_position: str | None
    user_champion_id: int | None
    opponent_champion_id: int | None
    swap_status: SwapStatus
    player_win: bool | None


class OverviewStats(_Dto):
    total_matches: int
    total_swap_requests: int
    accepted_swaps: int
    rejected_swaps: int
    unknown_swap_outcomes: int
    win_rate_after_accept: float
    win_rate_without_swap: float
    matches_with_accepted_swap: int
    matches_without_accepted_swap: int
    known_results_with_accepted_swap: int
    known_results_without_accepted_swap: int
    wins: int
    losses: int
    unknown_results: int
    overall_win_rate: float
    average_duration_seconds: int
    incoming_swap_requests: int
    outgoing_swap_requests: int
    incoming_acceptance_rate: float
    outgoing_acceptance_rate: float
    most_played_champion_id: int | None
    most_played_champion_games: int
    most_played_position: str | None
    most_played_position_games: int
    recent_matches: list[RecentMatch]


class SwapStats(_Dto):
    total_requests: int
    accepted: int
    rejected: int
    unknown: int
    matches_with_accepted: int
    matches_with_rejected_only: int
    matches_without_requests: int
    known_results_when_accepted: int
    known_results_when_rejected: int
    known_results_without_requests: int
    win_rate_when_accepted: float
    win_rate_when_rejected: float
    win_rate_without_requests: float


class PositionStat(_Dto):
    position: str | None
    requests: int
    accepted: int
    rejected: int
    unknown: int
    acceptance_rate: float
    known_results_when_accepted: int
    win_rate_when_accepted: float


class PositionStats(_Dto):
    items: list[PositionStat]


class PositionWinRateStat(_Dto):
    position: str
    games: int
    wins: int
    win_rate: float


class PickOrderStat(_Dto):
    pick_order: int
    games: int
    wins: int
    win_rate: float


class TimeBucketWinRateStat(_Dto):
    bucket: int
    games: int
    wins: int
    win_rate: float | None


class TimingBreakdown(_Dto):
    games: int
    wins: int
    win_rate: float


class PickTimingStats(_Dto):
    before: TimingBreakdown
    same_phase: TimingBreakdown
    after: TimingBreakdown


class PositionPickTimingStat(PickTimingStats):
    position: str


class ChampionWinRateStat(_Dto):
    champion_id: int
    games: int
    wins: int
    win_rate: float
    win_rate_ci_low: float
    win_rate_ci_high: float


class SwapLaneCheckpointStat(_Dto):
    minute: Literal[10, 15, 20]
    gold_samples: int
    avg_gold_diff: float | None
    cs_samples: int
    avg_cs_diff: float | None
    xp_samples: int
    avg_xp_diff: float | None


class SwapLaneImpactCoverage(_Dto):
    accepted_swap_matches: int = 0
    with_known_result: int = 0
    with_resolved_lane_pair: int = 0
    analyzed_matches: int = 0
    rejected_swap_matches: int = 0
    rejected_with_known_result: int = 0
    rejected_with_resolved_lane_pair: int = 0
    rejected_analyzed_matches: int = 0


class SwapLanePickImpact(_Dto):
    position: str
    team_side: Literal["blue", "red"] | None = None
    queue_id: int | None = None
    swap_outcome: Literal["accepted", "rejected"]
    timing: Literal["ally_after", "same_phase", "ally_before"]
    patch_version: str | None
    ally_champion_id: int
    enemy_champion_id: int
    games: int
    wins: int
    win_rate: float
    win_rate_ci_low: float
    win_rate_ci_high: float
    gold_lead_samples: int
    gold_lead_rate_15: float | None
    gold_lead_ci_low_15: float
    gold_lead_ci_high_15: float
    plates_samples: int
    avg_plates_diff_14: float | None
    outer_towers_samples: int
    avg_outer_towers_diff_20: float | None
    gold_samples: int
    avg_gold_diff_15: float | None
    cs_samples: int
    avg_cs_diff_15: float | None
    xp_samples: int
    avg_xp_diff_15: float | None
    checkpoints: list[SwapLaneCheckpointStat] = Field(default_factory=list)


class SwapLaneMatchReport(_Dto):
    riot_match_id: str
    started_at: datetime | None
    queue_id: int | None
    team_side: Literal["blue", "red"] | None = None
    position: str
    swap_outcome: Literal["accepted", "rejected"]
    ally_champion_id: int
    enemy_champion_id: int
    patch_version: str | None
    timing: Literal["ally_after", "same_phase", "ally_before"]
    ally_pick_phase: int
    enemy_pick_phase: int
    player_win: bool
    plates_diff_14: int | None
    outer_towers_diff_20: int | None
    gold_diff_10: int | None
    gold_diff_15: int | None
    gold_diff_20: int | None
    cs_diff_10: int | None
    cs_diff_15: int | None
    cs_diff_20: int | None
    xp_diff_10: int | None
    xp_diff_15: int | None
    xp_diff_20: int | None


class DraftStats(_Dto):
    position_win_rates: list[PositionWinRateStat]
    pick_order_stats: list[PickOrderStat]
    weekday_win_rates: list[TimeBucketWinRateStat] = Field(default_factory=list)
    hour_win_rates: list[TimeBucketWinRateStat] = Field(default_factory=list)
    timing_overall: PickTimingStats
    timing_by_position: list[PositionPickTimingStat]
    champion_win_rates: list[ChampionWinRateStat]
    swap_lane_pick_impact: list[SwapLanePickImpact] = Field(default_factory=list)
    swap_lane_matches: list[SwapLaneMatchReport] = Field(default_factory=list)
    swap_lane_coverage: SwapLaneImpactCoverage = Field(default_factory=SwapLaneImpactCoverage)


class MatchSummary(_Dto):
    match_id: int
    riot_match_id: str
    started_at: datetime | None
    queue_id: int | None
    user_position: str | None
    user_champion_id: int | None
    opponent_champion_id: int | None
    swap_status: SwapStatus
    player_win: bool | None


class MatchReviewParticipant(_Dto):
    participant_id: int | None = None
    team_id: int | None
    team_position: str | None
    champion_id: int | None
    is_user: bool
    kills: int
    deaths: int
    assists: int
    cs: int
    gold_earned: int
    damage_to_champions: int
    vision_score: int
    wards_placed: int
    items: list[int]
    win: bool | None


class MatchReviewTeam(_Dto):
    team_id: int | None
    is_user_team: bool
    win: bool | None
    kills: int
    towers: int
    inhibitors: int
    dragons: int
    barons: int
    heralds: int


class MatchReviewDraftPick(_Dto):
    team_side: Literal["ally", "enemy"]
    phase_order: int
    slot_in_phase: int
    champion_id: int
    position_at_pick: str | None
    final_position: str | None


class MatchReviewSwap(_Dto):
    request_direction: Literal["incoming", "outgoing"] | None
    user_position: str | None
    requester_position: str | None
    user_original_pick_order: int | None
    requester_original_pick_order: int | None
    user_final_pick_order: int | None
    requester_final_pick_order: int | None
    user_champion_id: int | None
    counterpart_champion_id: int | None
    accepted: bool | None
    created_at: datetime


TimelineMetric = Literal[
    "gold",
    "current_gold",
    "xp",
    "level",
    "cs",
    "kills",
    "deaths",
    "assists",
    "wards_placed",
    "plates_destroyed",
    "outer_towers_destroyed",
]


class TimelineMetricPoint(_Dto):
    time_seconds: float
    value: int | None


class TimelineParticipantSeries(_Dto):
    participant_id: int
    team_id: int | None
    team_position: str | None
    champion_id: int | None
    is_user: bool
    metrics: dict[TimelineMetric, list[TimelineMetricPoint]]


class MatchTimelineAnalysis(_Dto):
    duration_seconds: float
    swap_partner: TimelineParticipantSeries | None
    comparison_target: TimelineParticipantSeries | None
    swap_direction: Literal["incoming", "outgoing"] | None
    swap_accepted: bool | None
    swap_partner_position: str | None
    swap_partner_champion_id: int | None
    unavailable_metrics: list[str]
    notice: (
        Literal[
            "no_accepted_swap",
            "swap_partner_unresolved",
            "opponent_not_found",
            "participant_mapping_unresolved",
        ]
        | None
    ) = None


class MatchReview(_Dto):
    match_id: int
    riot_match_id: str
    started_at: datetime | None
    ended_at: datetime | None
    duration_seconds: int | None
    queue_id: int | None
    game_mode: str | None
    patch_version: str | None = None
    player_win: bool | None
    participants: list[MatchReviewParticipant]
    teams: list[MatchReviewTeam]
    draft_picks: list[MatchReviewDraftPick]
    swap_requests: list[MatchReviewSwap]
    timeline: MatchTimelineAnalysis | None = None


class MatchPage(_Dto):
    items: list[MatchSummary]
    total: int
    page: int
    page_size: int
    pages: int
    notice: str | None = None


class LcuStatus(_Dto):
    lockfile_path: str
    lockfile_found: bool
    running: bool


class AppSettings(_Dto):
    app_version: str
    data_dir: str
    db_path: str
    user_puuid: str | None
    collector: str
    collector_running: bool
    collector_detail: str | None = None
    lcu: LcuStatus
