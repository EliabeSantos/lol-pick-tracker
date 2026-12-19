"""Integration boundaries: Riot REST API and local League client (LCU).

Both modules are interfaces-first: they expose typed contracts and honest
failure modes without performing any network or client communication yet.
"""

from pick_tracker.integrations.base import IntegrationError, IntegrationUnavailable
from pick_tracker.integrations.lcu import (
    LcuClient,
    LcuConnectionInfo,
    LcuConnectionProbe,
    create_lcu_client,
    default_lockfile_path,
    parse_lockfile,
    probe_lockfile,
)
from pick_tracker.integrations.riot_api import (
    RiotApiClient,
    RiotApiConfig,
    RiotMatchDto,
    create_riot_client,
)

__all__ = [
    "IntegrationError",
    "IntegrationUnavailable",
    "LcuClient",
    "LcuConnectionInfo",
    "LcuConnectionProbe",
    "RiotApiClient",
    "RiotApiConfig",
    "RiotMatchDto",
    "create_lcu_client",
    "create_riot_client",
    "default_lockfile_path",
    "parse_lockfile",
    "probe_lockfile",
]
