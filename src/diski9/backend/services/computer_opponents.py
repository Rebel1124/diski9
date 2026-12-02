"""Computer opponents in the competition database (Phase 8 CP7.1; accepted design
``docs/architecture/phase8_cp7_design.md`` at ``584994d``, §1 and §4-§5).

* **Identities.** Twenty permanent accounts, each with exactly one
  ``user_identities`` row of provider ``computer`` (subject = the stable opponent key
  ``opp01``-``opp20``), a profile with the stored username, a fixed anonymous alias,
  no email, role, terms acceptance, entitlement or session. Sign-in only ever maps
  ``supabase`` identities, so nobody can sign in as an opponent.
  :func:`computer_principal` acts only for such an account.
* **Entries.** :func:`enter_round` uses the ordinary services, in order: draft save,
  review (rolling rounds) and :func:`~.entries.confirm_entry` with ``replace=False``
  and the idempotency key ``cpu:<round_id>:<key>``. Every validation, deadline,
  cutoff, freshness, lock, digest and irrevocability rule is the human path's; a
  confirmed opponent is never rebuilt, replaced or withdrawn.
* **Timing.** T = max(10:00 SAST on the window-start date, publication + 60 min); the
  catch-up window ends at E = min(T + 24 h, entry close); no attempt if T >= close.
  Recomputed from the round row every time; nothing is stored.
* **Retries.** The seed is fixed per (stream, round, opponent, strategy version); the
  pool fingerprint covers the edition and the actual eligible outcome set. An
  unchanged fingerprint rebuilds the identical portfolio; a changed one legitimately
  regenerates (unconfirmed opponents only). An ``unexpected`` or ``infeasible``
  outcome is not retried until the fingerprint changes.
* **Audit.** A ``computer_entry.intent`` record is committed *before* each attempt (no
  intent, no attempt) and a ``computer_entry.outcome`` record after it, each in its
  own transaction, so a rolled-back entry cannot erase its evidence. Both carry the
  attempt id. No attempt-tracking table.
* **Streams.** Development and Beta only (``jobs.config.AUTOMATABLE_STREAMS``);
  Official is refused until its separately approved activation.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError

from diski9.challenge import opponents as eng
from diski9.challenge.config import get_config

from ..auth.permissions import Principal
from ..auth.usernames import _skeleton
from ..db import db_now, transaction
from ..db.schema import (
    audit_log,
    championship_series,
    entries,
    profiles,
    round_schedules,
    rounds,
    user_identities,
    users,
)
from ..jobs.config import AUTOMATABLE_STREAMS
from ..repositories import accounts as accounts_repo
from ..repositories import ops as ops_repo
from . import drafts, editions, rolling, snapshots
from . import entries as entries_svc
from . import review as review_svc
from .common import (
    PersistenceFailed,
    RoundClosed,
    ServiceError,
    VersionConflict,
)
from .competition import stream_of

logger = logging.getLogger(__name__)

SAST = ZoneInfo("Africa/Johannesburg")
NOMINAL_TIME = time(10, 0)  # Friday 10:00 SAST for weekend rounds
AFTER_PUBLICATION = timedelta(minutes=60)
CATCH_UP = timedelta(hours=24)
TARGET = "computer_entry"
INTENT, OUTCOME = "computer_entry.intent", "computer_entry.outcome"
HOLD = frozenset({"unexpected", "infeasible"})  # not retried until the pool changes
FAILURES = frozenset({"transient", "unexpected", "audit_failed", "unprovisioned"})
_LOCK = "diski9:computer-opponents:provision"


class OpponentsRefused(ServiceError):
    code = "opponents_refused"


class AuditFailed(ServiceError):
    code = "audit_failed"


class _Stale(Exception):
    """The review found the portfolio no longer matches the current edition."""


# ------------------------------------------------------------------ timing
@dataclass(frozen=True)
class Window:
    nominal: datetime  # N: 10:00 SAST on the window-start date
    start: datetime  # T
    end: datetime  # E
    viable: bool  # False when publication came too close to entry close (T >= C)

    def contains(self, now: datetime) -> bool:
        return self.viable and self.start <= now < self.end


def entry_window(published_at: datetime, deadline_at: datetime, window_start: datetime) -> Window:
    """T = max(N, P + 60 min); E = min(T + 24 h, C); viable only while T < C."""
    day = window_start.astimezone(SAST).date()
    nominal = datetime.combine(day, NOMINAL_TIME, tzinfo=SAST)
    start = max(nominal, published_at + AFTER_PUBLICATION)
    end = min(start + CATCH_UP, deadline_at)
    return Window(nominal, start, end, start < deadline_at)


def window_reason(r, now: datetime) -> str | None:
    """None when computer entries are due for round row ``r`` at ``now``; otherwise
    why not (one line, for reports)."""
    if r.status != "open" or r.published_at is None or r.deadline_at is None:
        return f"round is {r.status}"
    w = entry_window(r.published_at, r.deadline_at, r.window_start_at)
    if not w.viable:
        return "published too late for computer entries (scheduled time is after entry close)"
    if now < w.start:
        return f"scheduled for {w.start.astimezone(SAST):%a %d %b %H:%M} SAST"
    if now >= w.end:
        return "catch-up window ended; remaining computer opponents skip this round"
    return None


# ------------------------------------------------------------------ identities
@dataclass(frozen=True)
class EnsureReport:
    existing: int
    created: tuple[str, ...]
    conflicts: tuple[tuple[str, str], ...]  # (opponent key, human username) - never changed


def _reserved(o: eng.Opponent) -> set[str]:
    return {_skeleton(re.sub(r"[&']", "", n)) for n in (o.display_name, o.username)}


def opponent_accounts(conn) -> dict[str, UUID]:
    """Opponent key -> user id for provisioned computer accounts."""
    rows = conn.execute(
        select(user_identities.c.subject, user_identities.c.user_id).where(
            user_identities.c.provider == eng.IDENTITY_PROVIDER
        )
    ).all()
    return {r.subject: r.user_id for r in rows if r.subject in eng.BY_KEY}


def computer_user_ids(conn) -> set[UUID]:
    return set(
        conn.execute(
            select(user_identities.c.user_id).where(
                user_identities.c.provider == eng.IDENTITY_PROVIDER
            )
        ).scalars()
    )


def ensure_opponents(engine: Engine, *, actor: UUID | None = None) -> EnsureReport:
    """Create any missing computer opponent account (idempotent; serialised by an
    advisory lock; audited). A human already holding a reserved name is reported as
    a conflict, that opponent is skipped, and the human account is never touched."""
    with transaction(engine) as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _LOCK})
        have = opponent_accounts(conn)
        missing = [o for o in eng.REGISTRY if o.key not in have]
        if not missing:
            return EnsureReport(len(have), (), ())
        computers = computer_user_ids(conn)
        humans = {
            _skeleton(re.sub(r"[&']", "", r.username)): r.username
            for r in conn.execute(select(profiles.c.user_id, profiles.c.username))
            if r.user_id not in computers
        }
        created, conflicts = [], []
        for o in missing:
            clash = sorted(humans[s] for s in _reserved(o) if s in humans)
            if clash:
                conflicts.append((o.key, clash[0]))
                continue
            uid = accounts_repo.create_user(conn)
            accounts_repo.link_identity(conn, uid, eng.IDENTITY_PROVIDER, o.key)
            accounts_repo.create_profile(conn, uid, o.username, o.alias)
            created.append(o.key)
        if created or conflicts:
            ops_repo.record_audit(
                conn, action="computer_opponents.created", target_type="computer_opponents",
                target_id=",".join(created) or "-", actor=actor,
                actor_role="operator" if actor else "system",
                reason="Phase 8 CP7.1 computer opponents",
                after={"created": created, "conflicts": [list(c) for c in conflicts],
                       "strategy_version": eng.STRATEGY_VERSION},
            )  # fmt: skip
        for key, name in conflicts:
            logger.warning("computer opponent %s not provisioned: name held by %r", key, name)
    return EnsureReport(len(have), tuple(created), tuple(conflicts))


def computer_principal(engine: Engine, user_id: UUID) -> Principal:
    """A server-built principal for a computer opponent only: an active account whose
    only identity is one ``computer`` identity with a registered key. Anything else
    (any human, any mixed account) is refused. Never exposed through HTTP."""
    with transaction(engine) as conn:
        ids = conn.execute(
            select(user_identities.c.provider, user_identities.c.subject).where(
                user_identities.c.user_id == user_id
            )
        ).all()
        status = conn.execute(select(users.c.status).where(users.c.id == user_id)).scalar()
        username = conn.execute(
            select(profiles.c.username).where(profiles.c.user_id == user_id)
        ).scalar()
        now = db_now(conn)
    if (
        len(ids) != 1
        or ids[0].provider != eng.IDENTITY_PROVIDER
        or ids[0].subject not in eng.BY_KEY
        or status != "active"
    ):
        raise OpponentsRefused("Only computer opponent accounts can be used by the runner.")
    return Principal(user_id=user_id, onboarded=True, username=username, authenticated_at=now,
                     reauthenticated_at=now, now=now,
                     extra={"via": "computer-runner", "opponent": ids[0].subject})  # fmt: skip


# ------------------------------------------------------------------ counts (F5)
@dataclass(frozen=True)
class Counts:
    humans: int
    computers: int

    @property
    def total(self) -> int:
        return self.humans + self.computers


def participation_counts(engine: Engine, round_id: UUID) -> Counts:
    """Confirmed (current) entries of a round split into humans and computer
    opponents. Human-participation evidence (F5) must use ``humans`` only."""
    with transaction(engine) as conn:
        comp = computer_user_ids(conn)
        users_ = conn.execute(
            select(entries.c.user_id).where(
                entries.c.round_id == round_id, entries.c.current_submission_id.is_not(None)
            )
        ).scalars()
        n_c = n_h = 0
        for u in users_:
            if u in comp:
                n_c += 1
            else:
                n_h += 1
    return Counts(n_h, n_c)


def human_entry_user_ids(conn, round_id: UUID) -> set[UUID]:
    """User ids of the human (non-computer) confirmed entries of a round."""
    comp = computer_user_ids(conn)
    rows = conn.execute(
        select(entries.c.user_id).where(
            entries.c.round_id == round_id, entries.c.current_submission_id.is_not(None)
        )
    ).scalars()
    return {u for u in rows if u not in comp}


# ------------------------------------------------------------------ audit
def _target(round_id: UUID, key: str) -> str:
    return f"{round_id}:{key}"


def _audit(engine: Engine, action: str, round_id: UUID, key: str, uid: UUID | None,
           after: dict, job_run_id: int | None) -> int:  # fmt: skip
    """One committed audit row in its own transaction (raises AuditFailed)."""
    try:
        with transaction(engine) as conn:
            return ops_repo.record_audit(
                conn, action=action, target_type=TARGET, target_id=_target(round_id, key),
                actor=uid, actor_role="system", after=after, job_run_id=job_run_id,
            )  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - reported, never silent
        logger.error("computer entry audit failed (%s): %s", action, type(exc).__name__)
        raise AuditFailed(f"the {action} audit record could not be written") from exc


@dataclass(frozen=True)
class LastAttempt:
    attempt: str
    fingerprint: str
    outcome: str | None  # None: intent without an outcome record


def last_attempt(conn, round_id: UUID, key: str) -> LastAttempt | None:
    """The opponent's latest attempt in this round, correlated by attempt id."""
    a = audit_log.c
    rows = conn.execute(
        select(a.action, a.after)
        .where(a.target_type == TARGET, a.target_id == _target(round_id, key))
        .order_by(a.id.desc())
        .limit(20)
    ).all()
    intent = next((r.after for r in rows if r.action == INTENT), None)
    if intent is None:
        return None
    outcome = next(
        (r.after.get("outcome") for r in rows
         if r.action == OUTCOME and r.after.get("attempt") == intent.get("attempt")),
        None,
    )  # fmt: skip
    return LastAttempt(intent["attempt"], intent.get("fingerprint", ""), outcome)


