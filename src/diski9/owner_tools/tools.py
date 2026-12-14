"""Read-only owner, Weekly Challenge, portfolio and Your View tools (Phase 9 CP9.4-C).

Typed, bounded, personality-neutral tools for the trusted principal's **own** data:
``challenge_overview``, ``edition_fixtures``, ``my_selections``,
``my_portfolio_review``, ``my_your_view`` and ``compare_with_research`` (CP9.4-C), and
``research_summary`` (CP9.5-F2: the read-only ``research.summary/1`` of a sealed run) and
``portfolio_snapshot`` (CP9.7 Stage 3a: one coherent read-only portfolio snapshot).
They return the CP9.4-A :class:`~diski9.football_tools.envelope.ToolResult` envelope.

Security (D-C1-D-C3, CP9.4-B ``ExecutionContext``):

* The trusted execution context is fixed at construction: ``conversation`` and
  ``post_seal_workflow`` only; ``original_research`` (or anything else) cannot
  construct the tools, whatever the fixture, edition, run or reveal history.
* The principal is the server-authenticated :class:`Principal`; it must hold the
  ``lucy.research`` feature and the ``PERSIST_OWN_ANALYSIS`` capability (checked at
  construction and again on every call). No method accepts a user identity, a context,
  SQL, or a row identifier of private data: every private read is derived from the
  principal's own entry, draft, view or research rows.
* App-table RLS is permissive for ``diski9_app`` (D-C2), so owner isolation is the
  service layer's: the existing owner-filtered services, plus the narrow adapters in
  :mod:`.adapters` that enforce the same ownership rules. Research runs are read through
  the CP9.2 repository, whose RLS is per user.
* **Database-level read-only:** the engine is bound to ``postgresql_readonly``, so
  psycopg opens every transaction on every connection these tools use - their own
  queries, the reused services and the research repository - as ``READ ONLY``; any
  write is refused by PostgreSQL. No owner tool writes ``revealed_at`` (the CP9.4-B
  market-comparison workflow stays separate) and no tool triggers a market comparison.
* No API-Football client, ingestion or provider call: ``httpx`` is loaded only through
  the existing Supabase Auth backend dependency, never used here.
"""

from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.exc import NoResultFound

from diski9 import matchup
from diski9.backend.auth.permissions import (
    AuthorizationError,
    Capability,
    Principal,
    authorize,
    require_feature,
)
from diski9.backend.db import db_now, read_only, read_only_snapshot
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import drafts as drafts_svc
from diski9.backend.services import entries as entries_svc
from diski9.backend.services import review as review_svc
from diski9.backend.services import rolling, snapshots
from diski9.backend.services import rounds as rounds_svc
from diski9.backend.services import your_view as yv
from diski9.backend.services.common import NotFound, SnapshotIntegrityError, ValidationFailed
from diski9.challenge.config import get_config
from diski9.football_tools import envelope as env
from diski9.football_tools import ratings_tool
from diski9.football_tools.analytics import ExecutionContext, ResearchAnalytics
from diski9.football_tools.research_input import research_context
from diski9.match_research.lifecycle import LifecycleError, ResearchService
from diski9.screener import goal_model as gm

from . import adapters, portfolio
from .compare import compare, owner_adjustments, research_adjustments

FEATURE = "lucy.research"
PERMITTED_CONTEXTS = ("conversation", "post_seal_workflow")
OPERATIONS = (
    "challenge_overview",
    "edition_fixtures",
    "my_selections",
    "my_portfolio_review",
    "portfolio_snapshot",
    "portfolio_what_if",
    "my_your_view",
    "compare_with_research",
    "research_summary",
)
EDITION_KEYWORDS = ("original", "latest")
EDITION_BASES = ("submission", "latest", "original")
MAX_FIXTURES = 60
MAX_EVENTS = 20
MAX_EDITION_NUMBER = 1000
_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")

FROZEN_PRICE_NOTE = (
    "Frozen edition reference prices: the consensus recorded when this edition was "
    "published. They are not current prices and not a currently actionable opportunity."
)
DESCRIPTIVE_STAMP_NOTE = (
    "Constructed for description only with the current Goal Model version; it is not the "
    "research run's recorded identity (the sealed State A baseline records no Goal Model "
    "version) and is never used to establish baseline identity."
)
RECORDED_NOTE = "Recorded at submission and never recalculated with current odds or newer views."
DERIVED_GOALS_NOTE = (
    "Saved goals are derived from the stored relative adjustments and their original "
    "baseline stamp (the Match Lab arithmetic); they are not stored as absolute values."
)
STATUS_NOTES = {
    yv.ACTIVE: "Active: saved against the current baseline of this context.",
    yv.PRESERVED: "Preserved: kept exactly as saved against its original baseline; the "
    "baseline has since moved and nothing was rebased. Its adjustments are relative to that "
    "original baseline: a later move in the baseline is a market or model change, not part "
    "of the owner's judgement.",
    yv.INCOMPATIBLE: "Incompatible: stored against a baseline that cannot be used in this "
    "context; its numbers are withheld and it is not active.",
    yv.NONE: "No saved adjustments in this context.",
}
EDITION_CONTEXT = {
    "original": "original_published_edition",
    "latest": "latest_edition",
    "requested": "requested_edition",
    "submission": "submission_frozen_edition",
}


class OwnerToolsRefused(PermissionError):
    """The owner tools cannot be constructed for this context or principal."""


# CP9.7 Stage 4D (R-4C-1): single-selection value. A quoted price at least this far from
# the round's reference price (relative odds) is flagged for a constructive query.
QUOTE_MATERIAL = 0.15
PRICE_NOTE = ("Reference odds are this round's current edition price (frozen for the round), "
              "not a live bookmaker price.")  # fmt: skip
PRICE_NOTE_DEV = ("Reference odds are this development round's synthetic edition price, for "
                  "evaluation only: not a real or live bookmaker price.")  # fmt: skip
VALUE_NOTE = (
    "Estimated EV = probability x odds - 1 per perspective, at full precision; use "
    "the *_ev_dir classifications to describe value. Fair odds = 1 / probability."
)


def _bad(reason: str, message: str) -> env.ToolResult:
    return env.fail(env.REFUSED, reason, message)


def _edition_ref(e: dict, context: str, latest: int) -> dict:
    return {
        "edition": e["edition"],
        "snapshot_id": e["snapshot_id"],
        "as_of": e["as_of"],
        "fingerprint": e["fingerprint"],
        "context": context,
        "is_original": e["edition"] == 1,
        "is_latest": e["edition"] == latest,
        "latest_edition": latest,
    }


def _round_info(rv) -> dict:
    return {
        "code": rv.code,
        "status": rv.status,
        "development": rv.is_development,
        "rolling_entry": rolling.is_rolling(rv.rules_version),
        "window_start_at": rv.window_start_at,
        "window_end_at": rv.window_end_at,
        "published_at": rv.published_at,
        "deadline_at": rv.deadline_at,
        "settle_cutoff_at": rv.settle_cutoff_at,
        "versions": {
            "config": rv.config_version,
            "rules": rv.rules_version,
            "scoring": rv.scoring_version,
            "model": rv.model_version,
        },
    }


def _stamp_info(stamp: str | None) -> dict | None:
    p = yv.parse_stamp(stamp)
    if p is None:
        return None
    # P8-IDENT: the methodology without the matchup marker; the marker reported apart
    return {"stamp": stamp, "method": p.base_method, "matchup_marker": p.marker,
            "source": p.source, "home": p.home, "away": p.away}  # fmt: skip


MATCHUP_RELATION_NOTE = (
    "Matchup identity and numbers are separate: equal estimated goals never show that two "
    "baselines belong to the same pairing of teams, and a different matchup period is "
    "never compared as the same baseline."
)


def research_identity(b) -> dict:
    """CP9.5-D: what a research baseline records about its matchup and, in State B, its
    freshness - read-only. A run sealed before CP9.5-D recorded no matchup; that is
    reported as unverified, never reconstructed."""
    if b.matchup is None:
        return {"stamp_contract": b.stamp_contract, "matchup_identity": "unverified_legacy",
                "matchup": None}  # fmt: skip
    m = b.matchup
    out = {
        "stamp_contract": b.stamp_contract,
        "matchup_identity": "verified",
        "matchup": {"marker": m.marker, "period_start": m.since, "history": m.cause or "complete"},
    }
    if b.state == "B":
        out |= {
            "freshness": b.freshness,
            "snapshot_at": b.snapshot_at,
            "fixture_changed": bool(b.fixture_changed),
            "change_recorded_at": b.change_recorded_at,
            "baseline_prices_currently_actionable": b.current_market_actionable,
        }  # fmt: skip
    return out


def matchup_relation(b, other_stamp: str | None) -> dict:
    """Whether a research baseline and another context's stamp (live Your View context
    or frozen edition) belong to the same matchup period: by the shared marker rule,
    never by numbers. Legacy research cannot establish it."""
    if b is None:
        return {"relation": "unavailable", "note": MATCHUP_RELATION_NOTE}
    if b.matchup is None:
        rel = "unverifiable_legacy_research"
    elif other_stamp is None:
        rel = "no_other_baseline"
    else:
        rel = ("same_matchup_period" if matchup.compatible(b.stamp, other_stamp)
               else "different_matchup_period")  # fmt: skip
    return {
        "relation": rel,
        "research_marker": b.matchup_marker,
        "other_marker": matchup.stamp_marker(other_stamp),
        "note": MATCHUP_RELATION_NOTE,
    }


