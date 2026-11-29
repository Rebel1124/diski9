"""Private portfolio drafts (Phase 6C.3, Stage C).

A draft is a participant's work in progress for one published round: an ordered
list of outcome keys ``{fixture_id, market, outcome}`` from that round's frozen
snapshot. It follows the participant across sessions and devices. It is never an
entry: confirmation (Stage E) re-validates everything from the snapshot.

Rules:

* the owner is always ``principal.user_id`` from the server session;
* every selection is checked against the frozen snapshot with the builder's
  own rules (``structured.selection_blocks``); an invalid save is refused as a
  whole, never truncated or repaired;
* optimistic concurrency: a save names the version it was based on; an older
  tab or device gets :class:`~.common.VersionConflict` with the latest saved
  draft and nothing is merged;
* a save that changes nothing writes nothing (retries and callback reruns);
* only while the round is open and before its deadline (database clock; a
  trigger enforces the same); afterwards the draft stays readable.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import NoResultFound

from diski9.challenge.config import REQUIRED_SELECTIONS, ChallengeConfig, get_config
from diski9.challenge.roundsheet import RoundSnapshot
from diski9.challenge.structured import SelectionBlock, assess_outcome, selection_blocks

from ..auth.permissions import Capability, Principal, authorize
from ..db import db_now, read_only, transaction
from ..db.schema import portfolio_drafts, rounds
from ..repositories import rounds as rounds_repo
from . import rolling, snapshots
from .common import (
    NotFound,
    RoundClosed,
    ValidationFailed,
    VersionConflict,
    Writer,
    map_db_errors,
    require_active,
    save_decision,
)

MAX_SELECTIONS = REQUIRED_SELECTIONS  # nine in every configuration (validated)

REASONS = {
    "malformed": "This selection could not be read.",
    "not_on_sheet": "This outcome is not in this round's frozen snapshot.",
    "duplicate": "This outcome is listed twice.",
    SelectionBlock.INELIGIBLE: "This outcome is not eligible in this round.",
    SelectionBlock.FIXTURE_TAKEN: "Another outcome from this match is already selected.",
    SelectionBlock.BUCKET_FULL: "That risk bucket is already full.",
    SelectionBlock.WOULD_BLOCK_COMPLETION: (
        "Adding this would make a full 4/3/2 portfolio impossible."
    ),
    "too_many": "A portfolio has at most nine predictions.",
}


@dataclass(frozen=True)
class DraftView:
    round_id: UUID
    selections: tuple[dict, ...]
    version: int  # 0 when nothing has been saved yet
    updated_at: datetime | None
    snapshot_fingerprint: str | None
    editable: bool

    @property
    def keys(self) -> list[str]:
        """Selections in the prototype's ``fixture|market|outcome`` form."""
        return [f"{s['fixture_id']}|{s['market']}|{s['outcome']}" for s in self.selections]


def parse_selections(raw: Iterable[Any]) -> list[dict]:
    """Normalise client input (dicts or ``fixture|market|outcome`` strings) into
    outcome keys. Only keys are kept: any odds, bucket or probability a client
    sends is ignored."""
    out, issues = [], []
    items = list(raw or [])
    for pos, item in enumerate(items):
        try:
            if isinstance(item, str):
                fid, market, outcome = item.split("|")
            else:
                fid, market, outcome = item["fixture_id"], item["market"], item["outcome"]
            if isinstance(fid, bool):
                raise ValueError
            fid = int(fid)
            if not (isinstance(market, str) and isinstance(outcome, str)) or fid <= 0:
                raise ValueError
            out.append({"fixture_id": fid, "market": market, "outcome": outcome})
        except (KeyError, TypeError, ValueError, AttributeError):
            issues.append({"position": pos, "reason": "malformed", "message": REASONS["malformed"]})
    if len(items) > MAX_SELECTIONS:
        issues.append({"position": None, "reason": "too_many", "message": REASONS["too_many"]})
    if issues:
        raise ValidationFailed("Some selections could not be saved.", issues)
    return out