def should_attempt(last: LastAttempt | None, fingerprint: str) -> bool:
    """Retry policy: always after a transient, stale or unrecorded outcome (a rebuild
    on an unchanged pool reproduces the identical portfolio); after ``unexpected`` or
    ``infeasible`` only once the pool fingerprint has changed."""
    if last is None or last.outcome not in HOLD:
        return True
    return last.fingerprint != fingerprint


# ------------------------------------------------------------------ runner
@dataclass(frozen=True)
class OpponentResult:
    key: str
    outcome: str  # confirmed | already_entered | held | infeasible | stale | transient |
    # unexpected | closed | audit_failed | unprovisioned
    detail: str = ""


@dataclass
class RunReport:
    round_code: str
    stream: str
    reason: str | None  # None when the runner was due and ran
    fingerprint: str | None = None
    results: list[OpponentResult] = field(default_factory=list)
    conflicts: tuple[tuple[str, str], ...] = ()

    def count(self, *outcomes: str) -> int:
        return sum(r.outcome in outcomes for r in self.results)

    @property
    def failed(self) -> bool:
        return any(r.outcome in FAILURES for r in self.results)

    def summary(self) -> str:
        if self.reason:
            return self.reason
        parts = [f"{self.count('confirmed')} entered",
                 f"{self.count('already_entered')} already in"]  # fmt: skip
        for o in ("held", "infeasible", "stale", "closed", *sorted(FAILURES)):
            if n := self.count(o):
                parts.append(f"{n} {o}")
        return ", ".join(parts)


