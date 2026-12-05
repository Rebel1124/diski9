"""Private Your View storage (Phase 6C.3, Stage D; T-10 and D-41).

One row per participant, fixture and **analytical context** holds the current
numerical Match Lab state - Section B ``context``, Section C ``cats`` and Section D
``manual``, each per team - plus the model-context stamp it was made against.
The contexts (approved at the 6C.3 checkpoint) are the live Match Lab
(:class:`LiveContext`) and a published round's frozen snapshot
(:class:`RoundContext`); saving or resetting one never touches the other. Only the
current numbers per context are kept: no notes, reasons, history or attribution
(D-41).

* The owner is always ``principal.user_id``; nothing here is ever read by
  rounds, drafts, submission, settlement or leaderboards.
* The context is determined on the server: the live stamp comes from the
  server's current data, and a round context is looked up from the database
  (snapshot identity and frozen baseline). A stored state is ``active`` only when
  its stamp equals the context's; otherwise it is ``incompatible``, not returned
  for use, and not rewritten by being read.
* Values are validated against the Match Lab's own limits; legacy note fields
  are dropped without changing any number.
* Optimistic versions as for drafts: an older tab cannot overwrite newer work.

**Absolute personal estimates (Phase 8 R3, P8-YV and P8-YV-CONT).** A stored state is
a set of adjustments made against the baseline recorded in its stamp, so together they
define the participant's **absolute** estimated goals at the time (``saved_goals``,
computed exactly as the Match Lab's breakdown). In the live research context and in
rolling-entry rounds that absolute opinion is **preserved** when the baseline later
moves (new prices, a new edition, a changed model estimate or methodology version):
the view is returned with status ``preserved``, its original stamp and adjustments, its
absolute goals and the latest baseline separately; nothing is rebased, no threshold
applies and nothing is invalidated because an estimate moved. Saving is the explicit
revision (a new stamp and state); reset returns to the latest baseline, unadjusted. A
rolling-entry round context with no round-specific row **carries** the participant's
live research view for the fixture (origin ``research``), so research done during the
week is not repeated after Friday publication. Only genuinely invalid stored contexts
(unreadable, another fixture) are ``incompatible``. Historical (``settle/v1``) round
contexts keep their identity rules unchanged (a different stamp is ``incompatible``).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from diski9 import matchup
from diski9.challenge.roundsheet import RoundSnapshot

from ..auth.permissions import Capability, Principal, authorize
from ..db import read_only, transaction
from ..db.schema import round_snapshots, rounds, snapshot_fixtures, your_view_adjustments
from .common import (
    NotFound,
    ValidationFailed,
    VersionConflict,
    Writer,
    map_db_errors,
    require_active,
    save_decision,
)
from .rolling import is_rolling

# The Match Lab's limits (diski9.app.lab; a test keeps them identical).
SIDES = ("home", "away")
CATEGORY_KEYS = ("squad", "fitness", "tactics", "conditions")
CONTEXT_MAX = 1.0
CATEGORY_MAX = 2.0
ADJUST_MAX = 10.0
# Section D stores final - baseline - B - C, so it stays within this range.
MANUAL_MAX = ADJUST_MAX + CONTEXT_MAX + CATEGORY_MAX * len(CATEGORY_KEYS)
_CONTEXT_RE = re.compile(r"^[^|\s]{1,32}\|(\d{1,19})\|\d{1,2}\.\d{2}\|\d{1,2}\.\d{2}$")

ACTIVE, INCOMPATIBLE, NONE, PRESERVED = "active", "incompatible", "none", "preserved"
GOAL_MODEL, MARKET_IMPLIED = "goal_model", "market_implied"


@dataclass(frozen=True)
class YourView:
    fixture_id: int
    status: str  # active | incompatible | none
    state: dict | None  # only when compatible with the requested context
    version: int  # 0 when nothing is stored for this context
    updated_at: datetime | None
    stored_context: str | None  # the model-context stamp the stored numbers belong to
    context_kind: str = "live"  # live | round
    snapshot_id: int | None = None
    # R3 (P8-YV): the absolute estimate the stored numbers define, the latest baseline
    # stamp of the requested context, and where the numbers were made (live | round |
    # research: a live research view carried into a rolling-entry round)
    saved_goals: dict | None = None
    current_context: str | None = None
    origin: str | None = None

    @property
    def baseline_changed(self) -> bool:
        return self.status == PRESERVED


@dataclass(frozen=True)
class Stamp:
    """A parsed model-context stamp: methodology identity, fixture and the rounded
    baseline estimated goals the adjustments were made against."""

    method: str  # Goal Model version ("1.1") or market-implied "mi<fit version>:<input id>"
    fixture_id: int
    home: float
    away: float

    @property
    def source(self) -> str:
        return MARKET_IMPLIED if self.method.startswith("mi") else GOAL_MODEL

    @property
    def base_method(self) -> str:
        """The methodology identity without the matchup marker (P8-IDENT): the Goal
        Model version or ``mi<fit version>:<input id>`` - never conflated with the
        matchup."""
        return matchup.split_method(self.method)[0]

    @property
    def marker(self) -> str | None:
        return matchup.split_method(self.method)[1]


def parse_stamp(stamp: str | None) -> Stamp | None:
    """The stamp's parts, or None when it is not a valid model-context stamp."""
    m = _CONTEXT_RE.match(stamp or "")
    if not m:
        return None
    method, fid, home, away = stamp.split("|")
    return Stamp(method, int(fid), float(home), float(away))


