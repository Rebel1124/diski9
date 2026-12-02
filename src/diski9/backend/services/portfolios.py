"""Confirmed portfolios of other participants: read-only, server-authorised (Phase 8
CP7.2). Specification: ``docs/architecture/phase8_cp7_design.md`` §7.2 to §7.6.

Every function here applies **every** rule on **every** request; the interface
hiding a link is never the control:

* **Viewer:** a signed-in, onboarded account whose database status is ``active``.
  Guests and inactive accounts see nothing (``PortfolioAccess("sign_in")``).
* **Round:** published, not ``draft`` or ``postponed``, in the requested stream, and
  Development only where development rounds are shown.
* **Closure:** the database clock has reached the round's **immutable** entry
  deadline (``rounds.deadline_at``, set once by the ``app.set_once`` trigger). Status
  alone never discloses anything, and per-fixture cutoffs never count as closure.
* **Eligibility (read at request time):** the owner is a computer opponent, or an
  active human whose sharing consent (``profiles.portfolio_sharing``, app_0012) is
  currently on, or the viewer. Suspended and deleted accounts are never shown.
  Revoking consent therefore hides current and historical portfolios at once.
* **References:** a keyed digest of the round and entry (``auth.crypto.derive`` with
  the application secret). It reveals no identifier, resolves only among that
  round's entries, and is not authorisation: a guessed or leaked reference passes the
  same checks.
* **Results:** settlement verdicts, returns, ranks and points appear only from a
  **published** score set, exactly as published (the entry settlement and verdicts of
  that publication's settlement run, never a later unpublished one).

Never returned: Your View adjustments, model or personal probabilities, submission
analytics, emails, user or entry IDs, or operational information. Names come from
the central name resolution (``accounts.leaderboard_identities``), so anonymity and
retroactive anonymity apply independently of sharing.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Connection, Engine, select, text

from ...challenge import opponents as opp
from ...challenge.config import get_config
from ..auth.accounts import LockedName, leaderboard_identities
from ..auth.crypto import constant_time_equal, derive
from ..auth.permissions import Capability, Principal, can
from ..db.schema import championship_series, rounds
from .common import NotFound, ServiceError
from .competition import ALLOCATION, stream_of

PURPOSE = "portfolio-ref"
REF_LENGTH = 20
HIDDEN_STATUSES = ("draft", "postponed")
OUTCOME_NAME = {
    "HOME": "Home win", "DRAW": "Draw", "AWAY": "Away win", "BTTS_YES": "BTTS: Yes",
    "BTTS_NO": "BTTS: No", "OVER_2_5": "Over 2.5 goals", "UNDER_2_5": "Under 2.5 goals",
}  # fmt: skip


class PortfolioAccess(ServiceError):
    """Access refused for the viewer (``sign_in``) or not yet allowed (``not_closed``)."""

    code = "portfolio_access"


# ------------------------------------------------------------------ records
@dataclass(frozen=True)
class ListedPortfolio:
    name: str
    computer: bool  # a computer opponent, from the server-side identity
    ref: str
    is_me: bool = False


@dataclass(frozen=True)
class ConfirmedList:
    """The unranked "Confirmed portfolios" list (after closure, before results)."""

    round_code: str
    stream: str
    items: tuple[ListedPortfolio, ...]  # eligible only, alphabetical
    entries: int  # all confirmed entries
    humans: int
    computers: int
    private: int  # confirmed human entries not shared with this viewer (count only)


@dataclass(frozen=True)
class Pick:
    position: int
    bucket: str  # A | B | C
    match: str
    market: str
    outcome: str  # participant-facing outcome name
    odds: Decimal  # locked reference odds
    verdict: str | None = None  # won | lost | void | pending (published results only)
    score: str | None = None


@dataclass(frozen=True)
class PublishedResult:
    revision: int
    under_review: bool  # reopened: last published, no longer definitive
    round_void: bool
    status: str  # ranked | void_refunded | round_void
    rank: int | None
    gross: Decimal
    net: Decimal
    recovered: bool
    points: int | None  # weekly points (competitive rounds)


@dataclass(frozen=True)
class Portfolio:
    round_code: str
    stream: str
    name: str
    computer: bool
    family: str | None
    strategy: str | None
    personality: str | None
    footnote: str | None
    is_me: bool
    submitted_at: datetime
    rolling: bool
    buckets: tuple[tuple[str, str, int], ...]  # (code, name, credits)
    nine_fold_credits: int
    total_credits: int
    picks: tuple[Pick, ...]
    result: PublishedResult | None  # only from a published score set


# ------------------------------------------------------------------ helpers
@contextmanager
def _snapshot(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as conn:
        conn = conn.execution_options(isolation_level="REPEATABLE READ")
        with conn.begin():
            conn.execute(text("SET TRANSACTION READ ONLY"))
            yield conn


def ref_for(secret: bytes, round_id: UUID, entry_id: UUID) -> str:
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("the application secret (DISKI9_APP_SECRET_KEY) is required")
    return derive(secret, PURPOSE, f"{round_id}:{entry_id}")[:REF_LENGTH]


def viewer_allowed(conn: Connection, viewer: Principal | None) -> UUID | None:
    """The viewer's user id when they may view portfolios (signed in, onboarded and
    active in the database now), else ``None``."""
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return None
    if not can(viewer, Capability.PERSIST_OWN_ANALYSIS):  # onboarded participant
        return None
    status = conn.execute(
        text("SELECT status FROM app.users WHERE id = :u"), {"u": viewer.user_id}
    ).scalar()
    return viewer.user_id if status == "active" else None


def _round(conn: Connection, round_id: UUID, stream: str | None, include_development: bool):
    r = conn.execute(select(rounds).where(rounds.c.id == round_id)).one_or_none()
    if (
        r is None
        or r.published_at is None
        or r.status in HIDDEN_STATUSES
        or (r.is_development and not include_development)
    ):
        raise NotFound("No such round.")
    series = conn.execute(
        select(championship_series.c.code).where(championship_series.c.id == r.series_id)
    ).scalar_one()
    s = stream_of(r.is_development, series)
    if stream is not None and s != stream:
        raise NotFound("No such round.")  # cross-stream requests resolve to nothing
    return r, s


def closed(conn: Connection, r) -> bool:
    """The entire entry window has closed: the database clock has reached the
    round's immutable deadline (never status alone, never a fixture cutoff)."""
    now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    return r.deadline_at is not None and now >= r.deadline_at