def _round(conn, round_id: UUID):
    r = conn.execute(
        select(rounds, championship_series.c.code.label("series"),
               round_schedules.c.deadline_buffer_minutes.label("buffer"))
        .select_from(rounds
                     .join(championship_series, championship_series.c.id == rounds.c.series_id)
                     .join(round_schedules, round_schedules.c.id == rounds.c.schedule_id))
        .where(rounds.c.id == round_id)
    ).one_or_none()  # fmt: skip
    if r is None:
        raise OpponentsRefused("No such round.")
    return r


def missing_count(conn, round_id: UUID) -> int:
    """Registered opponents without a confirmed entry in the round."""
    have = opponent_accounts(conn)
    entered = conn.execute(
        select(func.count()).where(
            entries.c.round_id == round_id,
            entries.c.current_submission_id.is_not(None),
            entries.c.user_id.in_(list(have.values()) or [uuid.uuid4()]),
        )
    ).scalar_one()
    return len(eng.REGISTRY) - entered


def enter_round(
    engine: Engine,
    round_id: UUID,
    *,
    at: datetime | None = None,
    job_run_id: int | None = None,
    actor: UUID | None = None,
    streams: frozenset[str] | tuple[str, ...] = AUTOMATABLE_STREAMS,
) -> RunReport:
    """Enter every computer opponent that has no confirmed entry, if the round is
    inside its computer-entry window. ``at`` replaces the database clock for the
    *window decision only* and is accepted only for development rounds in a
    non-production environment; every entry rule still uses the database clock."""
    with transaction(engine) as conn:
        r = _round(conn, round_id)
        now = db_now(conn)
    stream = stream_of(r.is_development, r.series)
    if stream == "official" or stream not in AUTOMATABLE_STREAMS or stream not in streams:
        raise OpponentsRefused(
            f"Computer opponents cannot enter {stream} rounds"
            + (" until Official activation is approved." if stream == "official" else ".")
        )
    if at is not None:
        from ..dev_championship import require_development

        require_development()
        if not r.is_development:
            raise OpponentsRefused("A time override is accepted only for development rounds.")
    report = RunReport(r.code, stream, window_reason(r, at or now))
    if report.reason:
        return report
    ensured = ensure_opponents(engine, actor=actor)
    report.conflicts = ensured.conflicts
    with transaction(engine) as conn:
        accounts = opponent_accounts(conn)
        sid, _edition, snap = snapshots.CACHE.current(conn, round_id)
        clock = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    config = get_config(r.config_version)
    is_rolling = rolling.is_rolling(r.rules_version)
    usable, _ = editions.usable_outcomes(snap, config, clock, r.buffer, check_fresh=is_rolling)
    fp = eng.pool_fingerprint(sid, snap.fingerprint, usable)
    report.fingerprint = fp
    leagues = {f.fixture_id: f.league_id for f in snap.fixtures}
    offset = (at - now) if at is not None else timedelta(0)
    ctx = _Ctx(engine, round_id, r.code, stream, sid, snap, config, usable, leagues, fp,
               is_rolling, job_run_id, r, offset, actor)  # fmt: skip
    for o in eng.REGISTRY:
        uid = accounts.get(o.key)
        if uid is None:
            report.results.append(OpponentResult(o.key, "unprovisioned", "name conflict"))
            continue
        try:
            report.results.append(_attempt(ctx, o, uid))
        except Exception as exc:  # noqa: BLE001 - one opponent never stops the others
            logger.error("computer opponent %s: %s", o.key, type(exc).__name__)
            report.results.append(OpponentResult(o.key, "unexpected", type(exc).__name__))
    return report


