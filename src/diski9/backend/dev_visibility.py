"""Whether development rounds are visible to this process (CP9.7 Stage 4B, owner-approved
Option B). One switch for both the Weekly Challenge pages and Lucy's portfolio tools, so
the two always agree. Off unless ``DISKI9_SHOW_DEVELOPMENT_ROUNDS=1`` is set for the
process (the live launcher sets it only for a session started with
``--development-rounds``); refused in a production environment. Development rounds carry
synthetic market prices, for evaluation only."""

from __future__ import annotations

import os
from collections.abc import Mapping

FLAG = "DISKI9_SHOW_DEVELOPMENT_ROUNDS"


def development_rounds_visible(environ: Mapping[str, str] | None = None) -> bool:
    env = os.environ if environ is None else environ
    on = env.get(FLAG) == "1"
    if on:
        from diski9.backend.db.settings import BackendDatabaseSettings

        if BackendDatabaseSettings().environment == "production":
            raise RuntimeError(f"{FLAG} is refused in production")
    return on


__all__ = ["FLAG", "development_rounds_visible"]