def validate_selections(snap: RoundSnapshot, selections: list[dict], config: ChallengeConfig,
                        *, keep: set[tuple] | None = None):  # fmt: skip
    """The snapshot outcomes for ``selections``, checked in order with the
    builder's rules under the round's ``config`` (required: never a default);
    raises :class:`ValidationFailed` listing every problem.

    ``keep`` (rolling-entry drafts only, Phase 8 R4-C): the participant's already saved
    selections. One of them that is **temporarily unavailable** in the current edition
    (not offered, or not eligible at the latest prices) is kept as held: it stays in
    the draft, occupies its match, and takes no part in the bucket rules. A held
    selection is never confirmable (confirmation passes no ``keep`` and refuses it), and
    a new selection is never accepted this way. Likewise an already saved selection whose
    latest bucket no longer fits (a full bucket, or completion no longer possible) is kept
    rather than refusing the whole save, so the participant can repair the draft by
    ordinary removal and replacement. Without ``keep`` (every other caller) the rules are
    unchanged."""
    chosen, issues, seen, held = [], [], set(), set()
    for pos, s in enumerate(selections):
        key = (s["fixture_id"], s["market"], s["outcome"])
        o = snap.outcome(key)
        unavailable = o is None or not assess_outcome(o, snap.snapshot_at, config).eligible
        if key in seen:
            reason = "duplicate"
        elif keep is not None and int(key[0]) in held | {c.fixture_id for c in chosen}:
            reason = SelectionBlock.FIXTURE_TAKEN
        elif keep is not None and unavailable and key in keep:
            seen.add(key)
            held.add(int(key[0]))
            continue
        elif o is None:
            reason = "not_on_sheet"
        else:
            reason = selection_blocks(chosen, snap.outcomes, snap.snapshot_at, config).get(o.key)
            if (
                keep is not None
                and key in keep
                and reason in (SelectionBlock.BUCKET_FULL, SelectionBlock.WOULD_BLOCK_COMPLETION)
            ):
                # R4-C refinement: an already saved selection whose latest bucket no longer
                # fits (it returned in another bucket) stays, unchanged and unclassified by
                # us, so the participant can repair the portfolio one step at a time
                seen.add(key)
                held.add(int(key[0]))
                continue
        seen.add(key)
        if reason is None:
            chosen.append(o)
        else:
            issues.append(
                {
                    "position": pos,
                    "key": f"{key[0]}|{key[1]}|{key[2]}",
                    "reason": str(reason),
                    "message": REASONS[reason],
                }
            )
    if issues:
        raise ValidationFailed("Some selections are not valid for this round.", issues)
    return chosen


def _view(row, round_id: UUID, editable: bool) -> DraftView:
    if row is None:
        return DraftView(round_id, (), 0, None, None, editable)
    return DraftView(
        round_id,
        tuple(dict(s) for s in row.selections),
        row.version,
        row.updated_at,
        row.snapshot_fingerprint,
        editable,
    )


def _round(conn: Connection, round_id: UUID, *, for_share: bool):
    if for_share:
        try:
            return rounds_repo.lock_round_for_submission(conn, round_id)
        except NoResultFound as exc:
            raise NotFound("No such round.") from exc
    r = conn.execute(
        select(rounds.c.id, rounds.c.status, rounds.c.deadline_at).where(rounds.c.id == round_id)
    ).one_or_none()
    if r is None:
        raise NotFound("No such round.")
    return r


def ensure_before_deadline(conn: Connection, r) -> None:
    """``clock_timestamp()`` (not the transaction start), so a wait for another
    device's lock can never extend the window."""
    from sqlalchemy import text

    now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    if not _editable(r, now):
        raise RoundClosed("This round is closed; your saved draft can no longer change.")


def _editable(r, now) -> bool:
    return r.status == "open" and r.deadline_at is not None and now < r.deadline_at


