"""Shared matchup identity for Your View context stamps (Phase 8 identity correction,
register P8-IDENT). Pure: no database, no app or backend imports, so the Match Lab, the
Your View service and the Weekly Challenge all apply exactly the same rule.

Concepts kept apart (see ``docs/architecture/phase8_identity_architecture.md``):

* the **matchup identity** - ``(competition, season, home team, away team)`` and the
  start of its current uninterrupted period, recorded by ``fixture_versions``
  (``db.fixture_history``);
* the **numerical baseline identity** - the State A or State B stamp
  (``<method>|<fixture>|<home>|<away>``), which never proves a matchup on its own;
* the **Your View context stamp** - the baseline stamp plus, only when the fixture's
  identity history does not start at its first sighting, a readable **matchup marker**
  appended to the method field: ``<method>~<marker>|<fixture>|<home>|<away>``.

The marker is the first :data:`MARKER_LEN` hex characters of the SHA-256 of the
history's identity tag (``"<comp>:<season>:<home>:<away>@<period start>"``). A fixture
whose matchup never changed has no marker, so every existing stamp is unchanged. The
stamp still matches the existing validation pattern (method field: 1-32 characters,
no ``|`` or whitespace), so nothing that stores or validates stamps changes.

Compatibility of a saved view with the current context: the two markers must be
equal (both absent, or the same period). Numerical equality never establishes it, and
a marker can never be re-created by returning to an earlier pairing, because the
period start is part of the tag.
"""

from __future__ import annotations

import hashlib
import re

SEP = "~"
MARKER_LEN = 10
_MARKER_RE = re.compile(rf"^[0-9a-f]{{{MARKER_LEN}}}$")

# why a saved view is not applied (app wording keys)
TEAMS, REVERSED, COMPETITION, SEASON, RETURNED, UNVERIFIED = (
    "teams", "reversed", "competition", "season", "returned", "unverified",
)  # fmt: skip


def identity_tag(identity, since) -> str:
    """The identity tag of one matchup period: ``"<comp>:<season>:<home>:<away>@<start>"``
    (``since`` a timezone-aware datetime). ``db.fixture_history`` and the research
    provenance contract (CP9.5-D) both build tags here, so a marker is always derived
    the same way."""
    comp, season, home, away = identity
    return f"{comp}:{season}:{home}:{away}@{since.isoformat()}"


def marker(tag: str | None) -> str | None:
    """The readable matchup marker of an identity tag (None for None)."""
    if tag is None:
        return None
    return hashlib.sha256(tag.encode()).hexdigest()[:MARKER_LEN]


def with_marker(stamp: str | None, mark: str | None) -> str | None:
    """``stamp`` with ``mark`` appended to its method field (unchanged when either is
    None). A stamp that already carries a marker is never marked twice."""
    if stamp is None or mark is None:
        return stamp
    method, rest = stamp.split("|", 1)
    if split_method(method)[1] is not None:
        raise ValueError("stamp already carries a matchup marker")
    return f"{method}{SEP}{mark}|{rest}"


def split_method(method: str) -> tuple[str, str | None]:
    """``(base method, marker or None)`` of a stamp's method field. A ``~`` suffix that
    is not a well-formed marker is left in the base (and so never matches a marker)."""
    base, sep, tail = method.rpartition(SEP)
    if sep and base and _MARKER_RE.match(tail):
        return base, tail
    return method, None


def stamp_marker(stamp: str | None) -> str | None:
    """The matchup marker of a context stamp, or None (unmarked or unreadable)."""
    if not isinstance(stamp, str) or "|" not in stamp:
        return None
    return split_method(stamp.split("|", 1)[0])[1]


def base_stamp(stamp: str | None) -> str | None:
    """The numerical baseline stamp without its matchup marker."""
    if not isinstance(stamp, str) or "|" not in stamp:
        return stamp
    method, rest = stamp.split("|", 1)
    return f"{split_method(method)[0]}|{rest}"


def compatible(saved: str | None, current: str | None, *, recorded: bool = True) -> bool:
    """Whether a view saved against ``saved`` belongs to the same matchup period as the
    context ``current``. ``recorded``: whether the current context records matchup
    identity at all (False for Weekly Challenge editions stored before markers were
    recorded - then nothing beyond the round's own evidence can confirm it)."""
    if not recorded or saved is None or current is None:
        return False
    return stamp_marker(saved) == stamp_marker(current)


def reason(saved_marker: str | None, current: tuple, periods) -> str:
    """Why a saved view's matchup differs from ``current`` (a wording key), from the
    fixture's recorded periods (``FixtureHistory.periods()``: dicts with ``marker``,
    ``identity`` and ``complete``). An unmarked view belongs to the first period only
    when that period's details held from the fixture's first sighting."""
    found = None
    if saved_marker is None:
        if periods and periods[0]["complete"]:
            found = periods[0]
    else:
        found = next((p for p in periods if p["marker"] == saved_marker), None)
    if found is None:
        return UNVERIFIED
    comp, season, home, away = (tuple(found["identity"]) + (None,) * 4)[:4]
    ccomp, cseason, chome, caway = current
    if (home, away) != (chome, caway):
        return REVERSED if (home, away) == (caway, chome) else TEAMS
    if comp != ccomp:
        return COMPETITION
    if season != cseason:
        return SEASON
    return RETURNED


__all__ = [
    "COMPETITION",
    "MARKER_LEN",
    "RETURNED",
    "REVERSED",
    "SEASON",
    "SEP",
    "TEAMS",
    "UNVERIFIED",
    "base_stamp",
    "compatible",
    "identity_tag",
    "marker",
    "reason",
    "split_method",
    "stamp_marker",
    "with_marker",
]