def view_dict(view) -> dict:
    """A Your View for the model: status, stored and current baseline identity, the
    stored relative adjustments (only when the service returns them) and the derived
    absolute goals."""
    usable = view.state is not None and view.status in (yv.ACTIVE, yv.PRESERVED)
    return {
        "fixture_id": view.fixture_id,
        "status": view.status,
        "origin": view.origin,
        "version": view.version,
        "saved_at": view.updated_at,
        "stored_baseline": _stamp_info(view.stored_context),
        "current_baseline_stamp": view.current_context,
        "baseline_matches_current": (
            None if view.stored_context is None else view.stored_context == view.current_context
        ),
        "adjustments": owner_adjustments(view.state) if usable else None,
        "saved_goals": (
            {**view.saved_goals, "derived": True, "persisted": False}
            if usable and view.saved_goals
            else None
        ),
        "status_note": STATUS_NOTES.get(view.status),
    }


def owner_for_compare(view) -> dict | None:
    """The owner's view in :func:`compare`'s shape, or None when it has no usable
    adjustments (none, incompatible). Preserved views stay on their own baseline."""
    if view is None or view.state is None or view.status not in (yv.ACTIVE, yv.PRESERVED):
        return None
    stamp = yv.parse_stamp(view.stored_context)
    if stamp is None or not view.saved_goals:
        return None
    return {
        "status": view.status,
        "stamp": view.stored_context,
        "baseline": {"home": stamp.home, "away": stamp.away},
        "saved_goals": view.saved_goals,
        "adjustments": owner_adjustments(view.state),
    }