@dataclass(frozen=True)
class _Ctx:
    engine: Engine
    round_id: UUID
    round_code: str
    stream: str
    snapshot_id: int
    snap: object
    config: object
    usable: list
    leagues: dict
    fingerprint: str
    is_rolling: bool
    job_run_id: int | None
    round_row: object  # the round as read at the start (its window never moves earlier)
    offset: timedelta  # development override: ``at`` minus the database clock at the start
    requested_by: UUID | None = None  # the operator who ran ``opponents enter`` (CP7.3)


def _window_closed(ctx: _Ctx) -> str | None:
    """The computer-entry window re-checked now (database clock, plus the
    development override's fixed offset so elapsed time still counts): a runner
    that starts inside the window never submits after its catch-up deadline, even
    while human entries remain open."""
    with transaction(ctx.engine) as conn:
        clock = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    return window_reason(ctx.round_row, clock + ctx.offset)


class _WindowClosed(Exception):
    """The computer-entry window ended before this confirmation."""


def _has_entry(engine: Engine, p: Principal, round_id: UUID) -> bool:
    return entries_svc.get_entry(engine, p, round_id).current is not None


def _classify(exc: BaseException) -> str:
    if isinstance(exc, RoundClosed | _WindowClosed):
        return "closed"
    if isinstance(exc, _Stale | entries_svc.FixtureClosed | entries_svc.PriceExpired
                  | entries_svc.ReviewChanged | VersionConflict):  # fmt: skip
        return "stale"
    if isinstance(exc, PersistenceFailed | SQLAlchemyError):
        return "transient"
    return "unexpected"


