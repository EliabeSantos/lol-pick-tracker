"""Riot REST API integration boundary (interface only, milestone 1).

Scope and limitations
---------------------
* The Riot API is a *remote*, rate-limited service requiring an API key.  No
  request is performed by this module yet: the concrete HTTP client will be
  added once the data requirements of the ingestion pipeline are settled.
* :class:`RiotMatchDto` is a **normalised, partial** view of a match - it is
  deliberately not a mirror of Riot's payload.  Mapping external formats to
  domain objects happens in the ingestion layer, keeping domain models
  independent from Riot response shapes (see ``docs/DATA_MODEL.md``).
* The API key is read from the environment (``RIOT_API_KEY``) and must never be
  committed to Git (see ``docs/RIOT_COMPLIANCE.md``).
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from pick_tracker.integrations.base import IntegrationUnavailable

__all__ = [
    "RiotApiClient",
    "RiotApiConfig",
    "RiotMatchDto",
    "UnconfiguredRiotClient",
    "create_riot_client",
]


class RiotApiConfig(BaseModel):
    """Configuration for the Riot API client (never stored in the database)."""

    model_config = ConfigDict(extra="forbid")

    api_key: str | None = None
    region: str = "euw1"

    @classmethod
    def from_env(cls) -> RiotApiConfig:
        return cls(
            api_key=os.environ.get("RIOT_API_KEY") or None,
            region=os.environ.get("RIOT_REGION", "euw1"),
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


class RiotMatchDto(BaseModel):
    """Normalised subset of a Riot match used by the ingestion pipeline."""

    model_config = ConfigDict(extra="forbid")

    riot_match_id: str
    game_start: datetime | None = None
    game_duration: int | None = None
    queue_id: int | None = None
    game_mode: str | None = None


@runtime_checkable
class RiotApiClient(Protocol):
    """Typed boundary for Riot API access (match history / match details)."""

    def is_configured(self) -> bool:
        """Return True when credentials are available."""
        ...

    def get_match_ids(self, puuid: str) -> list[str]:
        """Return known match ids for a player, newest first."""
        ...

    def get_match(self, riot_match_id: str) -> RiotMatchDto:
        """Return a normalised match, or raise :class:`IntegrationUnavailable`."""
        ...


class UnconfiguredRiotClient:
    """Placeholder client that fails loudly instead of inventing data."""

    def __init__(self, config: RiotApiConfig) -> None:
        self._config = config

    def is_configured(self) -> bool:
        return self._config.configured

    def get_match_ids(self, _puuid: str) -> list[str]:
        raise IntegrationUnavailable(
            "Riot API client is not implemented yet (milestone 1 provides the "
            "interface only). Set RIOT_API_KEY once the HTTP client lands; see "
            "docs/RIOT_COMPLIANCE.md."
        )

    def get_match(self, _riot_match_id: str) -> RiotMatchDto:
        raise IntegrationUnavailable(
            "Riot API client is not implemented yet; see docs/RIOT_COMPLIANCE.md."
        )


def create_riot_client(config: RiotApiConfig | None = None) -> RiotApiClient:
    """Factory: always returns a client; milestone 1 returns the stub."""
    resolved = config or RiotApiConfig.from_env()
    return UnconfiguredRiotClient(resolved)