class OwnerTools:
    """The trusted principal's read-only owner tools.

    ``engine`` is the competition database engine (bound here to read-only);
    ``store`` the read-only football store (needed only for live Your View stamps and
    research comparisons); ``include_development`` the deployment's development-round
    visibility (server configuration, as ``app.challenge.persist.Backend``);
    ``research_db_role`` the runtime role for the research repository on an owner
    connection (tests and maintenance; deployments log in as the role)."""

    def __init__(
        self,
        engine: Engine,
        principal: Principal,
        *,
        context: ExecutionContext,
        store=None,
        include_development: bool = False,
        research_db_role: str | None = None,
    ):
        if not isinstance(context, ExecutionContext):
            raise OwnerToolsRefused("a trusted ExecutionContext is required")
        if context.kind not in PERMITTED_CONTEXTS:
            raise OwnerToolsRefused("owner tools are not available in this execution context")
        if not isinstance(principal, Principal):
            raise OwnerToolsRefused("a server-authenticated principal is required")
        try:
            self._entitled(principal)
        except AuthorizationError as exc:
            raise OwnerToolsRefused(f"not entitled to owner tools ({exc})") from None
        for name, value in (
            ("_context", context),
            ("_principal", principal),
            ("_engine", engine.execution_options(postgresql_readonly=True)),
            ("_store", store),
            ("_include_development", bool(include_development)),
            ("_research_db_role", research_db_role),
        ):
            object.__setattr__(self, name, value)

    def __setattr__(self, name, value):
        raise AttributeError("owner tools are fixed at construction")

    @property
    def context(self) -> ExecutionContext:
        return self._context

    @staticmethod
    def _entitled(principal: Principal) -> None:
        require_feature(principal, FEATURE)
        authorize(principal, Capability.PERSIST_OWN_ANALYSIS)

    def _check(self) -> env.ToolResult | None:
        """Re-checked on every call: context and entitlement."""
        ctx = self.__dict__.get("_context")
        if not isinstance(ctx, ExecutionContext) or ctx.kind not in PERMITTED_CONTEXTS:
            return _bad(
                "context_not_permitted",
                "This operation is not available in the current execution context.",
            )
        try:
            self._entitled(self._principal)
        except AuthorizationError:
            return _bad("not_entitled", "This account is not entitled to these tools.")
        return None

    # ------------------------------------------------------------ parameters
    @staticmethod
    def _code(code) -> str | None:
        if code is None:
            return None
        if not isinstance(code, str) or not _CODE_RE.match(code):
            raise ValueError("round_code")
        return code

    @staticmethod
    def _fixture_id(fid) -> int:
        if isinstance(fid, bool) or not isinstance(fid, int) or not 0 < fid < 2**63:
            raise ValueError("fixture_id")
        return fid

    # ------------------------------------------------------------ rounds and editions
    def _round(self, code):
        """(RoundView, None) or (None, error)."""
        if code is None:
            rv = rounds_svc.current_round(
                self._engine, include_development=self._include_development
            )
            if rv is None or rv.status == "draft":
                return None, env.fail(env.UNAVAILABLE, "no_current_round",
                                      "There is no current Weekly Challenge round.")  # fmt: skip
            return rv, None
        with read_only(self._engine) as conn:
            row = adapters.round_by_code(conn, code,
                                         include_development=self._include_development)  # fmt: skip
        if row is None:
            return None, env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        return rounds_svc.get_round(self._engine, row.id), None

    def _editions(self, round_id):
        with read_only(self._engine) as conn:
            return adapters.editions(conn, round_id)

    @staticmethod
    def _pick(eds: list[dict], number: int):
        return next((e for e in eds if e["edition"] == number), None)

    def _snapshot(self, round_id, snapshot_id):
        with read_only(self._engine) as conn:
            return snapshots.CACHE.by_id(conn, round_id, snapshot_id)

    @staticmethod
    def _frozen_baseline(snap, fixture_id: int, model_version: str) -> dict:
        """The edition's frozen starting point for a fixture (State A Goal Model, State B
        frozen market-implied fit, or none), with its Your View stamp."""
        stamp = yv.frozen_context(snap, fixture_id, model_version or "")
        p = yv.parse_stamp(stamp)
        return {
            "stamp": stamp,
            "source": p.source if p else "none",
            "starting": {"home": p.home, "away": p.away} if p else None,
        }

    # ============================================================ challenge_overview
    def challenge_overview(self, round_code: str | None = None) -> env.ToolResult:
        """The round (current by default), its editions and the owner's draft and entry
        state."""
        refused = self._check()
        if refused:
            return refused
        try:
            code = self._code(round_code)
        except ValueError:
            return _bad("invalid_request", "round_code must be a round code.")
        try:
            rv, err = self._round(code)
            if err:
                return err
            eds, truncated = self._editions(rv.id)
            draft = drafts_svc.get_draft(self._engine, self._principal, rv.id)
            entry = entries_svc.get_entry(self._engine, self._principal, rv.id)
            with read_only(self._engine) as conn:
                sub = adapters.current_submission(conn, self._principal.user_id, rv.id)
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        latest = eds[-1]["edition"] if eds else None
        data = {
            "round": _round_info(rv),
            "editions": {
                "count": latest,
                "original": _edition_ref(eds[0], EDITION_CONTEXT["original"], latest)
                if eds
                else None,
                "latest": _edition_ref(eds[-1], EDITION_CONTEXT["latest"], latest) if eds else None,
            },
            "draft": {
                "context": "draft_context",
                "saved": draft.version > 0,
                "selections": len(draft.selections),
                "version": draft.version,
                "saved_at": draft.updated_at,
                "editable": draft.editable,
            },
            "entry": {
                "state": entry.state,
                "active": entry.active,
                "locked": entry.locked,
                "submission": (
                    {
                        "version": sub["version"],
                        "submitted_at": sub["submitted_at"],
                        "edition": sub["edition"],
                        "newer_edition_available": latest is not None and latest > sub["edition"],
                    }
                    if sub and entry.active
                    else None
                ),  # fmt: skip
            },
        }
        notes = []
        if entry.state == "withdrawn":
            notes.append("The entry is withdrawn: there is no active confirmed submission.")
        if truncated:
            notes.append("Edition list truncated.")
        return env.ok(
            data,
            notes=tuple(notes),
            provenance={"round_id": str(rv.id), "edition_list_truncated": truncated},
        )

    # ============================================================ edition_fixtures
    def edition_fixtures(self, round_code: str | None = None, edition=None,
                         fixture_id: int | None = None) -> env.ToolResult:  # fmt: skip
        """A published edition's frozen fixtures, starting goals and reference prices.

        ``edition``: None (default) resolves to the **latest** edition - the one the
        builder, review and confirmation use now (edition 1 for a round with a single
        edition); ``"original"`` is edition 1; ``"latest"``; or an edition number. The
        resolved edition identity is always returned."""
        refused = self._check()
        if refused:
            return refused
        try:
            code = self._code(round_code)
            fid = None if fixture_id is None else self._fixture_id(fixture_id)
            if edition is not None and edition not in EDITION_KEYWORDS and (
                isinstance(edition, bool) or not isinstance(edition, int)
                or not 1 <= edition <= MAX_EDITION_NUMBER
            ):  # fmt: skip
                raise ValueError("edition")
        except ValueError as exc:
            return _bad("invalid_request", f"Invalid {exc}.")
        try:
            rv, err = self._round(code)
            if err:
                return err
            eds, _ = self._editions(rv.id)
            if not eds:
                return env.fail(env.UNAVAILABLE, "no_edition", "This round has no edition.")
            latest = eds[-1]["edition"]
            if edition is None or edition == "latest":
                e, kind = eds[-1], "latest"
            elif edition == "original":
                e, kind = eds[0], "original"
            else:
                e, kind = self._pick(eds, edition), "requested"
                if e is None:
                    return env.fail(env.NOT_FOUND, "edition_not_found",
                                    "This round has no such edition.")  # fmt: skip
            snap = self._snapshot(rv.id, e["snapshot_id"])
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        except SnapshotIntegrityError:
            return env.fail(env.UNAVAILABLE, "edition_integrity",
                            "The stored edition does not verify; nothing is returned.")  # fmt: skip
        fixtures = [f for f in snap.fixtures if fid is None or int(f.fixture_id) == fid]
        if fid is not None and not fixtures:
            return env.fail(env.NOT_FOUND, "fixture_not_in_edition",
                            "That match is not part of this edition.")  # fmt: skip
        truncated = len(fixtures) > MAX_FIXTURES
        rows = []
        for f in fixtures[:MAX_FIXTURES]:
            offers = [
                {
                    "market": str(o.market),
                    "outcome": str(o.outcome),
                    "frozen_reference_odds": str(o.reference_odds),
                    "market_probability": o.market_probability,
                    "model_probability": o.model_probability,
                    "bookmaker_groups": o.bookmaker_groups,
                    "latest_observation_at": o.latest_observation_at,
                    "oldest_observation_at": o.oldest_observation_at,
                    "provider_updated_at": o.provider_updated_at,
                    "price_label": "frozen_edition_reference_price",
                }
                for o in snap.outcomes
                if o.fixture_id == f.fixture_id
            ]
            rows.append({
                "fixture_id": f.fixture_id,
                "competition": f.league,
                "home_team": f.home,
                "away_team": f.away,
                "kickoff_at_publish": f.kickoff,
                "frozen_baseline": self._frozen_baseline(snap, f.fixture_id, rv.model_version),
                "offers": offers,
            })  # fmt: skip
        ref = _edition_ref(e, EDITION_CONTEXT[kind], latest)
        ref["requested"] = edition
        data = {"round": _round_info(rv), "edition": ref, "fixtures": rows,
                "fixture_count": len(fixtures), "truncated": truncated}  # fmt: skip
        notes = [FROZEN_PRICE_NOTE]
        if edition is None:
            notes.append("No edition requested: the latest edition was used.")
        if truncated:
            notes.append(f"Only the first {MAX_FIXTURES} fixtures are listed.")
        return env.ok(data, notes=tuple(notes), provenance={"round_id": str(rv.id)})

    # ============================================================ my_selections
    def my_selections(self, round_code: str | None = None) -> env.ToolResult:
        """The owner's draft (draft context) and current confirmed submission (frozen at
        its own edition, with any recorded Your View provenance)."""
        refused = self._check()
        if refused:
            return refused
        try:
            code = self._code(round_code)
        except ValueError:
            return _bad("invalid_request", "round_code must be a round code.")
        try:
            rv, err = self._round(code)
            if err:
                return err
            eds, _ = self._editions(rv.id)
            draft = drafts_svc.get_draft(self._engine, self._principal, rv.id)
            entry = entries_svc.get_entry(self._engine, self._principal, rv.id)
            with read_only(self._engine) as conn:
                sub = adapters.current_submission(conn, self._principal.user_id, rv.id)
                views = adapters.submission_views(conn, self._principal.user_id, rv.id)
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        latest = eds[-1]["edition"] if eds else None
        saved_against = next(
            (e["edition"] for e in eds if e["fingerprint"] == draft.snapshot_fingerprint), None
        )
        draft_data = {
            "context": "draft_context",
            "selections": [
                {
                    "position": i,
                    "fixture_id": s.get("fixture_id"),
                    "market": s.get("market"),
                    "outcome": s.get("outcome"),
                }
                for i, s in enumerate(draft.selections)
            ],  # fmt: skip
            "version": draft.version,
            "saved_at": draft.updated_at,
            "editable": draft.editable,
            "saved_against_edition": saved_against,
            "reviewed_against": "latest_edition",
        }
        submission = None
        rolling_round = rolling.is_rolling(rv.rules_version)
        if entry.active and sub is not None and entry.current is not None:
            positions = []
            for i, s in enumerate(entry.current.selections):
                rec = views.get(i)
                if rec is not None:
                    recorded = {"recorded": True, **rec}
                else:
                    recorded = {
                        "recorded": False,
                        "reason": "not_recorded" if rolling_round else "not_recorded_by_rules",
                    }
                positions.append({
                    "position": i,
                    "fixture_id": s["fixture_id"],
                    "market": s["market"],
                    "outcome": s["outcome"],
                    "bucket": s["bucket"],
                    "frozen_reference_odds": s["consensus_odds"],
                    "market_probability": s["market_prob"],
                    "model_probability": s["model_prob"],
                    "view_at_submission": recorded,
                })  # fmt: skip
            sub_edition = self._pick(eds, sub["edition"]) or {
                "edition": sub["edition"],
                "snapshot_id": sub["snapshot_id"],
                "as_of": sub["edition_as_of"],
                "fingerprint": sub["edition_fingerprint"],
            }
            submission = {
                "context": "submission_frozen_edition",
                "version": sub["version"],
                "submitted_at": sub["submitted_at"],
                "edition": _edition_ref(sub_edition, EDITION_CONTEXT["submission"], latest),
                "newer_edition_available": latest is not None and latest > sub["edition"],
                "locked": entry.locked,
                "locked_submission_is_current": (
                    None
                    if sub["locked_submission_id"] is None
                    else sub["locked_submission_id"] == sub["id"]
                ),
                "selections": positions,
            }
        history = list(entry.history)
        data = {
            "round": _round_info(rv),
            "draft": draft_data,
            "entry": {
                "state": entry.state,
                "active": entry.active,
                "locked": entry.locked,
                "history": [
                    {"kind": h.kind, "at": h.at, "submission_version": h.submission_version}
                    for h in history[-MAX_EVENTS:]
                ],  # fmt: skip
                "history_truncated": len(history) > MAX_EVENTS,
            },
            "submission": submission,
        }
        notes = [FROZEN_PRICE_NOTE]
        if entry.state == "withdrawn":
            notes.append("The entry is withdrawn: there is no active confirmed submission.")
        if submission and submission["newer_edition_available"]:
            notes.append("The submission keeps the edition it was made on; a newer edition "
                         "exists and is not substituted.")  # fmt: skip
        if submission and any(not p["view_at_submission"]["recorded"]
                              for p in submission["selections"]):  # fmt: skip
            notes.append("Where no Your View was recorded at submission, none is shown; it "
                         "is never reconstructed from current views.")  # fmt: skip
        return env.ok(data, notes=tuple(notes), provenance={"round_id": str(rv.id)})

    # ============================================================ my_portfolio_review
    def my_portfolio_review(self, round_code: str | None = None) -> env.ToolResult:
        """The existing review of the owner's draft (against the latest edition) and the
        analytics recorded with the current confirmed submission. No recalculation."""
        refused = self._check()
        if refused:
            return refused
        try:
            code = self._code(round_code)
        except ValueError:
            return _bad("invalid_request", "round_code must be a round code.")
        try:
            rv, err = self._round(code)
            if err:
                return err
            eds, _ = self._editions(rv.id)
            draft = drafts_svc.get_draft(self._engine, self._principal, rv.id)
            entry = entries_svc.get_entry(self._engine, self._principal, rv.id)
            review = None
            if draft.selections:
                review = review_svc.review_portfolio(self._engine, self._principal, rv.id)
            with read_only(self._engine) as conn:
                sub = adapters.current_submission(conn, self._principal.user_id, rv.id)
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        except SnapshotIntegrityError:
            return env.fail(env.UNAVAILABLE, "edition_integrity",
                            "The stored edition does not verify; nothing is returned.")  # fmt: skip
        latest = eds[-1]["edition"] if eds else None
        draft_review = None
        if review is not None:
            ed = self._pick(eds, review.edition) or {"edition": review.edition,
                "snapshot_id": review.snapshot_id, "as_of": None, "fingerprint": None}  # fmt: skip
            draft_review = {
                "context": "draft_review",
                "edition": _edition_ref(ed, EDITION_CONTEXT["latest"], latest),
                "editable": draft.editable,
                "items": list(review.items),
                "problems": list(review.problems),
                "ready": review.ready,
                "fingerprint": review.fingerprint,
            }
        recorded = None
        if entry.active and sub is not None:
            recorded = {
                "context": "submission_frozen_edition",
                "label": "recorded_at_submission",
                "edition": sub["edition"],
                "newer_edition_available": latest is not None and latest > sub["edition"],
                "submission_version": sub["version"],
                "submitted_at": sub["submitted_at"],
                "p_recover_market": sub["p_recover_market"],
                "p_recover_model": sub["p_recover_model"],
                "expected_gross_market": sub["expected_gross_market"],
                "expected_gross_model": sub["expected_gross_model"],
                "max_gross": str(sub["max_gross"]),
                "inputs_hash": sub["inputs_hash"],
                "versions": {
                    "config": sub["config_version"],
                    "calculation": sub["calc_version"],
                    "model": sub["model_version"],
                    "rules": sub["rules_version"],
                },  # fmt: skip
            }
        data = {"round": _round_info(rv), "draft_review": draft_review,
                "entry_state": entry.state, "recorded_submission": recorded}  # fmt: skip
        notes = [RECORDED_NOTE]
        if draft_review is None:
            notes.append("No saved draft selections to review.")
        if entry.state == "withdrawn":
            notes.append("The entry is withdrawn: there is no active confirmed submission.")
        return env.ok(data, notes=tuple(notes), provenance={"round_id": str(rv.id)})

    # ============================================================ portfolio_snapshot
    def portfolio_snapshot(self, round_code: str | None = None) -> env.ToolResult:
        """CP9.7 Stage 3a: one coherent, read-only snapshot of the owner's saved draft
        (against the current edition) and current confirmed submission (frozen), with the
        existing engine's analytics per probability perspective, stable per-position rows
        and per-selection research coverage. Nothing is written, no research or provider
        is started, and no approval token is minted."""
        refused = self._check()
        if refused:
            return refused
        st = self._portfolio_state(round_code)
        if isinstance(st, env.ToolResult):
            return st
        data, notes = st["data"], st["notes"]
        return env.ok(data, notes=tuple(notes), provenance={"round_id": st["round_id"]})

    def portfolio_what_if(
        self,
        round_code: str | None,
        *,
        portfolio_kind: str,
        basis: str,
        replacements,
        based_on: str | None = None,
    ) -> env.ToolResult:
        """CP9.7 Stage 3b: one temporary, read-only hypothetical comparison. The saved
        draft (current edition) or the confirmed submission (its own frozen edition) is
        read in the same coherent snapshot as :meth:`portfolio_snapshot` (same
        fingerprint); at most two explicitly named replacements are applied together to an
        in-memory copy, validated with the existing eligibility and portfolio rules, and
        both portfolios are evaluated by the existing engine on the same basis. Nothing is
        written or saved, no research or provider is started, and no approval token is
        minted. ``replacements``: ``[(position, fixture_id, market, outcome), ...]``."""
        from . import what_if

        refused = self._check()
        if refused:
            return refused
        if portfolio_kind not in what_if.KINDS or basis not in what_if.BASES:
            return _bad("invalid_request", "portfolio must be draft or submission; basis "
                        "market, model or your_view.")  # fmt: skip
        items = [list(r) if isinstance(r, (list, tuple)) else r for r in (replacements or ())]
        named = self._resolve_names(round_code, portfolio_kind, items)
        if named is not None:
            return named
        # CP9.7 Stage 4D: a replaced selection named by its identity (the snapshot row's
        # key) is located in the compared portfolio below; its own match needs no lookup
        keyed = [it for it in items if isinstance(it, list) and len(it) == 4
                 and isinstance(it[0], str)]  # fmt: skip
        keys_named = [it[0] for it in keyed]
        for it in keyed:
            fid = _key_fixture(it[0])
            if fid is None:
                return _bad("invalid_request", "the replaced selection is the key of a "
                            "portfolio_snapshot row (fixture|market|outcome).")  # fmt: skip
            if it[1] is None:
                it[1] = fid
        same = [it for it in items if isinstance(it, list) and len(it) == 4 and it[1] is None]
        pinned = {}
        if same:
            # CP9.7 Stage 4C (R-4C-5): a different pick on the replaced selection's own
            # match. Its fixture comes from the saved portfolio itself (no lookup), and is
            # checked again in the comparison's own snapshot below.
            first = self._portfolio_state(round_code, coverage=False)
            if isinstance(first, env.ToolResult):
                return first
            pinned = _row_fixtures(first, portfolio_kind)
            for it in same:
                fid = pinned.get(it[0]) if isinstance(it[0], int) else None
                if fid is None:
                    return _bad("invalid_request", "no saved selection at that position.")
                it[1] = fid
        if keyed:
            alt = {it[1] for it in items if isinstance(it, list) and len(it) == 4
                   and type(it[1]) is int and it[1] > 0}  # fmt: skip
            st = self._portfolio_state(round_code, alt_fids=alt, coverage=False)
            if isinstance(st, env.ToolResult):
                return st
            where = _row_keys(st, portfolio_kind)
            if where is None:
                return _bad("no_portfolio", "there is no saved draft to compare."
                            if portfolio_kind == "draft" else
                            "there is no confirmed submission to compare.")  # fmt: skip
            for it in keyed:
                found = where.get(it[0], [])
                if len(found) != 1:  # never a guess: missing or ambiguous is refused
                    return _bad(
                        "selection_not_found" if not found else "ambiguous_selection",
                        f"that selection ({it[0]}) is not in the saved {portfolio_kind}; read "
                        "the snapshot again and name a selection of that portfolio."
                        if not found else "that selection appears more than once.")  # fmt: skip
                it[0] = found[0]
        try:
            reps = what_if.parse_replacements([tuple(it) if isinstance(it, list) else it
                                               for it in items])  # fmt: skip
        except ValueError as exc:
            return _bad("invalid_request", str(exc))
        if not keyed:
            st = self._portfolio_state(round_code, alt_fids={r.fixture_id for r in reps},
                                       coverage=False)  # fmt: skip
            if isinstance(st, env.ToolResult):
                return st
        elif not {r.fixture_id for r in reps} <= alt:
            return _bad("invalid_request", "match ids must be whole numbers.")
        if same:
            now = _row_fixtures(st, portfolio_kind)
            if any(now.get(it[0]) != it[1] for it in same):
                return _bad("portfolio_changed", "the saved portfolio changed while the "
                            "comparison was prepared; read the snapshot again.")  # fmt: skip
        out = what_if.compare(st, kind=portfolio_kind, basis=basis, replacements=reps,
                              based_on=based_on)  # fmt: skip
        if keyed:  # Stage 4D: name the replaced selection wherever a position is reported
            named = {it[0]: k for it, k in zip(keyed, keys_named, strict=True)}
            for item in (*(out.get("requested") or ()), *(out.get("issues") or ())):
                if isinstance(item, dict) and item.get("position") in named:
                    item["replaced_key"] = named[item["position"]]
        notes = (what_if.READ_ONLY_NOTE, portfolio.OUTCOMES_DISTINCT)
        return env.ok(out, notes=notes, provenance={"round_id": st["round_id"]})

    def _resolve_names(self, round_code, kind: str, items: list):
        """CP9.7 Stage 4F (C1): turn a replaced pick named by team or match into its
        portfolio key, and an alternative named by its teams into its match id, both within
        the compared portfolio's own edition (the submission's frozen edition, or the
        current edition for the draft). Returns None when done (``items`` updated in place),
        or the refusal. The comparison itself re-reads and re-validates everything."""
        quads = [it for it in items if isinstance(it, list) and len(it) == 4]
        # a string with "|" is a row key (a malformed one is refused as before)
        by_name = [
            it
            for it in quads
            if (isinstance(it[0], str) and "|" not in it[0]) or isinstance(it[1], str)
        ]
        # fmt: skip
        if not by_name:
            return None
        st = self._portfolio_state(round_code, coverage=False)
        if isinstance(st, env.ToolResult):
            return st
        snap = st.get("sub_snap") if kind == "submission" else st.get("snap")
        where = _row_keys(st, kind)
        if snap is None or where is None:
            return _bad(
                "no_portfolio",
                "there is no saved draft to compare."
                if kind == "draft"
                else "there is no confirmed submission to compare.",
            )
        row_key = {_key_fixture(k): k for k in where}
        for it in by_name:
            if isinstance(it[0], str) and "|" not in it[0]:
                hits = _fixtures_named(it[0], [f for f in snap.fixtures
                                               if int(f.fixture_id) in row_key])  # fmt: skip
                if len(hits) != 1:
                    return env.fail(
                        env.AMBIGUOUS if hits else env.NOT_FOUND,
                        "ambiguous_selection" if hits else "selection_not_found",
                        "Several of the owner's selections match that name; ask which one."
                        if hits else f"No selection in the saved {kind} is on a match "
                        "with that name.",
                        data={"candidates": _candidates(hits)} if hits else None)  # fmt: skip
                it[0] = row_key[int(hits[0].fixture_id)]
            if isinstance(it[1], str):
                hits = _fixtures_named(it[1], list(snap.fixtures))
                if len(hits) != 1:
                    return env.fail(
                        env.AMBIGUOUS if hits else env.NOT_FOUND,
                        "several_matches" if hits else "match_not_in_edition",
                        "Several matches in this edition fit; ask which one is meant."
                        if hits else "No match with those teams is in the compared edition, "
                        "so it cannot be compared (do not look for it elsewhere).",
                        data={"candidates": _candidates(hits)} if hits else None)  # fmt: skip
                it[1] = int(hits[0].fixture_id)
        return None

    def _portfolio_state(self, round_code, *, alt_fids=(), coverage: bool = True):
        """The Stage 3a snapshot and the in-snapshot inputs behind it, read in one
        REPEATABLE READ, read-only transaction (addendum D.1). ``alt_fids``: fixtures of
        hypothetical replacements whose saved Your View is read in the same transaction
        (Stage 3b). Returns an error ``ToolResult`` or the state dict."""
        try:
            code = self._code(round_code)
        except ValueError:
            return _bad("invalid_request", "round_code must be a round code.")
        uid = self._principal.user_id
        try:
            found, err = self._round(code)
            if err:
                return err
            rid = found.id
            # one REPEATABLE READ, read-only transaction (addendum D.1): every
            # application-table read below sees the same committed state
            with read_only_snapshot(self._engine) as conn:
                rv = rounds_svc._view(conn, rid)  # in-snapshot round state
                r = adapters.round_rules(conn, rid)
                eds, _ = adapters.editions(conn, rid)
                sid, edition, snap = snapshots.CACHE.current(conn, rid)
                draft = adapters.saved_draft(conn, uid, rid)
                now = db_now(conn)  # the snapshot's own time (transaction start)
                raw = list(draft.selections) if draft is not None else []
                fids = []
                for x in raw:
                    try:
                        fids.append(int(x["fixture_id"]))
                    except (TypeError, KeyError, ValueError):
                        continue
                views = review_svc.personal_views(conn, uid, rid, fids, sid)
                # Stage 3b: replacements' saved views, read separately so the review
                # inputs (and so the fingerprint) are exactly the Stage 3a ones
                alt_views = (review_svc.personal_views(conn, uid, rid, sorted(alt_fids), sid)
                             if alt_fids else {})  # fmt: skip
                entry = entries_svc._entry_view(conn, rid, uid)
                sub = adapters.current_submission(conn, uid, rid) if entry.active else None
                sub_views, states, sub_snap = {}, None, None
                if sub is not None:
                    sub_views = adapters.submission_views(conn, uid, rid)
                    states = adapters.submission_states(conn, uid, rid)
                    try:
                        sub_snap = snapshots.CACHE.by_id(conn, rid, sub["snapshot_id"])
                    except SnapshotIntegrityError:
                        sub_snap = None
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "round_not_found", "No such published round.")
        except SnapshotIntegrityError:
            return env.fail(env.UNAVAILABLE, "edition_integrity",
                            "The stored edition does not verify; nothing is returned.")  # fmt: skip
        config = get_config(r.config_version)
        mv = r.model_version or ""
        competitive = rolling.is_rolling(r.rules_version)
        # the existing review, unchanged (same inputs as review_portfolio, same fingerprint)
        review = review_svc.evaluate(rid, sid, edition, snap, config, mv, raw, now, r.buffer,
                                     competitive, views if competitive else None)  # fmt: skip
        try:
            parsed, parse_issues = drafts_svc.parse_selections(raw), []
        except ValidationFailed as exc:
            parsed, parse_issues = [], list(exc.issues)
        fits: dict = {}
        yv_by_key = {}
        for s in parsed:
            o = snap.outcome((s["fixture_id"], s["market"], s["outcome"]))
            if o is None:
                continue
            k = f"{s['fixture_id']}|{s['market']}|{s['outcome']}"
            yv_by_key[k] = {
                "record": review_svc.view_record(views.get(int(o.fixture_id)), o, mv, snap,
                                                 fits)["record"],
                "baseline_source": review_svc.baseline_parts(o, mv, snap, fits)[0],
            }  # fmt: skip
        latest = eds[-1]["edition"] if eds else None
        ed = self._pick(eds, edition) or {
            "edition": edition, "snapshot_id": sid, "as_of": snap.snapshot_at,
            "fingerprint": None}  # fmt: skip
        saved_against = None
        if draft is not None:
            fp = draft.snapshot_fingerprint
            saved_against = next((e["edition"] for e in eds if e["fingerprint"] == fp), None)
        draft_meta = {
            "draft_version": draft.version if draft is not None else 0,
            "saved_at": draft.updated_at if draft is not None else None,
            "editable": drafts_svc._editable(rv, now),
            "saved_against_edition": saved_against,
            "reviewed_against": _edition_ref(ed, EDITION_CONTEXT["latest"], latest),
        }
        draft_part = portfolio.draft_section(review=review, snap=snap, config=config,
                                             parsed=parsed, parse_issues=parse_issues,
                                             views=yv_by_key, draft_meta=draft_meta)  # fmt: skip
        sub_part = None
        if sub is not None:
            names = {}
            if sub_snap is not None:
                names = {int(f.fixture_id): f"{f.home} v {f.away}" for f in sub_snap.fixtures}
            sub_ed = self._pick(eds, sub["edition"]) or {
                "edition": sub["edition"], "snapshot_id": sub["snapshot_id"],
                "as_of": sub["edition_as_of"],
                "fingerprint": sub["edition_fingerprint"]}  # fmt: skip
            sub_part = portfolio.submission_section(
                sub=sub, entry_current=entry.current, views=sub_views, states=states, names=names,
                meta={
                    "submission_version": sub["version"],
                    "submitted_at": sub["submitted_at"],
                    "edition": _edition_ref(sub_ed, EDITION_CONTEXT["submission"], latest),
                    "newer_edition_available": latest is not None and latest > sub["edition"],
                    "locked": entry.locked,
                    "versions": {"config": sub["config_version"],
                                 "calculation": sub["calc_version"],
                                 "model": sub["model_version"], "rules": sub["rules_version"]},
                },
            )  # fmt: skip
        if coverage:
            cov = self._research_coverage(
                {int(x["fixture_id"]) for x in draft_part["rows"] if "fixture_id" in x}
                | ({int(x["fixture_id"]) for x in sub_part["rows"]} if sub_part else set()),
                snap, mv,
            )  # fmt: skip
            for part in (draft_part, sub_part):
                for row in (part or {}).get("rows", []):
                    if "fixture_id" in row:
                        row["research"] = cov.get(int(row["fixture_id"]))
        ident = portfolio.fingerprint({
            "round": str(rid), "edition_snapshot": sid,
            "draft_version": draft_meta["draft_version"],
            "review": review.fingerprint,
            "submission": None if sub is None else [str(sub["id"]), sub["version"]],
            "config": config.version, "engine": portfolio.ENGINE_VERSION,
        })  # fmt: skip
        data = {
            "snapshot": {
                "version": portfolio.SNAPSHOT_VERSION,
                "fingerprint": ident,
                "as_of": now,
                "consistency": "application data read in one REPEATABLE READ, read-only "
                "transaction; research coverage read separately just after",
                "calculation_version": portfolio.ENGINE_VERSION,
            },
            "round": _round_info(rv),
            "configuration": portfolio.config_info(config),
            "perspectives": portfolio.PERSPECTIVES,
            "assumptions": list(portfolio.ASSUMPTIONS),
            "draft": draft_part,
            "entry_state": entry.state,
            "submission": sub_part,
        }
        notes = [portfolio.SAVED_ONLY, portfolio.OUTCOMES_DISTINCT,
                 "Read only: nothing here changes selections, stakes, drafts, submissions, "
                 "Your View or research, and no research is started."]  # fmt: skip
        if entry.state == "withdrawn":
            notes.append("The entry is withdrawn: there is no active confirmed submission.")
        return {
            "data": data, "notes": notes, "round_id": str(rid), "round": rv,
            "snap": snap, "config": config, "model_version": mv, "parsed": parsed,
            "parse_issues": parse_issues, "views_by_key": yv_by_key,
            "alt_views": alt_views, "fits": fits, "sub": sub,
            "sub_selections": list(entry.current.selections) if sub is not None else [],
            "sub_views": sub_views, "sub_snap": sub_snap,
        }  # fmt: skip

    def _research_coverage(self, fixture_ids, snap, model_version: str) -> dict[int, dict]:
        """Per fixture: the owner's newest sealed research, approved and pending revisions,
        collaborative assessments, methodology currency and baseline compatibility with
        the current edition. Read-only (the research repositories on this read-only
        engine); no research, fact-check or provider call; no elapsed-time threshold."""
        from diski9.backend.repositories.judgement import WEB_ROLE, PostgresJudgementRepository
        from diski9.backend.services.collaboration import ASSISTANT
        from diski9.match_research.lifecycle import methodology_version

        repo = PostgresResearchRepository(self._engine, user_id=self._principal.user_id,
                                          db_role=self._research_db_role)  # fmt: skip
        role = self._research_db_role if self._research_db_role == WEB_ROLE else None
        threads = PostgresJudgementRepository(
            self._engine, user_id=self._principal.user_id, actor="owner", db_role=role
        )
        out: dict[int, dict] = {}
        for fid in sorted(fixture_ids):
            try:
                runs = [r for r in repo.runs_for_fixture(self._principal.user_id, ASSISTANT, fid)
                        if r.sealed and str(r.user_id) == str(self._principal.user_id)]  # fmt: skip
            except LifecycleError:
                out[fid] = {"status": "unavailable", "reason": "research_store_unavailable"}
                continue
            if not runs:
                out[fid] = {"status": "none", "note": "No research for this match. Only the "
                            "owner can start it, from the research panel (a paid "
                            "investigation)."}  # fmt: skip
                continue
            run = max(runs, key=lambda x: x.completed_at or x.requested_at)
            b = run.context.baseline
            approved = [v for v in run.revisions if v.decision == "approved"]
            pending = [v for v in run.revisions if not v.decision]
            try:
                n_threads = len(threads.threads_for_run(run.id))
            except Exception:  # noqa: BLE001 - coverage is informative, never blocking
                n_threads = None
            try:
                frozen = yv.frozen_context(snap, fid, model_version)
            except (KeyError, ValueError):
                frozen = None
            out[fid] = {
                "status": "available",
                "run_id": run.id,
                "research_state": b.state,
                "sealed_at": run.completed_at,
                "sealed_runs": len(runs),
                "outcome": run.outcome.kind if run.outcome else None,
                "numerical_proposal": run.actionable,
                "anchor": "approved revision" if approved else "original sealed research",
                "approved_revisions": len(approved),
                "pending_revisions": len(pending),
                "collaborative_threads": n_threads,
                "methodology": ("current" if run.methodology_version
                                == methodology_version(b.state) else "earlier"),  # fmt: skip
                "baseline_matches_current_edition": (
                    None if frozen is None or b.stamp is None else b.stamp == frozen),
                "matchup_relation": matchup_relation(b, frozen)["relation"],
                "note": "Selection-level research only; it never forms a portfolio perspective. "
                "Research age is reported, never judged against a freshness threshold.",
            }  # fmt: skip
        return out

    # ============================================================ my_your_view
    def _live_stamp(self, fixture_id: int):
        """``(stamp, state)`` of the live research baseline (the Match Lab's live
        model-context stamp), or ``(None, reason)`` when there is none now."""
        if self._store is None:
            return None, "football_store_unavailable"
        res = research_context(self._store, fixture_id)
        if res.status != env.OK:
            return None, res.reason
        b = res.provenance["research_context"].baseline
        if b.state in ("A", "B"):
            # CP9.5-D: the research.stamp/2 stamp is the Match Lab's live Your View
            # context stamp (State A: the recorded Goal Model version, which must be the
            # current one; the matchup marker of a late-starting history included)
            return b.stamp, b.state
        return None, "no_live_baseline"

    def _live_view(self, fixture_id: int):
        """(YourView, live state or reason). Without a live baseline now, the stored
        live row is read under the service's own preservation rule (never rebased)."""
        stamp, why = self._live_stamp(fixture_id)
        if stamp is not None:
            ctx = yv.LiveContext(fixture_id, stamp)
            return yv.get_your_view(self._engine, self._principal, ctx), why
        authorize(self._principal, Capability.PERSIST_OWN_ANALYSIS)
        resolved = yv._Resolved("live", fixture_id, None, None, preserving=True)
        with read_only(self._engine) as conn:
            row = yv._row(conn, self._principal.user_id, resolved)
        return yv._view(row, resolved), why

    def my_your_view(self, fixture_id: int, view_context: str = "round",
                     round_code: str | None = None) -> env.ToolResult:  # fmt: skip
        """The owner's saved Your View for a fixture in the ``round`` context (a
        published round's frozen baseline; the current round by default) or the
        ``live`` research context."""
        refused = self._check()
        if refused:
            return refused
        try:
            fid = self._fixture_id(fixture_id)
            code = self._code(round_code)
            if view_context not in ("round", "live"):
                raise ValueError("view_context")
            if view_context == "live" and code is not None:
                raise ValueError("round_code (the live context has no round)")
        except ValueError as exc:
            return _bad("invalid_request", f"Invalid {exc}.")
        if view_context == "live":
            view, why = self._live_view(fid)
            data = {"context": "live_research", "live_baseline": why, **view_dict(view)}
            return env.ok(data, notes=(DERIVED_GOALS_NOTE,))
        try:
            rv, err = self._round(code)
            if err:
                return err
            eds, _ = self._editions(rv.id)
            view = yv.get_your_view(self._engine, self._principal, yv.RoundContext(rv.id, fid))
        except (NotFound, NoResultFound):
            return env.fail(env.NOT_FOUND, "fixture_not_in_round",
                            "That match is not part of this published round.")  # fmt: skip
        except ValidationFailed:
            return env.fail(env.UNAVAILABLE, "no_frozen_baseline",
                            "This match has no frozen baseline in this round.")  # fmt: skip
        rolling_round = rolling.is_rolling(rv.rules_version)
        latest = eds[-1]["edition"] if eds else None
        data = {
            "context": "challenge_edition",
            "round": _round_info(rv),
            "baseline_edition": {
                "edition": latest if rolling_round else 1,
                "context": EDITION_CONTEXT["latest" if rolling_round else "original"],
                "rule": "rolling rounds compare with the latest edition's baseline"
                if rolling_round
                else "the published (original) edition's baseline",
            },
            **view_dict(view),
        }
        return env.ok(data, notes=(DERIVED_GOALS_NOTE,), provenance={"round_id": str(rv.id)})

    # ============================================================ selection_value
    def selection_value(self, fixture_id: int, market: str | None = None,
                        outcome: str | None = None, quoted_odds: str | None = None,
                        round_code: str | None = None) -> env.ToolResult:  # fmt: skip
        """CP9.7 Stage 4D (R-4C-1): one match's outcomes in the round's current edition,
        each with its reference price and the existing selection-level perspectives
        (market, Diski 9, Your View: probability, fair odds, estimated EV and its
        direction), from ``portfolio.selection_analytics`` - the same calculations as the
        portfolio and comparison tools. With one named outcome and ``quoted_odds``, the
        estimated EV at the quoted price per perspective and how far the quote is from the
        reference price. Read-only; nothing is saved or started."""
        from decimal import Decimal

        from diski9.odds.value import expected_value

        from . import what_if

        refused = self._check()
        if refused:
            return refused
        try:
            fid = self._fixture_id(fixture_id)
            if (market is None) != (outcome is None):
                raise ValueError("market and outcome (both or neither)")
            quote = None
            if quoted_odds is not None:
                if market is None:
                    raise ValueError("quoted_odds (it needs a market and outcome)")
                quote = float(Decimal(str(quoted_odds)))
                if not 1.0 < quote <= 1000.0:
                    raise ValueError("quoted_odds")
        except (ValueError, ArithmeticError) as exc:
            return _bad("invalid_request", f"Invalid {exc}.")
        st = self._portfolio_state(round_code, alt_fids={fid}, coverage=False)
        if isinstance(st, env.ToolResult):
            return st
        snap, config = st["snap"], st["config"]
        offers = [o for o in snap.outcomes if int(o.fixture_id) == fid]
        if market is not None:
            offers = [o for o in offers if (str(o.market), str(o.outcome)) == (market, outcome)]
        if not offers:
            # CP9.7 Stage 4F (C2): say precisely what is missing, and for one named outcome
            # still give fair odds and the EV at the owner's price from the live research
            # context's probabilities - never a substitute reference price
            in_round = [o for o in snap.outcomes if int(o.fixture_id) == fid]
            if not in_round:
                why = "fixture_not_in_round"
            elif not any(str(o.market) == market for o in in_round):
                why = "market_not_offered"
            else:
                why = "outcome_not_offered"
            if market is None:
                return env.fail(
                    env.NOT_FOUND,
                    "not_in_edition",
                    "That match has no prices in this round's current edition.",
                )
            return self._value_without_reference(fid, market, outcome, quote, why, st)
        rv = st["round"]
        rows = []
        for o in offers:
            a = portfolio.selection_analytics(o, config, what_if._alt_view(st, o))
            m, y = a["model"], a["your_view"]
            row = {"key": portfolio._key(o), "pick": f"{o.market} {o.outcome}",
                   "reference_odds": a["reference_odds"],
                   "market_p": a["market"]["probability"],
                   "market_fair_odds": portfolio.fair_odds(a["market"]["probability"])}  # fmt: skip
            if m.get("available"):
                row |= {"model_p": m["probability"], "model_fair_odds": m["fair_odds"],
                        "model_ev": m["estimated_ev"],
                        "model_ev_dir": m["ev_direction"]}  # fmt: skip
            if y.get("available"):
                row |= {"yv": y["tier"], "yv_p": y["probability"],
                        "yv_fair_odds": portfolio.fair_odds(y["probability"])}  # fmt: skip
                if "estimated_ev" in y:
                    row |= {"yv_ev": y["estimated_ev"], "yv_ev_dir": y["ev_direction"]}
            if quote is not None:
                at = {}
                for name, prob in (("market", row["market_p"]), ("model", row.get("model_p")),
                                   ("your_view", row.get("yv_p"))):  # fmt: skip
                    if prob is not None:
                        ev = expected_value(prob, quote)
                        at[name] = {"estimated_ev": ev,
                                    "ev_direction": portfolio._ev_direction(ev)}  # fmt: skip
                ref = float(a["reference_odds"])
                diff = quote / ref - 1.0
                row["quoted"] = {
                    "odds": quote, "at_quoted_price": at,
                    "vs_reference_pct": diff * 100,
                    "materially_different": abs(diff) >= QUOTE_MATERIAL,
                }  # fmt: skip
            rows.append(row)
        data = {"round": _round_info(rv), "edition_snapshot": st["data"].get("snapshot"),
                "fixture_id": fid, "outcomes": rows,
                "price_note": PRICE_NOTE_DEV if rv.is_development else PRICE_NOTE}  # fmt: skip
        return env.ok(data, notes=(VALUE_NOTE,), provenance={"round_id": str(rv.id)})

    def _value_without_reference(self, fid, market, outcome, quote, why, st):
        """Stage 4F (C2): one outcome with no price in the round. The probabilities come
        from the live research context (the Match Lab's): the baseline (Diski 9's Goal
        Model in State A; the market-informed research baseline in State B) and the
        owner's saved Your View. Fair odds and, with a quote, the estimated EV at that
        quote; no reference price, comparison or discrepancy is given."""
        from diski9.odds.value import expected_value
        from diski9.screener import goal_model as gm

        if _OUTCOME_FAMILY.get(market) is None or outcome not in _OUTCOME_FAMILY[market]:
            return _bad("invalid_request", "Invalid market and outcome.")
        messages = {
            "fixture_not_in_round": "That match is not in this round, so it has no round "
            "reference price.",
            "market_not_offered": "This round does not price that market for the match.",
            "outcome_not_offered": "This round does not price that outcome for the match.",
        }
        view, state = self._live_view(fid)
        stamp = yv.parse_stamp(view.current_context or view.stored_context)
        perspectives = {}
        if stamp is not None and state in ("A", "B"):
            p = gm.markets(stamp.home, stamp.away)[_GM_KEY[outcome]]
            perspectives["diski9" if state == "A" else "research_baseline"] = p
        usable = view.state is not None and view.status in (yv.ACTIVE, yv.PRESERVED)
        if usable and view.saved_goals:
            g = view.saved_goals
            perspectives["your_view"] = gm.markets(g["home"], g["away"])[_GM_KEY[outcome]]
        if not perspectives:
            return env.fail(env.NOT_FOUND, why, messages[why] + " No probability is "
                            "available for it either, so no value can be given.")  # fmt: skip
        rows = {}
        for name, prob in perspectives.items():
            row = {"probability": prob, "fair_odds": portfolio.fair_odds(prob)}
            if quote is not None:
                ev = expected_value(prob, quote)
                row |= {"estimated_ev_at_quote": ev, "ev_direction": portfolio._ev_direction(ev)}
            rows[name] = row
        data = {
            "fixture_id": fid, "pick": f"{market} {outcome}", "quoted_odds": quote,
            "reference_price": None, "reference_status": why,
            "probability_source": "live research context (Match Lab), research state "
            f"{state}" if state in ("A", "B") else "the owner's saved Your View",
            "perspectives": rows,
        }  # fmt: skip
        return env.ok(data, notes=(messages[why] + " Fair odds and EV at the quoted price "
                                   "come from the probabilities shown; there is no round "
                                   "price to compare the quote with.", VALUE_NOTE))  # fmt: skip

    # ============================================================ compare_with_research
    def compare_with_research(self, run_id: str, round_code: str | None = None,
                              edition_basis: str | None = None) -> env.ToolResult:  # fmt: skip
        """A sealed research run (original proposal and approved revisions) side by
        side with the owner's live Your View and, for a round, the edition baseline and
        the owner's round view. Scenario only: no prices, no market comparison, no
        reveal, nothing applied.

        ``edition_basis``: None (default) uses the edition frozen with the owner's
        active submission when there is one, otherwise the latest edition (the draft
        and review context); or ``"submission"``, ``"latest"``, ``"original"``."""
        refused = self._check()
        if refused:
            return refused
        try:
            if not isinstance(run_id, str) or len(run_id) > 64:
                raise ValueError("run_id")
            UUID(run_id)
            code = self._code(round_code)
            if edition_basis is not None and edition_basis not in EDITION_BASES:
                raise ValueError("edition_basis")
        except ValueError:
            return _bad("invalid_request", "Invalid run_id, round_code or edition_basis.")
        if self._store is None:
            return env.fail(env.UNAVAILABLE, "football_store_unavailable",
                            "Research comparisons are not available here.")  # fmt: skip
        service = ResearchService(
            PostgresResearchRepository(
                self._engine, user_id=self._principal.user_id, db_role=self._research_db_role
            )
        )
        try:
            run = service.repo.get(run_id)
        except LifecycleError:
            run = None
        if run is None or str(run.user_id) != str(self._principal.user_id):
            return env.fail(env.NOT_FOUND, "run_not_found", "No such research run.")
        fid, b = run.context.fixture_id, run.context.baseline
        research_info = {
            "run_id": run.id,
            "fixture_id": fid,
            "state": b.state,
            "research_reference_time": run.context.as_of,
            "input_fingerprint": run.input_fingerprint,
            "baseline": None,
        }
        proposals: list[dict] = []
        if b.state == "C":
            if not run.sealed or service.verify(run.id):
                return env.fail(
                    env.REFUSED,
                    "not_actionable",
                    "Only a sealed, verified research run can be compared.",
                )
            research_info["qualitative_only"] = True
        else:
            sc = ResearchAnalytics(self._store, service, str(self._principal.user_id),
                                   context=self._context).run_scenario(run.id)  # fmt: skip
            if sc.status != env.OK:
                return sc
            baseline = {
                "source": b.source,
                "starting": {s: b.estimated_goals[s] for s in ("home", "away")},
                "information_cutoff": b.information_cutoff,
            }
            params = None
            if b.state == "A" and b.model_version is not None:
                # CP9.5-A: the Goal Model version, parameter hash and stamp were sealed
                # with the run (P9-CP95-GMV-PROVENANCE): a recorded identity
                identity, stamp, params = "recorded", b.stamp, b.model_params_hash
                baseline.update({
                    "identity": identity,
                    "stamp": stamp,
                    "goal_model_version_at_research": b.model_version,
                    "model_params_hash": params,
                })  # fmt: skip
            elif b.state == "A":  # legacy run: no Goal Model version sealed, unverified
                eg = b.estimated_goals
                identity, stamp = "unverified", None
                baseline.update({
                    "identity": identity,
                    "stamp": None,
                    "goal_model_version_at_research": None,
                    "goal_model_version_unavailable_reason": "not_recorded_in_sealed_run",
                    "descriptive_stamp":
                        f"{gm.GOAL_MODEL_VERSION}|{fid}|{eg['home']:.2f}|{eg['away']:.2f}",
                    "descriptive_stamp_goal_model_version": gm.GOAL_MODEL_VERSION,
                    "descriptive_stamp_note": DESCRIPTIVE_STAMP_NOTE,
                })  # fmt: skip
            else:  # State B: the fit stamp sealed with the run
                identity, stamp = "recorded", b.stamp
                baseline.update({"identity": identity, "stamp": stamp})
            baseline.update(research_identity(b))
            research_info["baseline"] = baseline
            values = {None: run.outcome.proposal.values()}
            values.update({r.seq: r.proposal.values() for r in run.revisions
                           if r.decision == "approved"})  # fmt: skip
            for v in sc.data["views"]:
                eg = v["estimated_goals"]
                proposals.append({
                    "label": {k: v[k] for k in ("proposal", "seq", "decision",
                                                "revised_after_reveal") if k in v},
                    "research": {
                        "state": b.state,
                        "identity": identity,
                        "stamp": stamp,
                        "model_params_hash": params,
                        "starting": {s: eg[s]["starting"] for s in eg},
                        "adjusted": {s: eg[s]["adjusted"] for s in eg},
                        "adjustments": research_adjustments(values[v.get("seq")]),
                    },
                })  # fmt: skip
        # ---- live_research context
        live_view, live_why = self._live_view(fid)
        live_owner = owner_for_compare(live_view)
        live = {
            "context": "live_research",
            "live_baseline": live_why,
            "matchup_relation": matchup_relation(
                b, live_view.current_context if live_view is not None else None
            ),
            "owner_view": view_dict(live_view),
            "comparisons": [
                {**p["label"], **compare(research=p["research"], owner=live_owner, edition=None)}
                for p in proposals
            ],
        }
        # ---- challenge_edition context
        challenge = self._challenge_part(code, edition_basis, fid, proposals, b)
        notes = ["Review only: nothing is applied, translated or rebased."]
        if b.state == "C":
            notes.append("State C research is qualitative only: no numerical comparison.")
        data = {"research": research_info, "live_research": live,
                "challenge_edition": challenge, "application_supported": False}  # fmt: skip
        return env.ok(data, notes=tuple(notes))

    # ================================================================= research_summary
    def research_summary(self, run_id: str) -> env.ToolResult:
        """The presentation-independent ``research.summary/1`` of one of the owner's
        sealed research runs (CP9.5-F2): Lucy's original independent sealed research,
        its structured findings, and formal revisions with their decisions and
        recomputed coverage departures. Read only: no prices, no market comparison, no
        reveal, nothing applied. Withheld when the seal or revision chain does not
        verify."""
        refused = self._check()
        if refused:
            return refused
        try:
            if not isinstance(run_id, str) or len(run_id) > 64:
                raise ValueError("run_id")
            UUID(run_id)
        except ValueError:
            return _bad("invalid_request", "Invalid run_id.")
        service = ResearchService(
            PostgresResearchRepository(
                self._engine, user_id=self._principal.user_id, db_role=self._research_db_role
            )
        )
        try:
            run = service.repo.get(run_id)
        except LifecycleError:
            run = None
        if run is None or str(run.user_id) != str(self._principal.user_id):
            return env.fail(env.NOT_FOUND, "run_not_found", "No such research run.")
        summary = service.research_summary(run_id)
        if not summary["authoritative"]:
            return env.fail(env.REFUSED, "not_verified",
                            "Only a sealed, verified research run can be summarised.")  # fmt: skip
        notes = ["Read only: the original sealed research is shown as recorded; nothing is "
                 "applied, translated or rebased, and no market data is included."]  # fmt: skip
        if summary["findings_status"] == "not_recorded":
            notes.append("Structured findings were not recorded for this research; none are "
                         "inferred.")  # fmt: skip
        if summary["state"] == "C":
            notes.append("State C research is qualitative only: no adjustments or final "
                         "estimated goals.")  # fmt: skip
        return env.ok(summary, notes=tuple(notes))

    def research_ratings(self, run_id: str, recompute: bool = False) -> env.ToolResult:
        """Power & Tempo for one of the owner's sealed research runs (CP9.5-C3-C, R1):
        the **sealed** profile exactly as Lucy was given it, first. Runs sealed before
        research input ``/2`` (and State B/C runs) report "not recorded at the time";
        nothing is back-filled. With ``recompute`` (explicit request only) the team
        ratings are reconstructed at the sealed cutoff from results as currently stored,
        labelled ``reconstructed``, with each difference attributed by component. No
        matchup quantity is ever reconstructed without the original baseline (D22)."""
        refused = self._check()
        if refused:
            return refused
        try:
            if not isinstance(run_id, str) or len(run_id) > 64:
                raise ValueError("run_id")
            UUID(run_id)
        except ValueError:
            return _bad("invalid_request", "Invalid run_id.")
        service = ResearchService(
            PostgresResearchRepository(
                self._engine, user_id=self._principal.user_id, db_role=self._research_db_role
            )
        )
        try:
            run = service.repo.get(run_id)
        except LifecycleError:
            run = None
        if run is None or str(run.user_id) != str(self._principal.user_id):
            return env.fail(env.NOT_FOUND, "run_not_found", "No such research run.")
        if not service.research_summary(run_id)["authoritative"]:
            return env.fail(env.REFUSED, "not_verified",
                            "Only a sealed, verified research run is discussed.")  # fmt: skip
        sealed = ratings_tool.sealed_ratings(run.research_input)
        data = {"run_id": run_id, "sealed": sealed}
        notes = ["The sealed profile is the reference: it is exactly what the research used.",
                 ratings_tool.SEALED_OUTCOMES_NOTE]  # fmt: skip
        if not sealed.get("available"):
            notes.append("Ratings were not recorded at the time for this research; no current "
                         "value is substituted.")  # fmt: skip
        if recompute and sealed.get("available"):
            if self._store is None:
                return _bad("store_unavailable", "The football store is not configured.")
            data["reconstructed"] = ratings_tool.reconstruct_at_seal(
                self._store, run.research_input, sealed
            )
            notes.append(ratings_tool.RECONSTRUCTED_NOTE)
        return env.ok(data, notes=tuple(notes))

    def _challenge_part(self, code, basis, fid, proposals, research_baseline=None) -> dict:
        def unavailable(reason, **kw):
            return {"context": "challenge_edition", "available": False, "reason": reason, **kw}

        try:
            rv, err = self._round(code)
            if err:
                return unavailable(err.reason)
            eds, _ = self._editions(rv.id)
            if not eds:
                return unavailable("no_edition")
            latest = eds[-1]["edition"]
            with read_only(self._engine) as conn:
                sub = adapters.current_submission(conn, self._principal.user_id, rv.id)
                recorded = adapters.submission_views(conn, self._principal.user_id, rv.id)
            entry = entries_svc.get_entry(self._engine, self._principal, rv.id)
            active = sub if entry.active else None
            resolved = basis or ("submission" if active else "latest")
            if resolved == "submission":
                if active is None:
                    return unavailable(
                        "no_active_submission",
                        round=_round_info(rv),
                        edition_basis={"requested": basis, "resolved": resolved},
                    )
                e = self._pick(eds, active["edition"])
            else:
                e = eds[0] if resolved == "original" else eds[-1]
            snap = self._snapshot(rv.id, e["snapshot_id"])
            try:
                snap.fixture(fid)
            except KeyError:
                return unavailable(
                    "fixture_not_in_edition",
                    round=_round_info(rv),
                    edition=_edition_ref(e, EDITION_CONTEXT[resolved], latest),
                )
            frozen = self._frozen_baseline(snap, fid, rv.model_version)
            view = yv.get_your_view(self._engine, self._principal, yv.RoundContext(rv.id, fid))
        except (NotFound, NoResultFound):
            return unavailable("fixture_not_in_round")
        except ValidationFailed:
            return unavailable("no_frozen_baseline")
        except SnapshotIntegrityError:
            return unavailable("edition_integrity")
        at_submission = None
        if resolved == "submission":
            pos = next((i for i, s in enumerate(entry.current.selections)
                        if int(s["fixture_id"]) == fid), None)  # fmt: skip
            rec = recorded.get(pos) if pos is not None else None
            at_submission = (
                {"recorded": True, "position": pos, **rec} if rec is not None
                else {"recorded": False,
                      "reason": "fixture_not_selected" if pos is None else "not_recorded"}
            )  # fmt: skip
        owner = owner_for_compare(view)
        edition_ref = {"stamp": frozen["stamp"], "starting": frozen["starting"],
                       "params_hash": e.get("params_hash")}  # fmt: skip
        return {
            "context": "challenge_edition",
            "available": True,
            "round": _round_info(rv),
            "edition": _edition_ref(e, EDITION_CONTEXT[resolved], latest),
            "edition_basis": {
                "requested": basis,
                "resolved": resolved,
                "default_applied": basis is None,
            },  # fmt: skip
            "frozen_baseline": frozen,
            "matchup_relation": matchup_relation(research_baseline, frozen["stamp"]),
            "owner_view": view_dict(view),
            "owner_view_at_submission": at_submission,
            "comparisons": [
                {**p["label"], **compare(research=p["research"], owner=owner, edition=edition_ref)}
                for p in proposals
            ],
        }