def _attempt(ctx: _Ctx, o: eng.Opponent, uid: UUID) -> OpponentResult:
    p = computer_principal(ctx.engine, uid)
    if _has_entry(ctx.engine, p, ctx.round_id):
        return OpponentResult(o.key, "already_entered")
    if why := _window_closed(ctx):  # nothing attempted, nothing written
        return OpponentResult(o.key, "closed", why)
    with transaction(ctx.engine) as conn:
        last = last_attempt(conn, ctx.round_id, o.key)
    if not should_attempt(last, ctx.fingerprint):
        return OpponentResult(o.key, "held", f"last outcome {last.outcome}; pool unchanged")
    seed = eng.seed_for(ctx.stream, ctx.round_code, o.key)
    built = eng.build(o, ctx.usable, ctx.snap.snapshot_at, ctx.config, seed, ctx.leagues)
    attempt = uuid.uuid4().hex
    intent = {
        "attempt": attempt, "opponent": o.key, "strategy_version": eng.STRATEGY_VERSION,
        "fingerprint": ctx.fingerprint, "snapshot_id": ctx.snapshot_id,
        "seed_digest": eng.seed_digest(seed), "portfolio_digest": built.digest(),
        "selections": ["|".join(map(str, x.key)) for x in built.portfolio],
        "pool_size": built.pool_size, "model_coverage": built.model_coverage,
        "betas": dict(built.betas) if o.varies else None,
    }  # fmt: skip
    if ctx.requested_by is not None:  # an operator's manual run (the scheduler has job_run_id)
        intent["requested_by"] = str(ctx.requested_by)
    try:
        intent_id = _audit(ctx.engine, INTENT, ctx.round_id, o.key, uid, intent, ctx.job_run_id)
    except AuditFailed as exc:
        return OpponentResult(o.key, "audit_failed", exc.message)  # no intent, no attempt
    outcome, detail, submission = _submit(ctx, p, built)
    if outcome in ("stale", "unexpected") and _has_entry(ctx.engine, p, ctx.round_id):
        outcome, detail = "already_entered", "entered concurrently"
    record = {"attempt": attempt, "intent_id": intent_id, "outcome": outcome,
              "detail": detail, "submission_id": submission}  # fmt: skip
    try:
        _audit(ctx.engine, OUTCOME, ctx.round_id, o.key, uid, record, ctx.job_run_id)
    except AuditFailed as exc:  # the entry (if any) stands; the failure is reported
        return OpponentResult(o.key, "audit_failed", f"{outcome}; {exc.message}")
    return OpponentResult(o.key, outcome, detail)