def saved_goals(stamp: Stamp, state: Mapping) -> dict:
    """The absolute estimated goals defined by ``state`` against ``stamp``'s baseline:
    baseline + match context + factors + manual, rounded to 2 decimals and kept within
    0-10 goals - exactly the Match Lab's ``breakdown`` (a test keeps them identical)."""
    out = {}
    for side, base in (("home", stamp.home), ("away", stamp.away)):
        ctx = round(state["context"][side], 2)
        cats = round(sum(state["cats"][k][side] for k in CATEGORY_KEYS), 2)
        raw = round(base + ctx + cats + state["manual"][side], 2)
        out[side] = round(min(max(raw, 0.0), ADJUST_MAX), 2)
    return out


def zero_state() -> dict:
    return {
        "context": {"home": 0.0, "away": 0.0},
        "cats": {k: {"home": 0.0, "away": 0.0} for k in CATEGORY_KEYS},
        "manual": {"home": 0.0, "away": 0.0},
    }


def has_adjustment(state: Mapping) -> bool:
    return any(
        abs(state["context"][s]) > 1e-9
        or abs(state["manual"][s]) > 1e-9
        or any(abs(state["cats"][k][s]) > 1e-9 for k in CATEGORY_KEYS)
        for s in SIDES
    )


def frozen_context(snapshot: RoundSnapshot, fixture_id: int, model_version: str) -> str | None:
    """The model context of a fixture in a published round (its frozen baseline),
    in the same format as the live Match Lab stamp. ``model_version`` is the
    round's (``goal-model-1.0`` or ``1.0``). A fixture frozen without independent
    estimated goals uses its frozen market-implied fit (Phase 8 CP2B.1), whose stamp
    carries the fit's input identity; None when neither exists (State C)."""
    from diski9.screener import market_fit

    try:
        f = snapshot.fixture(fixture_id)
    except KeyError:
        return None
    _, mark = snapshot.matchup_marker(fixture_id)  # P8-IDENT: as recorded by the edition
    if f.estimated_goals is None:
        return matchup.with_marker(market_fit.frozen_fit(snapshot, fixture_id).stamp(), mark)
    version = model_version.removeprefix("goal-model-")
    h, a = (round(x, 2) for x in f.estimated_goals)
    return matchup.with_marker(f"{version}|{fixture_id}|{h:.2f}|{a:.2f}", mark)


def _number(v, limit: float, where: str, issues: list) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        issues.append({"field": where, "reason": "not_a_number"})
        return 0.0
    f = float(v)
    if abs(f) > limit + 1e-9:
        issues.append({"field": where, "reason": "out_of_range", "limit": limit})
    if abs(f * 100 - round(f * 100)) > 1e-6:
        issues.append({"field": where, "reason": "too_precise"})
    return round(f, 2)