__all__ = ["EDITION_BASES", "FEATURE", "OPERATIONS", "PERMITTED_CONTEXTS", "OwnerTools",
           "OwnerToolsRefused", "owner_for_compare", "view_dict"]  # fmt: skip


def _key_fixture(key: str) -> int | None:
    """The fixture of a ``fixture|market|outcome`` selection key, or None if malformed."""
    parts = key.split("|") if isinstance(key, str) and len(key) <= 64 else []
    if len(parts) != 3 or not all(parts) or not parts[0].isdigit():
        return None
    fid = int(parts[0])
    return fid if fid > 0 else None


# CP9.7 Stage 4F (C1): a comparison may name the replaced pick by its team or match and
# the alternative by its teams. Both are matched deterministically against the compared
# edition only (never the wider football store, which also holds matches outside the
# round); several or no matches are refused with the candidates - never a guess.
_NAME_SPLIT = re.compile(
    r"\s+(?:v|vs|versus|against|x|-|to beat|beat|beats|plays)\s+|\s+v\.\s+", re.I
)
_NAME_FILLER = frozenset({
    "to", "win", "wins", "beat", "beats", "draw", "both", "teams", "score", "over", "under",
    "goals", "yes", "no", "btts", "on", "my", "pick", "home", "away", "match", "game",
    "selection", "result", "the", "in", "for", "of"})  # fmt: skip


