"""Shared exceptions for integration boundaries."""

from __future__ import annotations

__all__ = ["IntegrationError", "IntegrationUnavailable"]


class IntegrationError(Exception):
    """Base class for integration failures."""


class IntegrationUnavailable(IntegrationError):
    """The integration exists as an interface but is not available yet.

    Raised deliberately instead of returning fabricated data - the application
    must keep working (and stay honest) when Riot services are unreachable.
    """