def clean_state(raw: Any) -> dict:
    """The numeric state, validated. Legacy note and reason fields are dropped;
    numbers are never changed; unknown factors are refused."""
    if not isinstance(raw, Mapping):
        raise ValidationFailed("Your View could not be read.", [{"reason": "malformed"}])
    issues: list[dict] = []
    out = zero_state()
    for section, limit in (("context", CONTEXT_MAX), ("manual", MANUAL_MAX)):
        part = raw.get(section) or {}
        if not isinstance(part, Mapping):
            issues.append({"field": section, "reason": "malformed"})
            continue
        for s in SIDES:
            out[section][s] = _number(part.get(s, 0.0), limit, f"{section}.{s}", issues)
    cats = raw.get("cats") or {}
    if not isinstance(cats, Mapping):
        issues.append({"field": "cats", "reason": "malformed"})
        cats = {}
    for key, part in cats.items():
        if key not in CATEGORY_KEYS:
            issues.append({"field": f"cats.{key}", "reason": "unknown_factor"})
            continue
        if not isinstance(part, Mapping):
            issues.append({"field": f"cats.{key}", "reason": "malformed"})
            continue
        for s in SIDES:  # any "note" beside the numbers is ignored (D-41)
            out["cats"][key][s] = _number(part.get(s, 0.0), CATEGORY_MAX, f"cats.{key}.{s}", issues)
    if issues:
        raise ValidationFailed("Some adjustments are outside the allowed range.", issues)
    return out


def _check_context(fixture_id: int, context: str) -> None:
    m = _CONTEXT_RE.match(context or "")
    if not m or int(m.group(1)) != fixture_id:
        raise ValidationFailed(
            "The model context does not match this fixture.", [{"reason": "context"}]
        )


def _fixture(fixture_id) -> int:
    if isinstance(fixture_id, bool) or not isinstance(fixture_id, int) or fixture_id <= 0:
        raise ValidationFailed("Unknown fixture.", [{"reason": "fixture"}])
    return fixture_id


# ------------------------------------------------------------------ contexts
@dataclass(frozen=True)
class LiveContext:
    """The live Match Lab (All Upcoming Fixtures). ``model_context`` must be computed
    on the server from the current data (``app.lab.model_context``)."""

    fixture_id: int
    model_context: str


@dataclass(frozen=True)
class RoundContext:
    """A published round's frozen context. The snapshot and the frozen baseline
    are looked up in the database; nothing about them comes from the caller."""

    round_id: UUID
    fixture_id: int


Context = LiveContext | RoundContext


@dataclass(frozen=True)
class _Resolved:
    kind: str  # live | round
    fixture_id: int
    snapshot_id: int | None  # the row key: edition 1 (the round's universe) for rounds
    model_context: str | None  # the latest baseline stamp; None when there is none now
    preserving: bool = False  # absolute estimates kept across baseline changes (R3)
    carries_research: bool = False  # a rolling round falls back to the live research view
    # P8-IDENT: the current context's matchup marker, whether the context records
    # matchup identity at all, and (editions stored before P8-IDENT only) whether every
    # edition of the round records the same teams and competition for the fixture
    marker: str | None = None
    recorded: bool = True
    round_constant: bool = True


def _resolve(conn: Connection, ctx: Context, cache: dict | None = None, *,
             allow_missing: bool = False, edition_id: int | None = None) -> _Resolved:  # fmt: skip
    """The requested context on the server. ``allow_missing`` (reads only): a
    rolling-entry fixture with no baseline now still resolves (``model_context``
    None), so a preserved absolute view can be read; writes always need a baseline.
    ``edition_id`` pins a rolling round's latest baseline to that edition (review and
    confirmation pass the edition of the reviewed selections)."""
    if isinstance(ctx, LiveContext):
        fid = _fixture(ctx.fixture_id)
        _check_context(fid, ctx.model_context)
        return _Resolved("live", fid, None, ctx.model_context, preserving=True,
                         marker=matchup.stamp_marker(ctx.model_context))  # fmt: skip
    if not isinstance(ctx, RoundContext):
        raise ValidationFailed("Unknown analysis context.", [{"reason": "context"}])
    fid = _fixture(ctx.fixture_id)
    key = ("round", ctx.round_id, edition_id)
    if cache is None or key not in cache:
        head = conn.execute(
            select(round_snapshots.c.id, rounds.c.model_version, rounds.c.status,
                   rounds.c.rules_version)
            .join(rounds, rounds.c.id == round_snapshots.c.round_id)
            .where(round_snapshots.c.round_id == ctx.round_id)
            .order_by(round_snapshots.c.id)  # ids follow edition order: the first is edition 1
            .limit(1)
        ).one_or_none()  # fmt: skip
        if head is None or head.status == "draft":
            raise NotFound("This round has no published snapshot.")
        rolling_round = is_rolling(head.rules_version)
        # the latest baseline: the current edition for rolling-entry rounds (R3), the
        # published snapshot otherwise (historical rounds have only edition 1)
        if not rolling_round:
            latest_id = head.id
        else:
            latest_id = edition_id or _current_edition_id(conn, ctx.round_id)
        fixtures = _snapshot_fixtures(conn, head.id)
        latest = fixtures if latest_id == head.id else _snapshot_fixtures(conn, latest_id)
        found = (head, rolling_round, latest_id, fixtures, latest)
        if cache is not None:
            cache[key] = found
    else:
        found = cache[key]
    head, rolling_round, latest_id, fixtures, latest = found
    if fid not in fixtures:
        raise NotFound("This match is not part of the round's snapshot.")
    # a universe fixture absent from the current edition keeps its published baseline
    f, sid = (latest[fid], latest_id) if fid in latest else (fixtures[fid], head.id)
    if f.estimated_goals_home is None or f.estimated_goals_away is None:
        # no independent baseline: the market-implied fit of that snapshot, if reliable
        from .snapshots import load_snapshot

        skey = ("snapshot", sid)
        snap = cache.get(skey) if cache is not None else None
        if snap is None:
            snap = load_snapshot(conn, ctx.round_id, snapshot_id=sid)
            if cache is not None:
                cache[skey] = snap
        stamp = frozen_context(snap, fid, head.model_version or "")
        if stamp is None and not (rolling_round and allow_missing):
            raise ValidationFailed(
                "This match has no frozen baseline to adjust.", [{"reason": "no_baseline"}]
            )
    else:
        version = (head.model_version or "").removeprefix("goal-model-")
        stamp = (
            f"{version}|{fid}|{round(f.estimated_goals_home, 2):.2f}|"
            f"{round(f.estimated_goals_away, 2):.2f}"
        )
    recorded, mark = _edition_marker(conn, sid, fid, cache)
    stamp = matchup.with_marker(stamp, mark)
    constant = recorded or not rolling_round or _round_constant(conn, ctx.round_id, fid)
    return _Resolved("round", fid, head.id, stamp, preserving=rolling_round,
                     carries_research=rolling_round, marker=mark, recorded=recorded,
                     round_constant=constant)  # fmt: skip