@dataclass(frozen=True)
class _Owner:
    entry_id: UUID
    user_id: UUID
    submission_id: UUID
    name: LockedName
    status: str
    sharing: bool


def _owners(conn: Connection, r) -> list[_Owner]:
    """Confirmed entries of the round with their owner's current account state. Before
    the lock job runs (status still ``open`` past the deadline) the current submission
    is the confirmed one (it can no longer change) and the name is what locking will
    record; afterwards the locked submission and the name recorded at lock."""
    pre_lock = r.status == "open"
    rows = conn.execute(
        text(
            "SELECT e.id, e.user_id, "
            + ("e.current_submission_id" if pre_lock else "e.locked_submission_id")
            + " AS sub, e.locked_at, e.public_name_at_lock, e.privacy_mode_at_lock, "
            "u.status, p.username, p.privacy_mode, coalesce(p.portfolio_sharing, false) "
            "AS sharing FROM app.entries e JOIN app.users u ON u.id = e.user_id "
            "LEFT JOIN app.profiles p ON p.user_id = e.user_id WHERE e.round_id = :r AND "
            + ("e.current_submission_id" if pre_lock else "e.locked_submission_id")
            + " IS NOT NULL ORDER BY e.id"
        ),
        {"r": r.id},
    ).all()
    out = []
    for x in rows:
        if pre_lock or x.public_name_at_lock is None:
            name = LockedName(x.user_id, r.deadline_at, x.username or "",
                              x.privacy_mode or "public")  # fmt: skip
        else:
            name = LockedName(x.user_id, x.locked_at, x.public_name_at_lock,
                              x.privacy_mode_at_lock)  # fmt: skip
        out.append(_Owner(x.id, x.user_id, x.sub, name, x.status, bool(x.sharing)))
    return out


def eligible(owner_status: str, sharing: bool, computer: bool, is_me: bool) -> bool:
    """The eligibility rule (§7.2), evaluated at read time."""
    if is_me:
        return True
    if owner_status != "active":  # suspended or deleted: never shown
        return False
    return computer or sharing


