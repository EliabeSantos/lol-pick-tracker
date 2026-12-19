"""Service-layer DTOs: the exact shapes returned over IPC.

These are internal contracts between the core and the desktop shell.  They are
independent from Riot API payloads (see ``pick_tracker.integrations``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

__all__ = [
    "AppSettings",
    "LcuStatus",
    "MatchPage",
    "MatchSummary",
    "OverviewStats",
    "PingResult",
    "PositionStat",
    "PositionStats",
    "SwapStats",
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


class SwapStats(_Dto):
    total_requests: int
    accepted: int
    rejected: int
    unknown: int
    matches_with_accepted: int
    matches_with_rejected_only: int
    matches_without_requests: int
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
    win_rate_when_accepted: float


class PositionStats(_Dto):
    items: list[PositionStat]


class MatchSummary(_Dto):
    match_id: int
    riot_match_id: str
    started_at: datetime | None
    user_position: str | None
    user_champion_id: int | None
    opponent_champion_id: int | None
    swap_status: SwapStatus
    player_win: bool | None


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