def _edition_marker(conn: Connection, snapshot_id: int, fid: int,
                    cache: dict | None) -> tuple[bool, str | None]:  # fmt: skip
    """``(recorded, marker)`` of a fixture in one edition (P8-IDENT): the matchup marker
    the edition recorded when it was built; an edition stored before P8-IDENT records
    none (``recorded`` False) and nothing is ever added to it."""
    key = ("marks", snapshot_id)
    if cache is not None and key in cache:
        marks = cache[key]
    else:
        meta = conn.execute(
            select(round_snapshots.c.feasibility).where(round_snapshots.c.id == snapshot_id)
        ).scalar_one()
        marks = (meta or {}).get("matchup_markers")
        marks = marks if isinstance(marks, dict) else None
        if cache is not None:
            cache[key] = marks
    if marks is None:
        return False, None
    return True, marks.get(str(fid))


def _round_constant(conn: Connection, round_id: UUID, fid: int) -> bool:
    """For editions stored before P8-IDENT: whether every edition of the round records
    the same competition and the same ordered team names for the fixture - the round's
    own evidence that a view made against one of its editions belongs to the same
    matchup as the current one."""
    n = conn.execute(
        select(func.count()).select_from(
            select(snapshot_fixtures.c.competition_id, snapshot_fixtures.c.home_team,
                   snapshot_fixtures.c.away_team)
            .join(round_snapshots, round_snapshots.c.id == snapshot_fixtures.c.snapshot_id)
            .where(round_snapshots.c.round_id == round_id, snapshot_fixtures.c.fixture_id == fid)
            .distinct().subquery()
        )
    ).scalar_one()  # fmt: skip
    return n <= 1


def _snapshot_fixtures(conn: Connection, snapshot_id: int) -> dict:
    return {
        r.fixture_id: r
        for r in conn.execute(
            select(
                snapshot_fixtures.c.fixture_id,
                snapshot_fixtures.c.estimated_goals_home,
                snapshot_fixtures.c.estimated_goals_away,
            ).where(snapshot_fixtures.c.snapshot_id == snapshot_id)
        )
    }


def _current_edition_id(conn: Connection, round_id: UUID) -> int:
    return conn.execute(
        select(func.max(round_snapshots.c.id)).where(round_snapshots.c.round_id == round_id)
    ).scalar_one()