def board_refs(
    conn: Connection, round_id: UUID, rows: list[tuple[UUID, UUID]], viewer: Principal | None,
    secret: bytes | None,
) -> dict[UUID, str]:  # fmt: skip
    """Entry id -> portfolio reference for leaderboard rows (``(entry_id, user_id)``)
    whose portfolio the viewer may open now; empty for guests or without a secret.
    Used only for published boards, whose rounds are necessarily closed."""
    me = viewer_allowed(conn, viewer)
    if me is None or not secret or not rows:
        return {}
    from ..auth.accounts import computer_keys

    ids = list({u for _, u in rows})
    state = {
        x.id: (x.status, bool(x.sharing))
        for x in conn.execute(
            text(
                "SELECT u.id, u.status, coalesce(p.portfolio_sharing, false) AS sharing "
                "FROM app.users u LEFT JOIN app.profiles p ON p.user_id = u.id "
                "WHERE u.id = ANY(:ids)"
            ),
            {"ids": ids},
        )
    }
    comp = computer_keys(conn, ids)
    out = {}
    for entry_id, user_id in rows:
        status, sharing = state.get(user_id, ("deleted", False))
        if eligible(status, sharing, user_id in comp, user_id == me):
            out[entry_id] = ref_for(secret, round_id, entry_id)
    return out


# ------------------------------------------------------------------ services
def confirmed_list(
    engine: Engine, round_id: UUID, *, viewer: Principal | None, secret: bytes,
    stream: str | None = None, include_development: bool = False,
) -> ConfirmedList:  # fmt: skip
    """The unranked list of portfolios the viewer may open after the entire entry
    window closed: computer opponents, sharing humans and the viewer, alphabetically,
    with aggregate counts. No position, return, point or settlement information."""
    with _snapshot(engine) as conn:
        me = viewer_allowed(conn, viewer)
        if me is None:
            raise PortfolioAccess("Sign in to view confirmed portfolios.", code="sign_in")
        r, s = _round(conn, round_id, stream, include_development)
        if not closed(conn, r):
            raise PortfolioAccess("Portfolios are revealed after the entry deadline.",
                                  code="not_closed")  # fmt: skip
        owners = _owners(conn, r)
        idents = leaderboard_identities(conn, [o.name for o in owners])
        items, humans, computers, private = [], 0, 0, 0
        for o, ident in zip(owners, idents, strict=True):
            is_comp = ident.computer is not None
            computers += is_comp
            humans += not is_comp
            if eligible(o.status, o.sharing, is_comp, o.user_id == me):
                items.append(
                    ListedPortfolio(
                        ident.name, is_comp, ref_for(secret, r.id, o.entry_id), o.user_id == me
                    )
                )
            elif not is_comp:
                private += 1
        items.sort(key=lambda i: (i.name.casefold(), i.name))
        return ConfirmedList(r.code, s, tuple(items), len(owners), humans, computers, private)


def view(
    engine: Engine, round_id: UUID, ref: str, *, viewer: Principal | None, secret: bytes,
    stream: str | None = None, include_development: bool = False,
) -> Portfolio:  # fmt: skip
    """One confirmed portfolio by reference, after every check (see module doc)."""
    if not isinstance(ref, str) or len(ref) != REF_LENGTH:
        raise NotFound("This portfolio is not available.")
    with _snapshot(engine) as conn:
        me = viewer_allowed(conn, viewer)
        if me is None:
            raise PortfolioAccess("Sign in to view confirmed portfolios.", code="sign_in")
        r, s = _round(conn, round_id, stream, include_development)
        if not closed(conn, r):
            raise PortfolioAccess("Portfolios are revealed after the entry deadline.",
                                  code="not_closed")  # fmt: skip
        owner = None
        for o in _owners(conn, r):
            if constant_time_equal(ref_for(secret, r.id, o.entry_id), ref):
                owner = o
                break
        if owner is None:
            raise NotFound("This portfolio is not available.")
        ident = leaderboard_identities(conn, [owner.name])[0]
        is_me = owner.user_id == me
        if not eligible(owner.status, owner.sharing, ident.computer is not None, is_me):
            raise NotFound("This portfolio is not available.")  # same answer: no oracle
        sub = conn.execute(
            text("SELECT submitted_at, config_version, rules_version FROM app.submissions "
                 "WHERE id = :s"), {"s": owner.submission_id},
        ).one()  # fmt: skip
        sel = conn.execute(
            text(
                "SELECT ss.position, ss.fixture_id, ss.market, ss.outcome, ss.bucket, "
                "ss.consensus_odds, f.home_team, f.away_team FROM app.submission_selections ss "
                "LEFT JOIN app.snapshot_fixtures f ON f.snapshot_id = ss.snapshot_id "
                "AND f.fixture_id = ss.fixture_id WHERE ss.submission_id = :s "
                "ORDER BY ss.position"
            ),
            {"s": owner.submission_id},
        ).all()
        result, verdicts = _published(conn, r, owner.entry_id)
    picks = []
    for x in sel:
        v = verdicts.get((x.fixture_id, x.market, x.outcome), (None, None))
        picks.append(Pick(
            x.position, x.bucket,
            f"{x.home_team} v {x.away_team}" if x.home_team else f"Fixture {x.fixture_id}",
            x.market, OUTCOME_NAME.get(x.outcome, x.outcome), x.consensus_odds, v[0], v[1],
        ))  # fmt: skip
    cfg = get_config(sub.config_version)
    o = opp.BY_KEY.get(ident.computer) if ident.computer else None
    from . import rolling

    return Portfolio(
        round_code=r.code, stream=s, name=ident.name, computer=o is not None,
        family=o.family if o else None, strategy=o.strategy if o else None,
        personality=o.personality if o else None, footnote=opp.FOOTNOTE if o else None,
        is_me=is_me, submitted_at=sub.submitted_at, rolling=rolling.is_rolling(r.rules_version),
        buckets=tuple((b.code, b.name, b.credits) for b in cfg.buckets),
        nine_fold_credits=cfg.nine_fold_credits, total_credits=cfg.total_credits,
        picks=tuple(picks), result=result,
    )  # fmt: skip


