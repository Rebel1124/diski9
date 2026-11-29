"""One view of a rolling-entry round for every participant page (Phase 8 R4-C).

Home, the fixture list, the builder, the tracker, the Match Lab and the review all
read the **same** published ``(round view, latest edition)`` pair (the backend's
cached read), and derive from it, with the same rules the services use:

* competitive availability: ``editions.availability`` on that edition (so Home's
  count and status always match the builder; never a second database read);
* the per-fixture cutoff (the round's bound schedule buffer, ``rolling.closed_fixtures``);
* the published universe (edition 1): membership is frozen at publication, eligibility
  is not, so a universe fixture missing from the latest edition is "not currently
  eligible", never forgotten;
* why a draft selection cannot be used now (``problems``). A draft selection is never
  removed by any of this; the participant decides.

Historical (``settle/v1``) rounds never come here (:func:`context` returns None), so
their frozen snapshot, common deadline and identity rules are unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

CLOSED, UNAVAILABLE, STALE = "closed", "unavailable", "stale"
REASON_TEXT = {
    CLOSED: "Selections for this match have closed (15 minutes before kick-off). Replace it "
    "before you submit.",
    UNAVAILABLE: "Temporarily unavailable at the latest prices. It stays in your draft and "
    "can be used again if it becomes eligible, or you can replace it.",
    STALE: "Its price is being updated. You can submit once a fresh price is published.",
}
REASON_TAG = {CLOSED: "Closed", UNAVAILABLE: "Temporarily unavailable", STALE: "Price updating"}


@dataclass(frozen=True)
class Rolling:
    view: object  # rounds.RoundView
    snap: object  # the latest edition (RoundSnapshot)
    universe: object  # edition 1 (RoundSnapshot): the published fixture membership
    now: datetime
    buffer: int  # fixture cutoff minutes (the bound schedule's deadline buffer)
    availability: object  # editions.Availability of ``snap`` at ``now``

    # ------------------------------------------------------------ fixtures
    def fixture(self, fid):
        """A universe fixture (latest edition first, else as published), or None."""
        for s in (self.snap, self.universe):
            try:
                return s.fixture(int(fid))
            except (KeyError, ValueError, TypeError):
                continue
        return None

    def cutoff(self, fid) -> datetime | None:
        from diski9.backend.services import rolling

        fx = self.fixture(fid)
        return rolling.fixture_cutoff(fx.kickoff, self.buffer) if fx is not None else None

    def closed(self, fid) -> bool:
        from diski9.backend.services import rolling

        fx = self.fixture(fid)
        kick = {int(fid): fx.kickoff} if fx is not None else {}
        return bool(rolling.closed_fixtures(kick, [fid], self.now, self.buffer))

    def ineligible_fixtures(self) -> list:
        """Universe fixtures without any offer in the latest edition, not yet closed."""
        offered = {o.fixture_id for o in self.snap.outcomes}
        return [f for f in self.universe.fixtures
                if f.fixture_id not in offered and not self.closed(f.fixture_id)]  # fmt: skip

    # ------------------------------------------------------------ selections
    def problem(self, key) -> str | None:
        """Why a draft selection cannot be confirmed now (None = usable): ``closed``
        (past its cutoff), ``unavailable`` (not offered or not eligible in the latest
        edition) or ``stale`` (price evidence too old). The same order and rules as the
        review service."""
        from diski9.backend.services import editions
        from diski9.challenge.structured import assess_outcome

        from .service import parse_key

        k = parse_key(key) if isinstance(key, str) else key
        if self.closed(k[0]):
            return CLOSED
        o = self.snap.outcome(k)
        if o is None or not assess_outcome(o, self.snap.snapshot_at, self.snap.config).eligible:
            return UNAVAILABLE
        return STALE if editions.offer_problem(o, self.now) is not None else None

    def problems(self, keys) -> dict[str, str]:
        return {k: p for k in keys or () if (p := self.problem(k)) is not None}

    def held(self, keys) -> list[str]:
        """Draft selections that take no part in the builder's rules now (not offered or
        not eligible in the latest edition); they keep their match."""
        return [k for k in keys or () if self.problem(k) == UNAVAILABLE]

    def label(self, key, meta: dict | None = None) -> str:
        from . import components as c
        from .service import parse_key

        k = parse_key(key)
        o = self.snap.outcome(k)
        fx = self.fixture(k[0])
        if o is not None and fx is not None:
            return f"{fx.home} v {fx.away}: {c.outcome_text(o)}"
        saved = ((meta or {}).get(key) or {}).get("label")
        if saved:
            return saved
        return f"{fx.home} v {fx.away}" if fx is not None else key


def is_rolling_view(view) -> bool:
    from diski9.backend.services import rolling

    return rolling.is_rolling(getattr(view, "rules_version", None))


def availability_of(snap, view, now, buffer: int):
    from diski9.backend.services import editions
    from diski9.challenge.config import get_config

    return editions.availability(snap, get_config(view.config_version), now, buffer)


def context(service, snap=None) -> Rolling | None:
    """The rolling view of a rolling-entry round, or None only for a round that is not
    rolling (no backend, the demonstration round, a historical round).

    ``snap`` (an edition the caller is rendering or migrating against) is used **as
    given**: an edition published between two reads never turns a rolling round into
    "not rolling" (R4-C refinement). Its round is identified by its code from the
    backend's own records, so a cache expiry or a failed read in between does not either.
    If the round's extras cannot be read, the view falls back to the edition itself as
    the universe and the rolling cutoff constant (display only; the services enforce the
    real cutoff at confirmation). One cached read; never a provider request."""
    from diski9.backend.services import rolling

    from . import persist

    b = persist.backend_of(service)
    if b is None or (snap is not None and snap.is_demo):
        return None
    found = b.published()
    view, current = found if found else (None, None)
    if snap is None:
        snap = current
    elif view is None or view.code != snap.round_id:
        view = b.view_for(snap.round_id) if hasattr(b, "view_for") else None
    if view is None or snap is None or not is_rolling_view(view):
        return None
    try:
        buffer, universe = b.round_extras(view)
    except Exception:  # noqa: BLE001 - degraded display, still the rolling rules
        buffer, universe = rolling.ROLLING_FIXTURE_CUTOFF_MINUTES, snap
    now = service.now()
    return Rolling(view, snap, universe, now, buffer, availability_of(snap, view, now, buffer))


__all__ = ["CLOSED", "REASON_TAG", "REASON_TEXT", "Rolling", "STALE", "UNAVAILABLE", "context",
           "is_rolling_view"]  # fmt: skip