def _row(conn: Connection, uid: UUID, r: _Resolved, *, for_update: bool = False,
         live: bool = False):  # fmt: skip
    """The stored row of the resolved context (``live``: the participant's live research
    row for the same fixture instead)."""
    kind, sid = ("live", None) if live else (r.kind, r.snapshot_id)
    q = select(your_view_adjustments).where(
        your_view_adjustments.c.user_id == uid,
        your_view_adjustments.c.fixture_id == r.fixture_id,
        your_view_adjustments.c.context_kind == kind,
        your_view_adjustments.c.snapshot_id.is_not_distinct_from(sid),
    )
    if for_update:
        q = q.with_for_update()
    return conn.execute(q).one_or_none()


def _view(row, r: _Resolved, research=None) -> YourView:
    """The participant's view in the resolved context. ``research``: their live row for
    the fixture, carried into a rolling-entry round that has no round-specific row."""
    origin = r.kind
    version = row.version if row is not None else 0
    if row is None and research is not None and r.carries_research:
        stored = parse_stamp(research.model_context)
        if stored is not None and stored.fixture_id == r.fixture_id:
            state = clean_state(research.state)
            if has_adjustment(state):
                row, origin = research, "research"
    if row is None:
        return YourView(r.fixture_id, NONE, None, 0, None, None, r.kind, r.snapshot_id,
                        current_context=r.model_context)  # fmt: skip

    def made(status, state, goals=None):
        return YourView(r.fixture_id, status, state, version, row.updated_at, row.model_context,
                        r.kind, r.snapshot_id, goals, r.model_context, origin)  # fmt: skip

    stored = parse_stamp(row.model_context)
    if r.preserving and not _same_matchup(row, r, origin):
        # P8-IDENT: made for another (or an unverifiable) matchup - kept, never applied,
        # never re-expressed; its absolute estimate is reported for display only
        state = clean_state(row.state)
        goals = saved_goals(stored, state) if stored and has_adjustment(state) else None
        return made(INCOMPATIBLE, None, goals)
    if row.model_context == r.model_context:
        state = clean_state(row.state)
        if not has_adjustment(state):
            return made(NONE, state)
        return made(ACTIVE, state, saved_goals(stored, state) if stored else None)
    if r.preserving and stored is not None and stored.fixture_id == r.fixture_id:
        state = clean_state(row.state)
        if not has_adjustment(state):
            return made(NONE, None)  # nothing to preserve; the latest baseline applies
        return made(PRESERVED, state, saved_goals(stored, state))
    return made(INCOMPATIBLE, None)


def _same_matchup(row, r: _Resolved, origin: str) -> bool:
    """Whether a stored view belongs to the current context's matchup period (P8-IDENT,
    ``diski9.matchup``): equal matchup markers in a context that records identity. For a
    rolling round whose edition predates P8-IDENT, the round's own rows qualify only
    while every edition records the same teams and competition; a carried research view
    cannot be verified there and is not applied."""
    recorded = r.recorded or (r.round_constant and origin != "research")
    return recorded and matchup.stamp_marker(row.model_context) == r.marker


def view_in(conn: Connection, uid: UUID, ctx: Context, cache: dict | None = None, *,
            edition_id: int | None = None) -> YourView:  # fmt: skip
    """The participant's view inside an open transaction (submission, review);
    ``edition_id``: the edition whose baseline is the latest (see ``_resolve``)."""
    r = _resolve(conn, ctx, cache, allow_missing=True, edition_id=edition_id)
    row = _row(conn, uid, r)
    research = _row(conn, uid, r, live=True) if row is None and r.carries_research else None
    return _view(row, r, research)


def round_matchup_constant(engine: Engine, round_id: UUID, fixture_id: int) -> bool:
    """Read-only: :func:`_round_constant` for the Match Lab (editions stored before
    P8-IDENT), so the page and the server judge saved round views alike."""
    with read_only(engine) as conn:
        return _round_constant(conn, round_id, int(fixture_id))


def resolved_context(engine: Engine, ctx: Context) -> str:
    """The model-context stamp the server uses for ``ctx`` (for display and tests)."""
    with read_only(engine) as conn:
        return _resolve(conn, ctx).model_context


def get_your_view(engine: Engine, principal: Principal, ctx: Context) -> YourView:
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    with read_only(engine) as conn:
        return view_in(conn, principal.user_id, ctx)