def _name_words(text: str) -> set:
    from diski9.football_tools.resolve import _STOP, ALIASES, normalise

    t = normalise(text or "")
    t = ALIASES.get(t, t)
    return {w for w in t.split() if w not in _STOP}


def _team_in(part: str, team: str) -> bool:
    from diski9.football_tools.resolve import _SUFFIXES

    words = _name_words(part) - _NAME_FILLER
    team_words = _name_words(team)
    core = (team_words - _SUFFIXES) or team_words
    return bool(words) and bool(core) and (core <= words or words <= team_words)


def _fixtures_named(text: str, fixtures) -> list:
    """The fixtures whose teams the text names: every part must name one of its teams."""
    parts = [p for p in _NAME_SPLIT.split(text or "") if p and p.strip()][:2]
    if not parts:
        return []
    return [f for f in fixtures
            if all(_team_in(p, f.home) or _team_in(p, f.away) for p in parts)]  # fmt: skip


def _candidates(fixtures) -> list:
    def when(k):
        return k.isoformat() if hasattr(k, "isoformat") else (str(k) if k else None)

    return [{"fixture_id": int(f.fixture_id), "match": f"{f.home} v {f.away}",
             "kickoff": when(f.kickoff)} for f in fixtures[:5]]  # fmt: skip


