"""API-Football v3 provider package.

The public names below are loaded **lazily** (PEP 562; Phase 9 CP9.4-A, decision
D-A1). ``from diski9.api_football import ApiFootballClient`` works exactly as before,
but importing the package, or its pure market definitions in
:mod:`diski9.api_football.markets`, no longer loads the HTTP client, ``httpx``, the
rate limiter or the provider settings. Provider-free readers (the odds readers and
``diski9.football_tools``) can therefore use the market enums with no path to the
client. The same objects are returned, so identity, ``isinstance`` checks and
monkeypatching behave as before.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

# public name -> the submodule that defines it
_EXPORTS = {
    "ApiFootballAuthError": "errors",
    "ApiFootballClient": "client",
    "ApiFootballError": "errors",
    "ApiFootballHTTPError": "errors",
    "ApiFootballQuotaExceededError": "errors",
    "ApiFootballRateLimitError": "errors",
    "ApiFootballResponseError": "errors",
    "ApiResponse": "client",
    "ForbiddenEndpointError": "errors",
    "QuotaGuardError": "errors",
}

__all__ = [
    "ApiFootballAuthError",
    "ApiFootballClient",
    "ApiFootballError",
    "ApiFootballHTTPError",
    "ApiFootballQuotaExceededError",
    "ApiFootballRateLimitError",
    "ApiFootballResponseError",
    "ApiResponse",
    "ForbiddenEndpointError",
    "QuotaGuardError",
]

if TYPE_CHECKING:  # pragma: no cover - static analysis only
    from .client import ApiFootballClient, ApiResponse
    from .errors import (
        ApiFootballAuthError,
        ApiFootballError,
        ApiFootballHTTPError,
        ApiFootballQuotaExceededError,
        ApiFootballRateLimitError,
        ApiFootballResponseError,
        ForbiddenEndpointError,
        QuotaGuardError,
    )


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f".{module}", __name__), name)
    globals()[name] = value  # later lookups bypass __getattr__
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *__all__})