def get_draft(engine: Engine, principal: Principal, round_id: UUID) -> DraftView:
    """The participant's saved draft for a published round (empty if none)."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    with read_only(engine) as conn:
        r = _round(conn, round_id, for_share=False)
        if r.status == "draft":
            raise NotFound("This round has not been published.")
        row = conn.execute(
            select(portfolio_drafts).where(
                portfolio_drafts.c.user_id == principal.user_id,
                portfolio_drafts.c.round_id == round_id,
            )
        ).one_or_none()
        return _view(row, round_id, _editable(r, db_now(conn)))


def save_draft(
    engine: Engine,
    principal: Principal,
    round_id: UUID,
    selections: Iterable[Any],
    *,
    expected_version: int,
    writer: Writer | None = None,
) -> DraftView:
    """Save the participant's draft (0–9 selections) if it is valid and still
    based on the latest saved version (or is a newer save from the tab that wrote
    it last; see :func:`~.common.save_decision`)."""
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    sels = parse_selections(selections)
    if isinstance(expected_version, bool) or not isinstance(expected_version, int):
        raise ValidationFailed("Missing draft version.", [{"reason": "version"}])
    uid = principal.user_id
    with map_db_errors(), transaction(engine) as conn:
        require_active(conn, uid)
        r = _round(conn, round_id, for_share=True)
        if not _editable(r, db_now(conn)):
            raise RoundClosed("This round is closed; your saved draft can no longer change.")
        # the latest edition (R2): a draft is validated against current prices; a saved
        # draft is never changed when a later edition omits one of its selections
        _, _, snap = snapshots.CACHE.current(conn, round_id)
        cfg, rules = conn.execute(
            select(rounds.c.config_version, rounds.c.rules_version).where(rounds.c.id == round_id)
        ).one()
        row = conn.execute(
            select(portfolio_drafts)
            .where(portfolio_drafts.c.user_id == uid, portfolio_drafts.c.round_id == round_id)
            .with_for_update()
        ).one_or_none()
        # R4-C: a rolling-entry draft keeps its saved, temporarily unavailable selections
        keep = None
        if rolling.is_rolling(rules):
            keep = {(int(x["fixture_id"]), x["market"], x["outcome"])
                    for x in (row.selections if row is not None else [])}  # fmt: skip
        validate_selections(snap, sels, get_config(cfg), keep=keep)
        ensure_before_deadline(conn, r)  # re-checked after every lock is held
        if row is not None and list(row.selections) == sels:
            return _view(row, round_id, True)  # nothing changed: no write
        decision = save_decision(row, expected_version, writer)
        if decision == "superseded":
            return _view(row, round_id, True)  # an older request from this tab: ignored
        if decision == "conflict":
            raise VersionConflict(
                "This draft was changed in another tab or on another device. "
                "Load the latest saved draft to continue.",
                _view(row, round_id, True),
            )
        if row is None:
            new = conn.execute(
                pg_insert(portfolio_drafts)
                .values(
                    user_id=uid,
                    round_id=round_id,
                    selections=sels,
                    snapshot_fingerprint=snap.fingerprint,
                    version=1,
                    writer_tab=writer.tab if writer else None,
                    writer_seq=writer.seq if writer else None,
                )
                .on_conflict_do_nothing()
                .returning(portfolio_drafts)
            ).one_or_none()
            if new is None:  # another device created it a moment ago
                latest = conn.execute(
                    select(portfolio_drafts).where(
                        portfolio_drafts.c.user_id == uid, portfolio_drafts.c.round_id == round_id
                    )
                ).one_or_none()
                raise VersionConflict(
                    "This draft was saved on another device a moment ago. "
                    "Load the latest saved draft to continue.",
                    _view(latest, round_id, True),
                )
            return _view(new, round_id, True)
        new = conn.execute(
            update(portfolio_drafts)
            .where(
                portfolio_drafts.c.user_id == uid,
                portfolio_drafts.c.round_id == round_id,
                portfolio_drafts.c.version == row.version,
            )
            .values(
                selections=sels,
                snapshot_fingerprint=snap.fingerprint,
                version=portfolio_drafts.c.version + 1,
                writer_tab=writer.tab if writer else None,
                writer_seq=writer.seq if writer else None,
            )
            .returning(portfolio_drafts)
        ).one()
        return _view(new, round_id, True)


def clear_draft(
    engine: Engine,
    principal: Principal,
    round_id: UUID,
    *,
    expected_version: int,
    writer: Writer | None = None,
) -> DraftView:
    """Empty the draft. The row and its version remain, so a version number is never
    reused by a later save (no lost update after a reset)."""
    return save_draft(
        engine, principal, round_id, [], expected_version=expected_version, writer=writer
    )
