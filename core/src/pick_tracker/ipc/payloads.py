"""Validated payload models for every IPC method."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "EmptyPayload",
    "MatchReviewPayload",
    "MatchesListPayload",
    "SettingsUpdatePayload",
    "SwapStatusFilter",
]

SwapStatusFilter = Literal["any", "accepted", "rejected", "pending", "none"]
ResultFilter = Literal["any", "win", "loss"]


class EmptyPayload(BaseModel):
    """Payload model for methods that take no arguments."""

    model_config = ConfigDict(extra="forbid")


class MatchesListPayload(BaseModel):
    """Filters and pagination for the match history table."""

    model_config = ConfigDict(extra="forbid")

    position: str | None = Field(default=None, max_length=16)
    swap_status: SwapStatusFilter = "any"
    result: ResultFilter = "any"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class MatchReviewPayload(BaseModel):
    """Identifier for a single local match review."""

    model_config = ConfigDict(extra="forbid")

    match_id: int = Field(ge=1)


class SettingsUpdatePayload(BaseModel):
    """Partial update of the persisted application settings."""

    model_config = ConfigDict(extra="forbid")

    user_puuid: str | None = Field(default=None, max_length=78)
    collector: Literal["none", "mock", "lcu"] | None = None
