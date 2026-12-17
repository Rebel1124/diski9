"""PostgreSQL store for research runs (Phase 9 CP9.2-C).

Implements the ``diski9.match_research.lifecycle.Repository`` protocol, so
``ResearchService`` behaves exactly as with the offline ``InMemoryRepository``.

Identity and trust boundary:

* A repository instance is bound to one **authenticated** user (``user_id``), taken
  by the caller from the server-side session principal (web) or from the
  server-minted research session (worker); never from a browser-supplied value.
* Every transaction sets ``match_research.user_id`` (transaction-local) and the
  schema's row-level security restricts both runtime roles to that user's rows, so a
  query that forgets an ownership filter still cannot read or change another user's
  research. PostgreSQL cannot verify the setting itself: it trusts the application
  or worker process that holds the role's credentials. RLS therefore protects against
  repository mistakes and cross-user mix-ups, not against a compromised process.
* ``db_role`` (``SET LOCAL ROLE``) lets tests and maintenance tools act as a runtime
  role on an owner connection; deployments log in as a user that is a member of the
  runtime role instead.

Atomicity: ``update`` locks the run row (``FOR UPDATE``) and applies only the changes
the lifecycle allows (terminal transition, reveal, new revisions, decisions), each
guarded in SQL (``WHERE status = 'running'``, ``WHERE revealed_at IS NULL``,
``WHERE decision IS NULL``) and by the schema's triggers and unique indexes, in one
transaction. Any failure rolls the whole change back.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from diski9.match_research import budget, sealing
from diski9.match_research.contracts import (
    Baseline,
    MatchupProvenance,
    ResearchContext,
    parse_proposal,
)
from diski9.match_research.lifecycle import TERMINAL, LifecycleError, Revision, Run, summarise
from diski9.match_research.validation import Outcome

from ..db.engine import transaction
from . import ambient

RUNTIME_ROLES = ("diski9_app", "diski9_research")


def _json(obj) -> str:
    return json.dumps(sealing.plain(obj), sort_keys=True)


def _baseline(d: dict) -> Baseline:
    eg = d.get("estimated_goals")
    cutoff = d.get("information_cutoff")
    window_end = d.get("observation_window_end")  # absent on rows stored before CP9.4-A
    return Baseline(
        d["state"],
        d.get("source"),
        d.get("label"),
        {k: Decimal(v) for k, v in eg.items()} if eg else None,
        d.get("probabilities"),
        d.get("stamp"),
        datetime.fromisoformat(cutoff) if cutoff else None,
        d.get("quality"),
        d.get("unavailable_reason"),
        datetime.fromisoformat(window_end) if window_end else None,
        # absent on rows stored before CP9.5-A (P9-CP95-GMV-PROVENANCE)
        d.get("model_version"),
        d.get("model_params_hash"),
        # absent or null on rows stored before CP9.5-D (P9-CP95D-STAMP): never filled in
        matchup=MatchupProvenance.from_record(d["matchup"]) if d.get("matchup") else None,
        freshness=d.get("freshness"),
        snapshot_at=_dt(d.get("snapshot_at")),
        fixture_changed=d.get("fixture_changed"),
        change_recorded_at=_dt(d.get("change_recorded_at")),
        changed_fields=tuple(d["changed_fields"]) if d.get("changed_fields") is not None else None,
        unavailable_code=d.get("unavailable_code"),
    )


def _dt(v):
    return datetime.fromisoformat(v) if v else None


class PostgresResearchRepository:
    def __init__(self, engine: Engine, *, user_id, db_role: str | None = None):
        if db_role is not None and db_role not in RUNTIME_ROLES:
            raise ValueError(f"unknown runtime role {db_role!r}")
        self.engine = engine
        self.user_id = str(UUID(str(user_id)))
        self.db_role = db_role

    @contextmanager
    def _tx(self) -> Iterator[Connection]:
        joined = ambient.current(self.engine, self.db_role)  # CP9.7 Stage 2c+
        if joined is not None:
            ambient.join(joined, self.user_id)
            try:
                yield joined
            except DBAPIError as exc:
                raise LifecycleError(f"research store refused the change: {exc.orig}") from exc
            return
        try:
            with transaction(self.engine) as conn:
                if self.db_role:
                    conn.execute(text(f'SET LOCAL ROLE "{self.db_role}"'))
                conn.execute(
                    text("SELECT set_config('match_research.user_id', :u, true)"),
                    {"u": self.user_id},
                )
                yield conn
        except DBAPIError as exc:
            raise LifecycleError(f"research store refused the change: {exc.orig}") from exc

    # ------------------------------------------------------------------ protocol
    def insert(self, run: Run) -> None:
        with self._tx() as conn:
            self._insert(conn, run)

    def _insert(self, conn: Connection, run: Run) -> None:
        if run.user_id != self.user_id:
            raise LifecycleError("a research run belongs to the authenticated user")
        if run.status != "running" or run.revisions or run.revealed_at:
            raise LifecycleError("a research run starts as running")
        conn.execute(
            text(
                "INSERT INTO match_research.runs (id, user_id, assistant, origin, "
                "fixture_id, kickoff_at, as_of, baseline_state, baseline, research_input, "
                "input_fingerprint, methodology_version, policy_version, provider, "
                "requested_at) VALUES (:id, :user_id, :assistant, :origin, :fixture_id, "
                ":kickoff_at, :as_of, :state, CAST(:baseline AS jsonb), "
                "CAST(:research_input AS jsonb), :fp, :mv, :pv, CAST(:provider AS jsonb), "
                ":requested_at)"
            ),
            {
                "id": run.id,
                "user_id": run.user_id,
                "assistant": run.assistant,
                "origin": run.origin,
                "fixture_id": run.context.fixture_id,
                "kickoff_at": run.context.kickoff_at,
                "as_of": run.context.as_of,
                "state": run.context.baseline.state,
                "baseline": _json(run.context.baseline),
                "research_input": json.dumps(run.research_input, sort_keys=True),
                "fp": run.input_fingerprint,
                "mv": run.methodology_version,
                "pv": _policy_version(),
                "provider": json.dumps(run.provider, sort_keys=True),
                "requested_at": run.requested_at,
            },
        )

    def get(self, run_id: str) -> Run:
        with self._tx() as conn:
            return self._load(conn, run_id)

    def running_for(self, user_id: str, assistant: str, fixture_id: int) -> Run | None:
        if str(user_id) != self.user_id:
            return None
        with self._tx() as conn:
            rid = conn.execute(
                text(
                    "SELECT id FROM match_research.runs WHERE user_id = :u AND assistant = :a "
                    "AND fixture_id = :f AND status = 'running'"
                ),
                {"u": self.user_id, "a": assistant, "f": fixture_id},
            ).scalar_one_or_none()
            return self._load(conn, str(rid)) if rid else None

    def update(self, run: Run) -> None:
        with self._tx() as conn:
            old = self._load(conn, run.id, lock=True)
            if old.status == "running":
                if run.revisions or run.revealed_at:
                    raise LifecycleError("a running research has no revisions or reveal")
                if run.status != "running":
                    self._finish(conn, run)
                return
            if (run.status, run.record, run.record_hash, run.completed_at) != (
                old.status,
                old.record,
                old.record_hash,
                old.completed_at,
            ) or run.research_input != old.research_input:
                raise LifecycleError("a terminal run record cannot be modified")
            if run.revealed_at != old.revealed_at:
                if old.revealed_at is not None:
                    raise LifecycleError("the market reveal time is set once")
                res = conn.execute(
                    text(
                        "UPDATE match_research.runs SET revealed_at = :t "
                        "WHERE id = :id AND revealed_at IS NULL"
                    ),
                    {"t": run.revealed_at, "id": run.id},
                )
                if res.rowcount != 1:
                    raise LifecycleError("the market reveal was recorded concurrently")
            if len(run.revisions) < len(old.revisions):
                raise LifecycleError("revisions are append-only")
            for a, b in zip(old.revisions, run.revisions, strict=False):
                if (a.content, a.revision_hash, a.previous_hash) != (
                    b.content,
                    b.revision_hash,
                    b.previous_hash,
                ):
                    raise LifecycleError("an existing revision cannot be modified")
                if (a.decision, a.decided_by, a.decided_at) != (
                    b.decision,
                    b.decided_by,
                    b.decided_at,
                ):
                    if a.decision is not None:
                        raise LifecycleError("a revision decision is set once")
                    res = conn.execute(
                        text(
                            "UPDATE match_research.revisions SET decision = :d, "
                            "decided_by = :by, decided_at = :at "
                            "WHERE run_id = :run AND seq = :seq AND decision IS NULL"
                        ),
                        {
                            "d": b.decision,
                            "by": b.decided_by,
                            "at": b.decided_at,
                            "run": run.id,
                            "seq": b.seq,
                        },
                    )
                    if res.rowcount != 1:
                        raise LifecycleError("the revision was decided concurrently")
            for rev in run.revisions[len(old.revisions) :]:
                conn.execute(
                    text(
                        "INSERT INTO match_research.revisions (run_id, seq, content, "
                        "previous_hash, revision_hash, revised_after_reveal, created_at) "
                        "VALUES (:run, :seq, CAST(:content AS jsonb), :prev, :hash, :after, :at)"
                    ),
                    {
                        "run": run.id,
                        "seq": rev.seq,
                        "content": json.dumps(rev.content, sort_keys=True),
                        "prev": rev.previous_hash,
                        "hash": rev.revision_hash,
                        "after": rev.revised_after_reveal,
                        "at": datetime.fromisoformat(rev.content["created_at"]),
                    },
                )

    # ------------------------------------------------------------- CP9.5-B budget
    # Every budget operation runs in one transaction that first takes the per-owner
    # advisory lock (transaction-scoped; no privileges needed), so reservations,
    # settlements and abandoned-run reconciliation for one owner are serialised.
    # Lock order is always: advisory lock, then row locks.
    def _lock(self, conn: Connection) -> None:
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": "diski9.match_research.budget:" + self.user_id},
        )

    def _owner(self, user_id) -> None:
        if str(user_id) != self.user_id:
            raise LifecycleError("budget operations belong to the authenticated user")

    def _budget_state(self, conn: Connection, r) -> budget.BudgetState:
        per = budget.periods(r.now, r.config.timezone)
        one = lambda sql, **kw: conn.execute(text(sql), kw).scalar_one()  # noqa: E731
        running = self._running_providers(conn)
        u = self.user_id  # explicit owner predicates, in addition to row-level security
        return budget.BudgetState(
            month_cap_used=Decimal(one(
                "SELECT coalesce(sum(cap_relevant_usd), 0) FROM match_research.usage_ledger "
                "WHERE user_id = :u AND at >= :a AND at < :b", u=u, a=per.month_start,
                b=per.month_end)),
            open_reserved=budget.open_reserved(running),
            running_investigations=len(running),
            investigations_today=one(
                "SELECT count(*) FROM match_research.runs WHERE user_id = :u AND "
                "requested_at >= :a AND requested_at < :b", u=u, a=per.day_start,
                b=per.day_end),
            fact_checks_today=one(
                "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = :u AND "
                "operation = 'lookup' AND units->>'kind' = 'reservation' AND at >= :a "
                "AND at < :b", u=u, a=per.day_start, b=per.day_end),
            inflight_fact_checks=one(
                "SELECT count(*) FROM match_research.usage_ledger r WHERE r.user_id = :u AND "
                "r.operation = 'lookup' AND r.units->>'kind' = 'reservation' AND r.at > :since "
                "AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s WHERE "
                "s.user_id = :u AND s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' "
                "= r.units->>'lookup_id')", u=u,
                since=r.now - timedelta(seconds=r.config.fact_check_inflight_s)),
            # C3-M: unsettled usage_v2 reservations count against the ceiling (any age)
            open_lookup_reserved=Decimal(one(
                "SELECT coalesce(sum((r.units->>'reserved_usd')::numeric), 0) FROM "
                "match_research.usage_ledger r WHERE r.user_id = :u AND r.operation = "
                "'lookup' AND r.units->>'kind' = 'reservation' AND r.units->>'charge_model' "
                "= 'usage_v2' AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s "
                "WHERE s.user_id = :u AND s.units->>'kind' = 'settlement' AND "
                "s.units->>'lookup_id' = r.units->>'lookup_id')", u=u)),
            conversation_lookups_today=one(
                "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = :u AND "
                "operation = 'lookup' AND units->>'kind' = 'reservation' AND "
                "units->>'activity' = 'conversation' AND at >= :a AND at < :b", u=u,
                a=per.day_start, b=per.day_end),
            recent_lookups=len(recent := self._recent_lookup_times(
                conn, r.now - timedelta(seconds=r.config.runaway_window_s))),
            recent_lookup_times=tuple(recent),
            # CP9.8 Stage B: unsettled voice reservations (any age) count against the ceiling
            open_voice_reservations=one(_OPEN_VOICE.format(sel="count(*)"), u=u),
            open_voice_reserved=Decimal(one(_OPEN_VOICE.format(
                sel="coalesce(sum((r.units->>'reserved_usd')::numeric), 0)"), u=u)),
        )  # fmt: skip

    def _recent_lookup_times(self, conn: Connection, since) -> list:
        """CP9.8 C3: the owner's lookup reservations after ``since`` (all channels and
        activities), oldest first, except those settled ``not_sent`` - definitively never
        dispatched, nothing charged. Unsettled and every other settlement basis count
        (a dispatched call counts even when its reported charge is zero)."""
        return list(conn.execute(text(
            "SELECT r.at FROM match_research.usage_ledger r WHERE r.user_id = :u AND "
            "r.operation = 'lookup' AND r.units->>'kind' = 'reservation' AND r.at > :since "
            "AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s WHERE s.user_id = :u "
            "AND s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' = "
            "r.units->>'lookup_id' AND s.units->>'charge_basis' = 'not_sent') ORDER BY r.at"),
            {"u": self.user_id, "since": since}).scalars())  # fmt: skip

    def _sweep_lookups(self, conn: Connection, now, cfg) -> list[str]:
        """Settle unsettled usage_v2 lookup reservations older than the lookup abandon
        threshold at their full reservation, under the owner lock (C3-M)."""
        rows = [dict(m) for m in conn.execute(text(
            "SELECT * FROM match_research.usage_ledger r WHERE r.user_id = :u AND "
            "r.operation IN ('lookup', 'stt', 'tts') AND r.units->>'kind' = 'reservation' AND "
            "r.units->>'charge_model' = 'usage_v2' AND r.at <= :t AND NOT EXISTS (SELECT 1 "
            "FROM match_research.usage_ledger s WHERE s.user_id = :u AND s.units->>'kind' = "
            "'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id') ORDER BY r.at"),
            {"u": self.user_id,
             "t": now - timedelta(seconds=cfg.lookup_abandon_after_s)}).mappings()]  # fmt: skip
        for row in rows:
            self._settle_row(conn, None, budget.abandoned_lookup_settlement(row), now)
        return [row["units"]["lookup_id"] for row in rows]

    def _settle_row(self, conn: Connection, run_id, settlement, at) -> None:
        record_usage(
            conn, user_id=self.user_id, assistant="lucy", run_id=run_id,
            operation=settlement.operation, provider=settlement.provider,
            model=settlement.model, units=settlement.ledger_units(),
            estimated_usd=settlement.estimated_usd, safety_factor=settlement.safety_factor,
            cap_relevant_usd=settlement.cap_relevant_usd, at=at,
        )  # fmt: skip

    def _running_providers(self, conn: Connection) -> list:
        """Provider metadata of the authenticated owner's running rows (explicit owner
        predicate in addition to row-level security)."""
        return [p for (p,) in conn.execute(text(
            "SELECT provider FROM match_research.runs WHERE status = 'running' "
            "AND user_id = :u"), {"u": self.user_id})]  # fmt: skip

    def _reconcile(self, conn, now, cfg, reconcile) -> list[str]:
        # every running row of the owner (due or not) is classified before anything is
        # written: an unknown reservation refuses, and rolls back, whichever operation
        # triggered reconciliation (investigation, fact-check or maintenance)
        budget.open_reserved(self._running_providers(conn))
        ids = conn.execute(
            text("SELECT id FROM match_research.runs WHERE status = 'running' "
                 "AND user_id = :u AND requested_at <= :t ORDER BY requested_at"),
            {"u": self.user_id, "t": now - timedelta(seconds=cfg.abandon_after_s)},
        ).scalars().all()  # fmt: skip
        due = []
        for rid in ids:
            run = self._load(conn, str(rid), lock=True)
            if run.status != "running":
                continue
            # the run's sealed reservation (legacy rows: 0.60); an unknown reservation
            # raises before anything is written, rolling back the whole transaction
            due.append((run, budget.abandoned_settlement(run.provider)))
        done = []
        for run, settlement in due:
            self._finish(conn, reconcile(run, now=now))
            self._settle_row(conn, run.id, settlement, now)
            done.append(run.id)
        return done

    def _refuse_if_running(self, conn, reservation) -> None:
        """CP9.5-C2a final execution gate: under the budget lock, before reconciliation."""
        if not getattr(reservation, "refuse_if_running", False):
            return
        n = conn.execute(
            text("SELECT count(*) FROM match_research.runs WHERE status = 'running' "
                 "AND user_id = :u"), {"u": self.user_id},
        ).scalar_one()  # fmt: skip
        if n:
            raise budget.BudgetRefused(
                "running_research_present",
                "an unresolved running research row exists for this owner; it needs separate "
                "review (nothing is reconciled automatically on this path)",
            )

    def reserve_and_insert(self, run: Run, reservation, *, reconcile) -> None:
        self._owner(run.user_id)
        with self._tx() as conn:
            self._lock(conn)
            self._refuse_if_running(conn, reservation)
            self._reconcile(conn, reservation.now, reservation.config, reconcile)
            budget.check(self._budget_state(conn, reservation), reservation)
            self._insert(conn, run)

    def finish_with_settlement(self, run: Run, settlement, *, at) -> None:
        """Finalisation and its single settlement row, atomically and exactly once."""
        with self._tx() as conn:
            self._lock(conn)
            old = self._load(conn, run.id, lock=True)
            if old.status != "running":
                raise LifecycleError("run is already terminal; it cannot change")
            self._finish(conn, run)
            self._settle_row(conn, run.id, settlement, at)

    def reserve_lookup(self, lookup_id, reservation, *, user_id, assistant, reconcile) -> None:
        self._owner(user_id)
        with self._tx() as conn:
            self._lock(conn)
            used = conn.execute(
                text(
                    "SELECT 1 FROM match_research.usage_ledger WHERE user_id = :u "
                    "AND units->>'lookup_id' = :i"
                ),
                {"u": self.user_id, "i": lookup_id},  # owner filter: defence in depth over RLS
            ).first()
            if used:
                raise LifecycleError("fact-check identifier already used")
            self._reconcile(conn, reservation.now, reservation.config, reconcile)
            self._sweep_lookups(conn, reservation.now, reservation.config)
            budget.check(self._budget_state(conn, reservation), reservation)
            record_usage(
                conn, user_id=self.user_id, assistant=assistant, run_id=None,
                operation="lookup", provider=reservation.provider, model=reservation.model,
                units=budget.lookup_reservation_units(lookup_id, reservation),
                estimated_usd=reservation.estimated_usd,
                safety_factor=reservation.safety_factor,
                cap_relevant_usd=budget.lookup_reservation_cap(reservation),
                at=reservation.now,
            )  # fmt: skip

    def settle_lookup(self, lookup_id, settlement, *, user_id, assistant, at) -> bool:
        """At most one settlement per reserved fact-check (False when already settled)."""
        self._owner(user_id)
        with self._tx() as conn:
            self._lock(conn)
            rows = conn.execute(
                text("SELECT units FROM match_research.usage_ledger "
                     "WHERE user_id = :u AND units->>'lookup_id' = :i"),
                {"u": self.user_id, "i": lookup_id}).scalars().all()  # fmt: skip
            kinds = {u.get("kind") for u in rows}
            if "reservation" not in kinds:
                raise LifecycleError("no reservation for this fact-check")
            if "settlement" in kinds:
                return False
            res = next(u for u in rows if u.get("kind") == "reservation")
            budget.require_matching_charge_model(res, settlement)
            self._settle_row(conn, None, settlement, at)
            return True

    # ------------------------------------------------- CP9.8 Stage B voice usage
    def reserve_voice(self, voice_id, reservation, *, user_id, assistant) -> None:
        """One ``stt``/``tts`` reservation row under the owner's advisory lock, after the
        abandoned sweep and the full budget check (the one monthly ceiling)."""
        self._owner(user_id)
        if reservation.kind != budget.VOICE:
            raise LifecycleError("not a voice reservation")
        with self._tx() as conn:
            self._lock(conn)
            used = conn.execute(
                text("SELECT 1 FROM match_research.usage_ledger WHERE user_id = :u "
                     "AND units->>'lookup_id' = :i"),
                {"u": self.user_id, "i": voice_id}).first()  # fmt: skip
            if used:
                raise LifecycleError("voice reservation identifier already used")
            self._sweep_lookups(conn, reservation.now, reservation.config)
            budget.check(self._budget_state(conn, reservation), reservation)
            record_usage(
                conn, user_id=self.user_id, assistant=assistant, run_id=None,
                operation=reservation.voice_operation, provider=reservation.provider,
                model=reservation.model,
                units=budget.lookup_reservation_units(voice_id, reservation),
                estimated_usd=reservation.estimated_usd,
                safety_factor=reservation.safety_factor, cap_relevant_usd=Decimal(0),
                at=reservation.now,
            )  # fmt: skip

    def settle_voice(self, voice_id, settlement, *, user_id, assistant, at) -> bool:
        """At most one settlement per voice reservation (False when already settled)."""
        self._owner(user_id)
        with self._tx() as conn:
            self._lock(conn)
            rows = conn.execute(
                text("SELECT operation, units FROM match_research.usage_ledger "
                     "WHERE user_id = :u AND units->>'lookup_id' = :i"),
                {"u": self.user_id, "i": voice_id}).all()  # fmt: skip
            res = [(op, u) for op, u in rows if u.get("kind") == "reservation"]
            if not res or res[0][0] not in budget.VOICE_OPERATIONS:
                raise LifecycleError("no voice reservation for this identifier")
            if settlement.operation != res[0][0]:
                raise LifecycleError("a voice settlement must match its reservation")
            if any(u.get("kind") == "settlement" for _, u in rows):
                return False
            budget.require_matching_charge_model(res[0][1], settlement)
            self._settle_row(conn, None, settlement, at)
            return True

    def tts_rows_since(self, since, *, user_id) -> list[dict]:
        """CP9.8 K6: this owner's synthesis reservations made since ``since`` and their
        settlements (read only; one statement)."""
        self._owner(user_id)
        with self._tx() as conn:
            rows = conn.execute(text(
                "SELECT r.operation, r.units FROM match_research.usage_ledger r "
                "WHERE r.user_id = :u AND r.operation = 'tts' AND r.units->>'lookup_id' IN ("
                "SELECT x.units->>'lookup_id' FROM match_research.usage_ledger x "
                "WHERE x.user_id = :u AND x.operation = 'tts' "
                "AND x.units->>'kind' = 'reservation' AND x.at >= :t)"),
                {"u": self.user_id, "t": since}).mappings().all()  # fmt: skip
            return [dict(r) for r in rows]

    def reconcile_abandoned(self, now, config, *, user_id, reconcile) -> list[str]:
        self._owner(user_id)
        with self._tx() as conn:
            self._lock(conn)
            done = self._reconcile(conn, now, config, reconcile)
            self._sweep_lookups(conn, now, config)  # usage_v2 lookups (C3-M)
            return done

    def usage_summary(self, now, config, *, user_id) -> dict:
        self._owner(user_id)
        per = budget.periods(now, config.timezone)
        with self._tx() as conn:
            rows = [dict(r) for r in conn.execute(text(
                "SELECT * FROM match_research.usage_ledger WHERE user_id = :u AND at >= :a "
                "AND at < :b"), {"u": self.user_id, "a": per.month_start,
                                 "b": per.month_end}).mappings()]  # fmt: skip
            # CP9.6 month-boundary review: earlier-month usage_v2 reservations that are
            # still unsettled count as open now (cap-relevant 0, so the month total is
            # unchanged), matching the enforcement in ``_budget_state``
            rows += [dict(r) for r in conn.execute(text(
                "SELECT * FROM match_research.usage_ledger r WHERE r.user_id = :u AND "
                "r.at < :a AND r.operation IN ('lookup', 'stt', 'tts') AND "
                "r.units->>'kind' = 'reservation' "
                "AND r.units->>'charge_model' = 'usage_v2' AND NOT EXISTS (SELECT 1 FROM "
                "match_research.usage_ledger s WHERE s.user_id = :u AND s.units->>'kind' = "
                "'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id')"),
                {"u": self.user_id, "a": per.month_start}).mappings()]  # fmt: skip
            running = self._running_providers(conn)
        return summarise(rows, running, now, config)

    def researched_fixtures(self, user_id, assistant, since) -> dict[int, datetime]:
        """Fixtures with completed (succeeded, sealed) research since ``since``: fixture id
        -> latest completion. A light read for This Week's Matches (no records loaded)."""
        if str(user_id) != self.user_id:
            return {}
        with self._tx() as conn:
            rows = conn.execute(
                text("SELECT fixture_id, max(completed_at) FROM match_research.runs "
                     "WHERE user_id = :u AND assistant = :a AND status = 'succeeded' AND "
                     "record_hash IS NOT NULL AND completed_at >= :s GROUP BY fixture_id"),
                {"u": self.user_id, "a": assistant, "s": since},
            ).all()  # fmt: skip
        return {int(f): at for f, at in rows}

    def runs_for_fixture(self, user_id, assistant, fixture_id) -> list[Run]:
        if str(user_id) != self.user_id:
            return []
        with self._tx() as conn:
            ids = conn.execute(
                text("SELECT id FROM match_research.runs WHERE user_id = :u AND assistant = :a "
                     "AND fixture_id = :f ORDER BY created_at"),
                {"u": self.user_id, "a": assistant, "f": fixture_id},
            ).scalars().all()  # fmt: skip
            return [self._load(conn, str(i)) for i in ids]

    # ------------------------------------------------------------------ internals
    def _finish(self, conn: Connection, run: Run) -> None:
        if run.status not in TERMINAL or run.outcome is None:
            raise LifecycleError("invalid terminal transition")
        res = conn.execute(
            text(
                "UPDATE match_research.runs SET status = :s, outcome_kind = :k, "
                "record = CAST(:record AS jsonb), record_hash = :h, completed_at = :c "
                "WHERE id = :id AND status = 'running'"
            ),
            {
                "s": run.status,
                "k": run.outcome.kind,
                "record": json.dumps(run.record, sort_keys=True),
                "h": run.record_hash,
                "c": run.completed_at,
                "id": run.id,
            },
        )
        if res.rowcount != 1:
            raise LifecycleError("run is already terminal; it cannot change")

    def _load(self, conn: Connection, run_id: str, *, lock: bool = False) -> Run:
        try:
            UUID(str(run_id))
        except ValueError as exc:
            raise LifecycleError(f"unknown run {run_id}") from exc
        row = (
            conn.execute(
                text(
                    "SELECT * FROM match_research.runs WHERE id = :id AND user_id = :u"
                    + (" FOR UPDATE" if lock else "")
                ),
                {"id": run_id, "u": self.user_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:  # absent, or another user's (row-level security)
            raise LifecycleError(f"unknown run {run_id}")
        inp = row["research_input"]
        fx = inp.get("fixture", {})
        ctx = ResearchContext(
            row["fixture_id"],
            fx.get("home_team", ""),
            fx.get("away_team", ""),
            row["kickoff_at"],
            row["as_of"],
            _baseline(row["baseline"]),
        )
        record = row["record"]
        outcome = None
        if record is not None:
            proposal = parse_proposal(record["proposal"]) if record.get("proposal") else None
            outcome = Outcome(record["outcome_kind"], proposal=proposal)
        revs = conn.execute(
            text("SELECT * FROM match_research.revisions WHERE run_id = :id ORDER BY seq"),
            {"id": run_id},
        ).mappings()
        revisions = [
            Revision(
                str(r["run_id"]),
                r["seq"],
                r["content"],
                parse_proposal(r["content"]["proposal"]),
                r["previous_hash"],
                r["revision_hash"],
                r["decision"],
                str(r["decided_by"]) if r["decided_by"] else None,
                r["decided_at"],
            )
            for r in revs
        ]
        return Run(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            assistant=row["assistant"],
            origin=row["origin"],
            context=ctx,
            research_input=inp,
            input_fingerprint=row["input_fingerprint"],
            methodology_version=row["methodology_version"],
            provider=row["provider"],
            requested_at=row["requested_at"],
            status=row["status"],
            outcome=outcome,
            record=record,
            record_hash=row["record_hash"],
            completed_at=row["completed_at"],
            revealed_at=row["revealed_at"],
            revisions=revisions,
        )


def _policy_version() -> str:
    from diski9.match_research import policy

    return policy.POLICY_VERSION


# CP9.8 Stage B: the owner's unsettled voice reservations (``stt``/``tts``), any age
_OPEN_VOICE = (
    "SELECT {sel} FROM match_research.usage_ledger r WHERE r.user_id = :u AND "
    "r.operation IN ('stt', 'tts') AND r.units->>'kind' = 'reservation' AND NOT EXISTS "
    "(SELECT 1 FROM match_research.usage_ledger s WHERE s.user_id = :u AND "
    "s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id')"
)


def record_usage(
    conn: Connection,
    *,
    user_id,
    assistant: str,
    run_id: str | None,
    operation: str,
    provider: str,
    model: str,
    units: dict,
    estimated_usd: Decimal,
    safety_factor: Decimal,
    cap_relevant_usd: Decimal,
    basis: str = "estimated",
    at: datetime | None = None,
) -> None:
    """Insert one usage row (counts and estimated cost only; insert-only table).
    ``at`` is the application clock (CP9.5-B: budget periods); default the database's."""
    conn.execute(
        text(
            "INSERT INTO match_research.usage_ledger (user_id, assistant, run_id, operation, "
            "provider, model, units, estimated_usd, safety_factor, cap_relevant_usd, basis, at) "
            "VALUES (:u, :a, :r, :op, :p, :m, CAST(:units AS jsonb), :e, :sf, :c, :b, "
            "coalesce(CAST(:at AS timestamptz), now()))"
        ),
        {
            "u": str(user_id),
            "a": assistant,
            "r": run_id,
            "op": operation,
            "p": provider,
            "m": model,
            "units": json.dumps(units, sort_keys=True),
            "e": estimated_usd,
            "sf": safety_factor,
            "c": cap_relevant_usd,
            "b": basis,
            "at": at,
        },
    )


def purge_expired(conn: Connection, *, execute: bool = False) -> dict:
    """Run the restricted purge function (maintenance access only). Dry run unless
    ``execute``; returns the counts eligible (and deleted when executed)."""
    row = (
        conn.execute(text("SELECT * FROM match_research.purge_expired(:x)"), {"x": execute})
        .mappings()
        .one()
    )
    return dict(row)
