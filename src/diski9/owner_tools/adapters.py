"""Narrow, owner-scoped, read-only readers that the existing services do not offer
(Phase 9 CP9.4-C, D-C2 and D-C7).

Every function takes an **open connection** that the caller has already opened as a
read-only transaction (:func:`diski9.owner_tools.tools.OwnerTools` binds the engine to
``postgresql_readonly`` and uses ``backend.db.read_only``), plus the trusted
principal's user id. None of them accepts a submission, entry or row identifier from a
caller: each derives the owner's rows itself, through the ownership relationships.

* :func:`round_by_code` - a published round by its public code, honouring the
  development-round visibility rule the web application applies.
* :func:`editions` - the round's editions (public, bounded), without the read-write
  transaction that ``services.editions.editions`` opens.
* :func:`current_submission` - the owner's current confirmed submission with the
  frozen edition it was made against, joined **through the owner's entry**.
* :func:`submission_views` - the first reader of ``app.submission_views``: the rows of
  that same owner-derived submission only, joined through submission and entry.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Connection, and_, select

from diski9.backend.db.schema import (
    entries,
    portfolio_drafts,
    round_schedules,
    round_snapshots,
    rounds,
    submissions,
)
from diski9.backend.db.schema import submission_views as views_table

MAX_EDITIONS = 50


def round_by_code(conn: Connection, code: str, *, include_development: bool):
    """The round row for ``code``, or None when it does not exist, is not published
    (``draft``) or is a development round that this deployment does not show."""
    r = conn.execute(select(rounds).where(rounds.c.code == code)).one_or_none()
    if r is None or r.status == "draft":
        return None
    if r.is_development and not include_development:
        return None
    return r


def editions(conn: Connection, round_id: UUID) -> tuple[list[dict], bool]:
    """``(editions, truncated)`` in edition order (public data, at most
    :data:`MAX_EDITIONS`; the latest is always included when truncated)."""
    rows = conn.execute(
        select(
            round_snapshots.c.id,
            round_snapshots.c.edition,
            round_snapshots.c.as_of,
            round_snapshots.c.fingerprint,
            round_snapshots.c.model_version,
            round_snapshots.c.params_hash,
            round_snapshots.c.created_at,
        )
        .where(round_snapshots.c.round_id == round_id)
        .order_by(round_snapshots.c.edition)
    ).all()
    out = [
        {
            "edition": r.edition,
            "snapshot_id": r.id,
            "as_of": r.as_of,
            "fingerprint": r.fingerprint,
            "model_version": r.model_version,
            "params_hash": r.params_hash,  # K-7: recorded by editions published since Stage 2d
            "published_at": r.created_at,
        }
        for r in rows
    ]
    if len(out) <= MAX_EDITIONS:
        return out, False
    return out[: MAX_EDITIONS - 1] + out[-1:], True


def _owned_submission():
    """submissions joined to the entry that owns them (same round, same user)."""
    return submissions.join(
        entries,
        and_(
            entries.c.id == submissions.c.entry_id,
            entries.c.round_id == submissions.c.round_id,
            entries.c.user_id == submissions.c.user_id,
        ),
    )


def current_submission(conn: Connection, user_id: UUID, round_id: UUID) -> dict | None:
    """The owner's **current** confirmed submission for the round with its frozen
    edition, or None (no entry, withdrawn, or nothing confirmed). Ownership is
    established by the entry: the entry belongs to ``user_id`` and points at the
    submission, which belongs to the same entry, round and user."""
    row = conn.execute(
        select(
            submissions.c.id,
            submissions.c.version,
            submissions.c.submitted_at,
            submissions.c.snapshot_id,
            submissions.c.inputs_hash,
            submissions.c.config_version,
            submissions.c.calc_version,
            submissions.c.model_version,
            submissions.c.rules_version,
            submissions.c.p_recover_market,
            submissions.c.p_recover_model,
            submissions.c.expected_gross_market,
            submissions.c.expected_gross_model,
            submissions.c.max_gross,
            entries.c.state.label("entry_state"),
            entries.c.locked_at,
            entries.c.locked_submission_id,
            round_snapshots.c.edition,
            round_snapshots.c.as_of.label("edition_as_of"),
            round_snapshots.c.fingerprint.label("edition_fingerprint"),
        )
        .select_from(
            _owned_submission().join(
                round_snapshots,
                and_(
                    round_snapshots.c.id == submissions.c.snapshot_id,
                    round_snapshots.c.round_id == submissions.c.round_id,
                ),
            )
        )
        .where(
            entries.c.user_id == user_id,
            entries.c.round_id == round_id,
            entries.c.state == "confirmed",
            entries.c.current_submission_id == submissions.c.id,
            submissions.c.user_id == user_id,
        )
    ).one_or_none()
    return dict(row._mapping) if row is not None else None


def submission_views(conn: Connection, user_id: UUID, round_id: UUID) -> dict[int, dict]:
    """``{position: recorded view}`` of the owner's current submission for the round
    (rolling-entry rounds record them at confirmation; other rounds have none). The
    submission is derived from the owner's entry - never supplied by a caller - and
    every row is joined back through submission and entry to ``user_id``."""
    rows = conn.execute(
        select(views_table)
        .select_from(
            views_table.join(submissions, submissions.c.id == views_table.c.submission_id).join(
                entries,
                and_(
                    entries.c.id == submissions.c.entry_id,
                    entries.c.round_id == submissions.c.round_id,
                    entries.c.user_id == submissions.c.user_id,
                ),
            )
        )
        .where(
            entries.c.user_id == user_id,
            entries.c.round_id == round_id,
            entries.c.state == "confirmed",
            entries.c.current_submission_id == submissions.c.id,
            submissions.c.user_id == user_id,
        )
        .order_by(views_table.c.position)
    ).all()
    out = {}
    for r in rows:
        out[int(r.position)] = {
            "view_kind": r.view_kind,
            "baseline_source": r.baseline_source,
            "methodology": r.methodology,
            "original_baseline": _pair(r.original_baseline_home, r.original_baseline_away),
            "original_baseline_identity": r.original_baseline_identity,
            "saved_goals": _pair(r.saved_goals_home, r.saved_goals_away),
            "latest_baseline": _pair(r.latest_baseline_home, r.latest_baseline_away),
            "latest_baseline_identity": r.latest_baseline_identity,
            "personal_probability": r.personal_prob,
            "fallback_probability": r.fallback_prob,
            "fallback_source": r.fallback_source,
            "recorded_at": r.created_at,
        }
    return out


def round_rules(conn: Connection, round_id: UUID):
    """CP9.7 Stage 3a: the round's versions and the deadline buffer of its own bound
    schedule (public data), as ``review.review_portfolio`` reads them."""
    return conn.execute(
        select(rounds.c.config_version, rounds.c.model_version, rounds.c.rules_version,
               round_schedules.c.deadline_buffer_minutes.label("buffer"))
        .select_from(rounds.join(round_schedules, round_schedules.c.id == rounds.c.schedule_id))
        .where(rounds.c.id == round_id)
    ).one()  # fmt: skip


def saved_draft(conn: Connection, user_id: UUID, round_id: UUID):
    """CP9.7 Stage 3a: the owner's saved draft row for the round (selections, version,
    saved time, the edition fingerprint it was saved against), or None."""
    return conn.execute(
        select(portfolio_drafts.c.selections, portfolio_drafts.c.version,
               portfolio_drafts.c.updated_at, portfolio_drafts.c.snapshot_fingerprint)
        .where(portfolio_drafts.c.user_id == user_id, portfolio_drafts.c.round_id == round_id)
    ).one_or_none()  # fmt: skip


def submission_states(conn: Connection, user_id: UUID, round_id: UUID) -> dict | None:
    """CP9.7 Stage 3a: the joint states recorded with the owner's current submission
    (derived through the owner's entry, as :func:`current_submission`)."""
    return conn.execute(
        select(submissions.c.states)
        .select_from(_owned_submission())
        .where(
            entries.c.user_id == user_id,
            entries.c.round_id == round_id,
            entries.c.state == "confirmed",
            entries.c.current_submission_id == submissions.c.id,
            submissions.c.user_id == user_id,
        )
    ).scalar_one_or_none()


def _pair(home, away) -> dict | None:
    if home is None or away is None:
        return None
    return {"home": home, "away": away}


__all__ = ["MAX_EDITIONS", "current_submission", "editions", "round_by_code", "round_rules",
           "saved_draft", "submission_states", "submission_views"]  # fmt: skip