def _submit(ctx: _Ctx, p: Principal, built: eng.BuildResult) -> tuple[str, str, str | None]:
    if not built.ok:
        return "infeasible", "no valid portfolio in the eligible pool", None
    try:
        current = drafts.get_draft(ctx.engine, p, ctx.round_id)
        d = drafts.save_draft(ctx.engine, p, ctx.round_id, built.selections(),
                              expected_version=current.version)  # fmt: skip
        reviewed = None
        if ctx.is_rolling:
            rv = review_svc.review_portfolio(ctx.engine, p, ctx.round_id)
            if rv.problems or rv.snapshot_id != ctx.snapshot_id:
                raise _Stale("the edition or eligibility changed before confirmation")
            reviewed = list(rv.digests)
        e = entries_svc.get_entry(ctx.engine, p, ctx.round_id)
        if why := _window_closed(ctx):  # immediately before the confirmation
            raise _WindowClosed(why)
        view = entries_svc.confirm_entry(
            ctx.engine, p, ctx.round_id, draft_version=d.version,
            expected_entry_version=e.version,
            idempotency_key=f"cpu:{ctx.round_id}:{p.extra['opponent']}",
            replace=False, reviewed=reviewed,
        )  # fmt: skip
    except (ServiceError, SQLAlchemyError, _Stale, _WindowClosed) as exc:
        kind = _classify(exc)
        msg = exc.message if isinstance(exc, ServiceError) else str(exc) or type(exc).__name__
        if isinstance(exc, SQLAlchemyError):
            msg = type(exc).__name__  # never a statement or a connection string
        return kind, msg[:300], None
    return "confirmed", "", str(view.current.id) if view.current else None


# ------------------------------------------------------------------ status
@dataclass(frozen=True)
class OpponentStatus:
    key: str
    display_name: str
    entered_at: datetime | None
    last_outcome: str | None


def round_status(engine: Engine, round_id: UUID) -> tuple[RunReport, list[OpponentStatus], Counts]:
    """Read-only: the window decision now, each opponent's entry time or latest
    audited outcome, and the human/computer entry counts."""
    with transaction(engine) as conn:
        r = _round(conn, round_id)
        now = db_now(conn)
        accounts = opponent_accounts(conn)
        subs = dict(
            conn.execute(text(
                "SELECT e.user_id, s.submitted_at FROM app.entries e "
                "JOIN app.submissions s ON s.id = e.current_submission_id "
                "WHERE e.round_id = :r"), {"r": round_id}).all()
        )  # fmt: skip
        out = []
        for o in eng.REGISTRY:
            uid = accounts.get(o.key)
            last = last_attempt(conn, round_id, o.key)
            out.append(OpponentStatus(o.key, o.display_name, subs.get(uid) if uid else None,
                                      last.outcome if last else None))  # fmt: skip
    stream = stream_of(r.is_development, r.series)
    return (
        RunReport(r.code, stream, window_reason(r, now)),
        out,
        participation_counts(engine, round_id),
    )


__all__ = [
    "Counts",
    "EnsureReport",
    "OpponentsRefused",
    "RunReport",
    "Window",
    "computer_principal",
    "ensure_opponents",
    "enter_round",
    "entry_window",
    "human_entry_user_ids",
    "missing_count",
    "participation_counts",
    "round_status",
    "should_attempt",
    "window_reason",
]