_OUTCOME_FAMILY = {"1X2": ("HOME", "DRAW", "AWAY"), "BTTS": ("BTTS_YES", "BTTS_NO"),
                  "OU25": ("OVER_2_5", "UNDER_2_5")}  # fmt: skip
_GM_KEY = {"HOME": "home", "DRAW": "draw", "AWAY": "away", "BTTS_YES": "btts_yes",
           "BTTS_NO": "btts_no", "OVER_2_5": "over", "UNDER_2_5": "under"}  # fmt: skip


def _row_keys(st, kind: str) -> dict | None:
    """``{selection_key: [positions]}`` of the draft's or submission's rows in one portfolio
    state (CP9.7 Stage 4D); None when that portfolio does not exist."""
    part = (st.get("data") or {}).get("draft" if kind == "draft" else "submission")
    if not part or not part.get("rows"):
        return None
    out: dict = {}
    for r in part["rows"]:
        k, pos = r.get("selection_key"), r.get("position")
        if isinstance(k, str) and isinstance(pos, int):
            out.setdefault(k, []).append(pos)
    return out


def _row_fixtures(st, kind: str) -> dict:
    """``{position: fixture_id}`` of the draft's or submission's rows in a portfolio state
    (CP9.7 Stage 4C: a same-match replacement takes its match from here)."""
    part = (st.get("data") or {}).get("draft" if kind == "draft" else "submission") or {}
    out = {}
    for r in part.get("rows") or ():
        try:
            out[int(r["position"])] = int(r["fixture_id"])
        except (KeyError, TypeError, ValueError):
            continue
    return out
