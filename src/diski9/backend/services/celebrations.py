"""Achievement celebrations: what is new since the participant was last congratulated
(Phase 8 CP6.1). Design and decisions: ``docs/architecture/phase8_implementation.md``
§15.82 onward.

Nothing about an achievement is calculated here. The facts come from the existing
authoritative sources, read in **one consistent snapshot**:

* eligible rounds and their badges: ``achievements._rounds`` (the latest published score
  set of each round, competitive, entry ranked; the settlement it was built from);
* championship points, weekly rank and gross virtual credits: the round's latest
  published score set and its championship role (``leaderboards._round_championship``),
  exactly as ``leaderboards.my_round_result`` shows them;
* levels: ``achievements.level_for``; milestones: ``challenge.milestones.progress`` over
  the championship's current published standings and its own start date;
* "under review": a reopened round (``status = 'settling'``) and
  ``leaderboards._review`` for a championship.

The only state is ``app.celebration_acks`` (app_0011): what was acknowledged.

* **A. Points**: a round is new until acknowledged; it qualifies while it is not under
  review, counts toward a championship and earns positive championship points.
* **B. Badges**: identified per round as (round, badge); a round awards each badge type
  at most once. A badge restored by a correction in an acknowledged round is not new; a
  badge earned in another round is (owner decision 4C).
* **C. Level** and **D. milestones**: new above the highest acknowledged value (no
  repeat after a retraction and recovery). The level is calculated without rounds under
  review; a championship under review is held.
* **Acknowledgement** records what was presented that is still valid now, merged with
  the stored state (union, maximum) under a row lock: it never decreases, never records
  something unseen, and concurrent acknowledgements cannot lose each other's work.
* **Baseline**: a row written by the migration for an existing account
  (``baseline_pending``) is replaced, silently, by the current state at its first
  evaluation. An account created later has no row (an empty acknowledgement).

The participant always comes from the server-built principal. The browser echoes the
signed presentation token it was given (a keyed digest over participant, stream and the
exact achievements presented); an edited, foreign or unsigned token is refused, and a
genuine one can still only narrow an acknowledgement (intersection with the current
state), never widen it.
Celebrations never affect credits, rankings, points, rewards, eligibility or settlement.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from diski9.challenge import milestones as ms

from ..auth.crypto import constant_time_equal, derive
from ..auth.permissions import Principal
from ..db import transaction
from . import achievements as ac
from .common import ValidationFailed
from .leaderboards import _review, _round_championship, _snapshot, _viewer, _visible


# ------------------------------------------------------------------ pure model
@dataclass(frozen=True)
class Acked:
    """Acknowledged state (one participant, one stream)."""

    points_rounds: frozenset[UUID] = frozenset()
    badges: Mapping[UUID, frozenset[ac.Badge]] = field(default_factory=dict)
    level: ac.Level = ac.Level.BEGINNER
    milestones: Mapping[UUID, int] = field(default_factory=dict)  # milestones reached


def merge(a: Acked, b: Acked) -> Acked:
    """Monotonic combination: set union and maximum. Never loses either side."""
    badges = {k: a.badges.get(k, frozenset()) | b.badges.get(k, frozenset())
              for k in set(a.badges) | set(b.badges)}  # fmt: skip
    level = max(a.level, b.level, key=ac.LEVEL_ORDER.__getitem__)
    mstones = {k: max(a.milestones.get(k, 0), b.milestones.get(k, 0))
               for k in set(a.milestones) | set(b.milestones)}  # fmt: skip
    return Acked(a.points_rounds | b.points_rounds, {k: v for k, v in badges.items() if v},
                 level, {k: v for k, v in mstones.items() if v > 0})  # fmt: skip


@dataclass(frozen=True)
class RoundPoints:
    """Championship points of one round, from its latest published score set."""

    round_id: UUID
    round_code: str
    deadline_at: datetime
    championship: str | None
    points: int  # championship points (positive)
    gross: Decimal  # gross virtual credits returned
    rank: int
    shared: bool


@dataclass(frozen=True)
class RoundFacts:
    round_id: UUID
    round_code: str
    deadline_at: datetime
    badges: tuple[ac.Badge, ...]
    under_review: bool
    points: RoundPoints | None  # set when the round qualifies for a points celebration


@dataclass(frozen=True)
class ChampionshipFacts:
    championship_id: UUID
    name: str
    start_date: date
    points: int  # current published standings
    under_review: bool

    @property
    def progress(self) -> ms.Progress:
        return ms.progress(self.points, self.start_date)

    @property
    def reached(self) -> int:
        p = self.progress
        return 0 if p.reached is None else p.definition.milestones.index(p.reached) + 1


@dataclass(frozen=True)
class Facts:
    """The authoritative state relevant to celebrations (one snapshot)."""

    rounds: tuple[RoundFacts, ...]  # every eligible round, oldest first
    level: ac.Level  # all eligible rounds (as My Challenge shows it)
    settled_level: ac.Level  # without rounds under review
    championships: tuple[ChampionshipFacts, ...]


def _counts(rounds: Iterable[RoundFacts]) -> dict[ac.Badge, int]:
    counts = {b: 0 for b in ac.BADGES}
    for r in rounds:
        for b in r.badges:
            counts[b] += 1
    return counts


def baseline(facts: Facts) -> Acked:
    """Everything current, acknowledged silently (rounds under review included)."""
    return Acked(
        frozenset(r.round_id for r in facts.rounds),
        {r.round_id: frozenset(r.badges) for r in facts.rounds if r.badges},
        facts.level,
        {c.championship_id: c.reached for c in facts.championships if c.reached},
    )


def new_since(facts: Facts, acked: Acked) -> Acked:
    """What is newly earned and valid now (held while under review), as the
    acknowledgement it would become."""
    rounds = frozenset(
        r.round_id
        for r in facts.rounds
        if r.points is not None and not r.under_review and r.round_id not in acked.points_rounds
    )
    badges = {}
    for r in facts.rounds:
        fresh = frozenset(r.badges) - acked.badges.get(r.round_id, frozenset())
        if fresh and not r.under_review:
            badges[r.round_id] = fresh
    level = facts.settled_level
    if ac.LEVEL_ORDER[level] <= ac.LEVEL_ORDER[acked.level]:
        level = ac.Level.BEGINNER  # nothing new (Beginner itself is never celebrated)
    mstones = {
        c.championship_id: c.reached
        for c in facts.championships
        if not c.under_review and c.reached > acked.milestones.get(c.championship_id, 0)
    }
    return Acked(rounds, badges, level, mstones)


def presented_and_valid(shown: Acked, facts: Facts, acked: Acked) -> Acked:
    """The part of a presented celebration that is still new and valid now: the lower of
    what was shown and what is current (an achievement retracted or put under review
    while the card was open is not acknowledged; anything not shown stays pending)."""
    now = new_since(facts, acked)
    badges = {k: shown.badges.get(k, frozenset()) & v for k, v in now.badges.items()}
    level = min(shown.level, now.level, key=ac.LEVEL_ORDER.__getitem__)
    mstones = {k: min(shown.milestones.get(k, 0), v) for k, v in now.milestones.items()}
    return Acked(shown.points_rounds & now.points_rounds, {k: v for k, v in badges.items() if v},
                 level, {k: v for k, v in mstones.items() if v > 0})  # fmt: skip


# ------------------------------------------------------------------ celebration
@dataclass(frozen=True)
class NewBadge:
    round_id: UUID
    round_code: str
    badge: ac.Badge


@dataclass(frozen=True)
class NewMilestone:
    championship_id: UUID
    championship: str
    points: int  # authoritative championship points
    reached: int  # milestones now reached (1..3)
    milestone: ms.Milestone  # the highest milestone reached


@dataclass(frozen=True)
class Celebration:
    """Everything new for one participant in one stream, consolidated."""

    stream: str
    rounds: tuple[RoundPoints, ...]  # newest first: the first is shown in full
    badges: tuple[NewBadge, ...]  # every new badge award (quantities kept)
    level: ac.Level | None  # a promotion to Semi-Pro or Pro
    milestones: tuple[NewMilestone, ...]
    acknowledgement: Acked  # exactly what this celebration presents
    #: the signed presentation token (``pending`` sets it): the browser echoes it unchanged
    token: dict | None = None

    @property
    def badge_types(self) -> tuple[ac.Badge, ...]:
        """Each newly earned badge type once, in display order (the card's chips)."""
        types = {b.badge for b in self.badges}
        return tuple(b for b in ac.BADGES if b in types)


#: purpose label for the keyed digest (separates it from CSRF and other derived values)
PURPOSE = "celebration-presentation"


def _check_secret(secret: bytes) -> bytes:
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("the application secret (DISKI9_APP_SECRET_KEY) is required")
    return secret


def _signature(secret: bytes, user_id: UUID, body: dict) -> str:
    canonical = json.dumps({"user": str(user_id), **body}, sort_keys=True, separators=(",", ":"))
    return derive(_check_secret(secret), PURPOSE, canonical)


def sign_token(secret: bytes, user_id: UUID, stream: str, a: Acked) -> dict:
    """The presentation token: exactly what is presented, bound to the participant and
    stream by a keyed digest (``auth.crypto.derive`` with the application secret, as for
    CSRF tokens). Nothing is stored: the server recomputes the digest on acknowledgement."""
    body = to_token(stream, a)
    return {**body, "sig": _signature(secret, user_id, body)}


def verify_token(secret: bytes, user_id: UUID, stream: str, data) -> Acked:
    """The presented acknowledgement, refused unless the token is exactly one issued to
    this participant for this stream (any edit, another participant's or another stream's
    token, or a missing signature is refused)."""
    sig = data.get("sig") if isinstance(data, dict) else None
    shown = parse_token({k: v for k, v in data.items() if k != "sig"} if sig else data, stream)
    expected = _signature(secret, user_id, to_token(stream, shown))  # canonical form
    if not constant_time_equal(sig if isinstance(sig, str) else None, expected):
        raise _invalid("signature")
    return shown


def to_token(stream: str, a: Acked) -> dict:
    return {
        "stream": stream,
        "rounds": sorted(str(r) for r in a.points_rounds),
        "badges": {str(k): sorted(b.value for b in v) for k, v in sorted(a.badges.items())},
        "level": a.level.value,
        "milestones": {str(k): v for k, v in sorted(a.milestones.items())},
    }


def _invalid(why: str) -> ValidationFailed:
    return ValidationFailed("This celebration could not be acknowledged.",
                            [{"field": "celebration", "issue": why}])  # fmt: skip


def parse_token(data, stream: str) -> Acked:
    """A presented celebration echoed by the browser, validated strictly (it can only
    narrow an acknowledgement: everything is intersected with the current state)."""
    try:
        if not isinstance(data, dict) or data.get("stream") != stream:
            raise ValueError("stream")
        rounds = frozenset(UUID(str(r)) for r in data.get("rounds", []))
        badges = {UUID(str(k)): frozenset(ac.Badge(b) for b in v)
                  for k, v in dict(data.get("badges", {})).items()}  # fmt: skip
        level = ac.Level(data.get("level", ac.Level.BEGINNER.value))
        mstones = {}
        for k, v in dict(data.get("milestones", {})).items():
            if type(v) is not int or not 1 <= v <= 10:
                raise ValueError("milestone")
            mstones[UUID(str(k))] = v
    except (TypeError, ValueError) as exc:
        raise _invalid(str(exc)) from None
    return Acked(rounds, badges, level, mstones)


def _celebration(stream: str, facts: Facts, grant: Acked) -> Celebration | None:
    if not (grant.points_rounds or grant.badges or grant.milestones
            or grant.level != ac.Level.BEGINNER):  # fmt: skip
        return None
    rounds = sorted((r.points for r in facts.rounds if r.round_id in grant.points_rounds),
                    key=lambda p: (p.deadline_at, str(p.round_id)), reverse=True)  # fmt: skip
    badges = tuple(NewBadge(r.round_id, r.round_code, b) for r in facts.rounds
                   for b in r.badges if b in grant.badges.get(r.round_id, ()))  # fmt: skip
    mstones = tuple(
        NewMilestone(c.championship_id, c.name, c.points, c.reached, c.progress.reached)
        for c in facts.championships if c.championship_id in grant.milestones
    )  # fmt: skip
    level = grant.level if grant.level != ac.Level.BEGINNER else None
    return Celebration(stream, tuple(rounds), badges, level, mstones, grant)


# ------------------------------------------------------------------ authoritative facts
def _points(conn: Connection, round_id: UUID, me: UUID, stream: str, r) -> RoundPoints | None:
    """Positive championship points from the round's latest published score set (the
    values ``leaderboards.my_round_result`` shows); ``None`` otherwise."""
    name, _status, counts, *_ = _round_championship(conn, round_id, stream)
    row = conn.execute(
        text(
            "SELECT rs.rank, rs.gross, rs.points, rs.status, (SELECT count(*) FROM "
            "app.round_scores x WHERE x.score_set_id = s.id AND x.rank = rs.rank) AS same_rank "
            "FROM app.score_sets s JOIN app.round_scores rs ON rs.score_set_id = s.id "
            "WHERE s.round_id = :r AND rs.user_id = :u ORDER BY s.revision DESC LIMIT 1"
        ),
        {"r": round_id, "u": me},
    ).one_or_none()
    if counts is not True or row is None or row.status != "ranked" or not row.points:
        return None  # practice, void, refunded, not counted, pending assignment, zero
    return RoundPoints(round_id, r.round_code, r.deadline_at, name, row.points, row.gross,
                       row.rank, row.same_rank > 1)  # fmt: skip


def _facts(engine: Engine, me: UUID, stream: str, *, points_for: Callable[[UUID], bool]) -> Facts:
    """One REPEATABLE READ snapshot. ``points_for``: which rounds need their points read
    (only rounds not yet acknowledged for points: a baseline needs none)."""
    with _snapshot(engine) as conn:
        eligible = ac._rounds(conn, me, stream, None)
        ids = [r.round_id for r in eligible]
        review = set(conn.execute(
            text("SELECT id FROM app.rounds WHERE id = ANY(:ids) AND status = 'settling'"),
            {"ids": ids},
        ).scalars()) if ids else set()  # fmt: skip
        rounds = []
        for r in eligible:
            rf = RoundFacts(r.round_id, r.round_code, r.deadline_at, r.badges,
                            r.round_id in review, None)  # fmt: skip
            if not rf.under_review and points_for(r.round_id):
                rf = replace(rf, points=_points(conn, r.round_id, me, stream, rf))
            rounds.append(rf)
        champs = []
        for c in conn.execute(
            text(
                "SELECT c.id, c.display_name, c.start_date, cs.points FROM app.championships c "
                "JOIN app.championship_versions v ON v.championship_id = c.id "
                "AND v.version = c.current_version "
                "JOIN app.championship_standings cs ON cs.version_id = v.id AND cs.user_id = :me "
                "WHERE c.stream = :stream ORDER BY c.ordinal"
            ),
            {"me": me, "stream": stream},
        ):
            reasons, _codes = _review(conn, c.id)
            champs.append(ChampionshipFacts(c.id, c.display_name, c.start_date, c.points,
                                            bool(reasons)))  # fmt: skip
    return Facts(
        tuple(rounds),
        ac.level_for(_counts(rounds)),
        ac.level_for(_counts(r for r in rounds if not r.under_review)),
        tuple(champs),
    )


# ------------------------------------------------------------------ storage
def _load(row) -> Acked:
    return Acked(
        frozenset(row.points_rounds or ()),
        {UUID(k): frozenset(ac.Badge(b) for b in v) for k, v in row.badges.items()},
        ac.Level(row.level),
        {UUID(k): int(v) for k, v in row.milestones.items()},
    )


def _NONE(_round_id) -> bool:  # noqa: N802 - a constant predicate
    return False


_COLS = "baseline_pending, points_rounds, badges, level, milestones"


def _read(engine: Engine, me: UUID, stream: str):
    with engine.connect() as conn:
        return conn.execute(
            text(f"SELECT {_COLS} FROM app.celebration_acks WHERE user_id = :u AND stream = :s"),
            {"u": me, "s": stream},
        ).one_or_none()


def _locked(conn: Connection, me: UUID, stream: str):
    """The participant's row for ``stream``, created if missing, locked until commit
    (concurrent first acknowledgements: one INSERT wins, the other waits on the lock)."""
    conn.execute(
        text("INSERT INTO app.celebration_acks (user_id, stream) VALUES (:u, :s) "
             "ON CONFLICT (user_id, stream) DO NOTHING"),
        {"u": me, "s": stream},
    )  # fmt: skip
    return conn.execute(
        text(f"SELECT {_COLS} FROM app.celebration_acks WHERE user_id = :u AND stream = :s "
             "FOR UPDATE"),
        {"u": me, "s": stream},
    ).one()  # fmt: skip


def _store(conn: Connection, me: UUID, stream: str, a: Acked) -> None:
    t = to_token(stream, a)
    conn.execute(
        text(
            "UPDATE app.celebration_acks SET baseline_pending = false, "
            "points_rounds = CAST(:p AS uuid[]), badges = CAST(:b AS jsonb), level = :l, "
            "milestones = CAST(:m AS jsonb), updated_at = now() "
            "WHERE user_id = :u AND stream = :s"
        ),
        {"p": t["rounds"], "b": json.dumps(t["badges"]), "l": t["level"],
         "m": json.dumps(t["milestones"]), "u": me, "s": stream},
    )  # fmt: skip


def _settle_baseline(engine: Engine, me: UUID, stream: str) -> None:
    """Replace a pending baseline with the current state, silently (once: concurrent
    callers serialise on the row lock and the second finds nothing pending)."""
    with transaction(engine) as conn:
        row = _locked(conn, me, stream)
        if not row.baseline_pending:
            return
        facts = _facts(engine, me, stream, points_for=_NONE)
        _store(conn, me, stream, merge(_load(row), baseline(facts)))


# ------------------------------------------------------------------ public API
def pending(
    engine: Engine,
    viewer: Principal | None,
    *,
    secret: bytes,
    stream: str = "beta",
    include_development: bool = False,
) -> Celebration | None:
    """The viewer's unacknowledged celebration in one stream, or ``None`` (guests,
    nothing new, or the first evaluation of an existing account's baseline).
    Presenting it records nothing: only ``acknowledge`` does. ``secret``: the
    application secret (``AuthSettings.secret()``) that signs the presentation token."""
    _check_secret(secret)
    me = _viewer(viewer)
    if me is None:
        return None
    _visible(stream, include_development)
    row = _read(engine, me, stream)
    if row is not None and row.baseline_pending:
        _settle_baseline(engine, me, stream)
        return None
    acked = Acked() if row is None else _load(row)
    facts = _facts(engine, me, stream, points_for=lambda r: r not in acked.points_rounds)
    c = _celebration(stream, facts, new_since(facts, acked))
    if c is None:
        return None
    return replace(c, token=sign_token(secret, me, stream, c.acknowledgement))


def acknowledge(
    engine: Engine,
    viewer: Principal | None,
    token,
    *,
    secret: bytes,
    stream: str = "beta",
    include_development: bool = False,
) -> Acked | None:
    """Record the presented celebration (``Celebration.token``, echoed unchanged by the
    browser and verified against this participant and stream): only what is still new
    and valid now, merged monotonically with the stored state under the row lock.
    Returns the stored state (``None`` for guests)."""
    _check_secret(secret)
    me = _viewer(viewer)
    if me is None:
        return None
    _visible(stream, include_development)
    shown = verify_token(secret, me, stream, token)
    with transaction(engine) as conn:
        row = _locked(conn, me, stream)
        acked = _load(row)
        if row.baseline_pending:  # never evaluated: the baseline first, nothing celebrated
            facts = _facts(engine, me, stream, points_for=_NONE)
            stored = merge(acked, baseline(facts))
        else:
            todo = shown.points_rounds - acked.points_rounds
            facts = _facts(engine, me, stream, points_for=todo.__contains__)
            stored = merge(acked, presented_and_valid(shown, facts, acked))
        _store(conn, me, stream, stored)
    return stored