def _published(conn: Connection, r, entry_id: UUID):
    """(published result, {(fixture, market, outcome): (verdict, score)}) from the
    round's latest **published** score set, or (None, {}) before publication."""
    if r.status not in ("final", "settling"):
        return None, {}
    ss = conn.execute(
        text("SELECT id, revision, run_id, kind FROM app.score_sets WHERE round_id = :r "
             "ORDER BY revision DESC LIMIT 1"), {"r": r.id},
    ).one_or_none()  # fmt: skip
    if ss is None:
        return None, {}
    row = conn.execute(
        text("SELECT * FROM app.round_scores WHERE score_set_id = :s AND entry_id = :e"),
        {"s": ss.id, "e": entry_id},
    ).one_or_none()
    if row is None:
        return None, {}
    round_void = ss.kind == "void" or row.status == "round_void"
    refunded = round_void or row.status == "void_refunded"
    result = PublishedResult(
        revision=ss.revision, under_review=r.status == "settling", round_void=round_void,
        status=row.status, rank=row.rank, gross=row.gross,
        net=Decimal("0.00") if refunded else row.gross - ALLOCATION,
        recovered=bool(row.recovered) and not refunded,
        points=row.points if ss.kind == "championship" else None,
    )  # fmt: skip
    legs = conn.execute(
        text(
            "SELECT legs FROM app.entry_settlements WHERE entry_id = :e AND run_id <= :run "
            "ORDER BY revision DESC LIMIT 1"
        ),
        {"e": entry_id, "run": ss.run_id},
    ).scalar()
    scores = {
        (x.fixture_id, x.market, x.outcome): (x.evidence or {}).get("score")
        for x in conn.execute(
            text(
                "SELECT DISTINCT ON (fixture_id, market, outcome) fixture_id, market, outcome, "
                "evidence FROM app.selection_verdicts WHERE round_id = :r AND run_id <= :run "
                "ORDER BY fixture_id, market, outcome, revision DESC"
            ),
            {"r": r.id, "run": ss.run_id},
        )
    }
    verdicts = {}
    for leg in (legs or {}).get("legs", []):
        k = (leg["fixture_id"], leg["market"], leg["outcome"])
        verdicts[k] = (leg["verdict"], scores.get(k))
    return result, verdicts


def round_for_code(
    engine: Engine, code: str, *, stream: str, include_development: bool = False
) -> UUID | None:
    """The round with this code in the stream (visible rounds only), or ``None``."""
    with _snapshot(engine) as conn:
        rid = conn.execute(select(rounds.c.id).where(rounds.c.code == code)).scalar()
        if rid is None:
            return None
        try:
            _round(conn, rid, stream, include_development)
        except NotFound:
            return None
        return rid


__all__ = [
    "ConfirmedList",
    "ListedPortfolio",
    "Pick",
    "Portfolio",
    "PortfolioAccess",
    "PublishedResult",
    "board_refs",
    "closed",
    "confirmed_list",
    "eligible",
    "ref_for",
    "round_for_code",
    "view",
    "viewer_allowed",
]