def saved_round_fixtures(engine: Engine, principal: Principal, round_id: UUID) -> set[int]:
    """Fixtures of a published round for which the participant has a saved frozen
    Your View row (so callers resolve - and, for market-implied baselines, fit - only
    those, never the whole pool)."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    with read_only(engine) as conn:
        rows = conn.execute(
            select(your_view_adjustments.c.fixture_id)
            .join(round_snapshots, round_snapshots.c.id == your_view_adjustments.c.snapshot_id)
            .where(
                your_view_adjustments.c.user_id == principal.user_id,
                your_view_adjustments.c.context_kind == "round",
                round_snapshots.c.round_id == round_id,
            )
        ).all()
    return {int(r.fixture_id) for r in rows}


def saved_live_fixtures(engine: Engine, principal: Principal, fixture_ids) -> set[int]:
    """Of ``fixture_ids``, those with a saved live (research) Your View row - the views a
    rolling-entry round may carry (P8-YV-CONT). Read-only; no fitting."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    ids = sorted({int(f) for f in fixture_ids})
    if not ids:
        return set()
    with read_only(engine) as conn:
        rows = conn.execute(
            select(your_view_adjustments.c.fixture_id).where(
                your_view_adjustments.c.user_id == principal.user_id,
                your_view_adjustments.c.context_kind == "live",
                your_view_adjustments.c.fixture_id.in_(ids),
            )
        ).all()
    return {int(r.fixture_id) for r in rows}


def get_many(engine: Engine, principal: Principal, contexts) -> dict:
    """Your View for several contexts in one transaction ({context: YourView})."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    contexts = list(contexts)
    if not contexts:
        return {}
    with read_only(engine) as conn:
        cache: dict = {}
        out = {}
        for ctx in contexts:
            try:
                out[ctx] = view_in(conn, principal.user_id, ctx, cache)
            except (NotFound, ValidationFailed):
                continue
        return out


def write_in(
    conn: Connection,
    uid: UUID,
    ctx: Context,
    state: Any,
    expected_version: int,
    writer: Writer | None = None,
) -> YourView:
    """Save inside an open transaction (also used by guest adoption)."""
    r = _resolve(conn, ctx)
    clean = clean_state(state)
    if isinstance(expected_version, bool) or not isinstance(expected_version, int):
        raise ValidationFailed("Missing version.", [{"reason": "version"}])
    row = _row(conn, uid, r, for_update=True)
    if row is not None and row.model_context == r.model_context and row.state == clean:
        return _view(row, r)  # nothing changed: no write
    decision = save_decision(row, expected_version, writer)
    if decision == "superseded":
        return _view(row, r)  # an older request from this tab: ignored
    if decision == "conflict":
        raise VersionConflict(
            "Your View for this match was changed in another tab or on another device. "
            "Reload it to continue.",
            _view(row, r),
        )
    if row is None:
        new = conn.execute(
            pg_insert(your_view_adjustments)
            .values(
                user_id=uid,
                fixture_id=r.fixture_id,
                context_kind=r.kind,
                snapshot_id=r.snapshot_id,
                model_context=r.model_context,
                state=clean,
                version=1,
                writer_tab=writer.tab if writer else None,
                writer_seq=writer.seq if writer else None,
            )
            .on_conflict_do_nothing(constraint="uq_your_view_context")
            .returning(your_view_adjustments)
        ).one_or_none()
        if new is None:
            raise VersionConflict(
                "Your View for this match was saved on another device a moment ago.",
                _view(_row(conn, uid, r), r),
            )
        return _view(new, r)
    new = conn.execute(
        update(your_view_adjustments)
        .where(
            your_view_adjustments.c.id == row.id,
            your_view_adjustments.c.version == row.version,
        )
        .values(
            model_context=r.model_context,
            state=clean,
            version=your_view_adjustments.c.version + 1,
            updated_at=func.transaction_timestamp(),
            writer_tab=writer.tab if writer else None,
            writer_seq=writer.seq if writer else None,
        )
        .returning(your_view_adjustments)
    ).one()
    return _view(new, r)


def save_your_view(
    engine: Engine,
    principal: Principal,
    ctx: Context,
    state: Any,
    *,
    expected_version: int,
    writer: Writer | None = None,
) -> YourView:
    """Store the current numbers for this context only. A reset stores zeros (the
    row and its version remain). The other context of the same match is never
    touched."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    clean_state(state)  # validate before opening a transaction
    with map_db_errors(), transaction(engine) as conn:
        require_active(conn, principal.user_id)
        return write_in(conn, principal.user_id, ctx, state, expected_version, writer)


def reset_your_view(
    engine: Engine,
    principal: Principal,
    ctx: Context,
    *,
    expected_version: int,
    writer: Writer | None = None,
) -> YourView:
    return save_your_view(
        engine, principal, ctx, zero_state(), expected_version=expected_version, writer=writer
    )
