"""The web side of Lucy's Your View proposals (CP9.7 Stage 2c). It lives in the app
layer, never in ``diski9.lucy``: Lucy's runtime imports no Your View writer.

``YourViewDesk`` turns the owner's request ("apply your research", "use what we agreed")
into a proposal card and, on the owner's explicit approval, applies it:

* **Propose** (read-only): resolve the source from the stored records, check the live
  baseline (``lucy_proposal``), read the saved Your View and build the
  deterministic preview. An applicable, non-empty proposal gets a signed confirmation
  (``confirm`` action ``your_view``) bound to the exact proposal; changing the selection
  or an acknowledgement rebuilds it on the server and issues a new one.
* **Genuine invalidation (T-2, D-1).** Per owner and match there is one proposal that may
  still be applied. Issuing a proposal supersedes the previous one; cancelling, applying
  or refusing as stale closes it. An older confirmation is refused even though its own
  signature and binding are still valid. Ordinary conversation does not touch it. To
  apply, the book must be ``SharedProposalBook`` (``app_0016``), read and consumed under
  a row lock inside the application transaction, so every web worker agrees; the
  process-local ``ProposalBook`` serves previews only.
* **Apply.** Only through ``backend.services.your_view_apply``: one transaction that
  locks the current proposal, the Your View row and the source's run row, re-reads the
  source through the same transaction, recomputes the preview, writes with the existing
  ``write_in``, inserts the durable approval record and consumes the proposal. Applying
  needs the durable recorder, the shared book and the source lock (Stage 2c+); without
  any of them the card says applying is not available and nothing can be written.
* **Replay.** A repeated or interrupted approval returns its original receipt (by nonce,
  the owner's own record, matching this token's match and preview), also after expiry;
  never inferred from current values, and never a second write.

No paid call, no research write, no selection, betslip or portfolio write.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from diski9.backend.repositories import ambient
from diski9.backend.repositories import your_view_approvals as approvals
from diski9.backend.services import your_view as yv
from diski9.backend.services import your_view_apply as apply_svc
from diski9.backend.services.common import ServiceError, VersionConflict
from diski9.lucy import confirm

from . import lucy_proposal as yp

OUTCOMES = {
    "applied": "Your View is updated. Open the Match Lab to see it.",
    "repeated": "These changes were already applied to Your View. Open the Match Lab to see "
    "your current view.",
    "unavailable": "Applying Lucy's proposals to Your View isn't switched on yet. You can "
    "enter these values in the Match Lab yourself.",
    "superseded": "This proposal has been replaced by a newer one, so nothing was saved.",
    "expired": "This proposal has expired, so nothing was saved. Ask Lucy for a fresh one.",
    "stale": "Your View, the research or the starting point changed after this proposal "
    "was prepared, so nothing was saved. Ask Lucy for a fresh preview.",
    "acknowledge": "Tick the confirmation above before applying.",
    "invalid": "This proposal can't be used, so nothing was saved.",
    "context_changed": "The match changed on screen, so nothing was saved.",
    "cancelled": "Nothing was saved.",
}


class ProposalBook:
    """The proposal that may still be applied, per (owner, match): T-2 invalidation, held
    in THIS process only. Used where applying is unavailable (previews only); it never
    enables applying (``shared`` is false), because a second web worker would not see it.
    Applying needs ``SharedProposalBook`` (D-1, ``app_0016``)."""

    shared = False

    def __init__(self):
        self._lock = threading.Lock()
        self._current: dict = {}

    def issue(self, user_id, fixture_id, nonce: str) -> None:
        with self._lock:
            self._current[(str(user_id), int(fixture_id))] = nonce

    def is_current(self, user_id, fixture_id, nonce: str) -> bool:
        with self._lock:
            return self._current.get((str(user_id), int(fixture_id))) == nonce

    def verdict(self, user_id, fixture_id, nonce: str) -> str | None:
        return None if self.is_current(user_id, fixture_id, nonce) else "superseded"

    def retire(self, user_id, fixture_id, nonce: str) -> bool:
        """Retire ``nonce`` if it is still the current one (exactly one caller wins)."""
        with self._lock:
            key = (str(user_id), int(fixture_id))
            if self._current.get(key) != nonce:
                return False
            del self._current[key]
            return True


@dataclass
class YourViewDesk:
    engine: object  # the application database (Your View)
    live: Callable[[int], yp.LiveBaseline | None]  # the live baseline from current data
    recorder: object = None  # Stage 2c+ durable approval record; None: not available
    # how the saved view is read for a preview (default: the Your View service; offline
    # tests may supply a reader, never a writer)
    view_reader: Callable | None = None
    book: object = field(default_factory=ProposalBook)  # SharedProposalBook to apply
    # the source lock taken inside the application transaction (Stage 2c+): the run row,
    # which every research and discussion writer also locks
    source_lock: Callable | None = approvals.lock_run

    @property
    def available(self) -> bool:
        """Applying needs all three Stage 2c+ pieces; any missing one fails closed."""
        return (self.recorder is not None and getattr(self.book, "shared", False)
                and self.source_lock is not None)  # fmt: skip

    # ------------------------------------------------------------------ sources
    @staticmethod
    def _source(principal, owner, research, judge, fixture_id, kind, values=None):
        """``(source, run, discussion snapshot hash)`` from the stored records (C1: the
        owner's own values, with no research run and no discussion)."""
        if kind not in yp.SOURCES:
            raise yp.Refused("invalid_value")
        if kind == "owner":
            return yp.owner_source(values), None, None
        run = research.latest_sealed(owner, fixture_id)
        problems = research._svc(owner).verify(run.id) if run is not None else []
        thread, running, accepted = None, False, None
        if run is not None and judge is not None:
            try:
                thread = judge.thread(principal, owner, run.id)
            except Exception:  # noqa: BLE001 - an unverifiable thread is never a source
                thread = None
                if kind == "discussed":
                    raise yp.Refused("not_verified") from None
            st = judge.status(owner, run.id) if run is not None else None
            running = bool(st and st.get("running"))
            if kind in ("research", "original") and thread is not None:
                try:  # Option B: Lucy's current assessment includes accepted reassessments
                    accepted = judge.accepted_position(principal, owner, run.id)
                except Exception:  # noqa: BLE001 - never apply an unverifiable position
                    raise yp.Refused("not_verified") from None
        if kind == "discussed":
            src = yp.judgement_source(run, problems, thread, running=running)
        else:
            src = yp.research_source(kind, run, problems, accepted)
        jh = ((thread or {}).get("current_snapshot") or {}).get("snapshot_hash")
        return src, run, jh

    # ------------------------------------------------------------------ propose
    def propose(self, principal, owner, research, judge, fixture_id: int, args: dict, *,
                reply_seq: int, selected=None, acks=None) -> dict:  # fmt: skip
        """A card for the owner's request; never writes anything."""
        args = {"source": args.get("source"), "areas": list(args.get("areas") or ()),
                "side": args.get("side"), "values": args.get("values")}  # fmt: skip
        card = {"fixture_id": int(fixture_id), "args": args, "reply_seq": int(reply_seq),
                "token": None, "nonce": None, "proposal": None, "refused": None,
                "message": None, "available": self.available, "outcome": None,
                "selected": None if selected is None else [list(x) for x in selected],
                "acks": dict(acks or {})}  # fmt: skip
        try:
            src, run, jh = self._source(principal, owner, research, judge, fixture_id,
                                        args["source"], args["values"])  # fmt: skip
            live = self.live(int(fixture_id))
            if src.origin == "owner":  # C1: the live starting point only, no research
                if live is None:
                    raise yp.Refused("no_live_baseline")
            else:
                yp.check_baseline(run, live)
            view = (self.view_reader or yv.get_your_view)(self.engine, principal, live.context)
            if view.status == yv.PRESERVED:
                raise yp.Refused("view_preserved")
            if view.status == yv.INCOMPATIBLE:
                raise yp.Refused("view_incompatible")
            p = yp.build(src, live, view.state, view.version, areas=args["areas"] or None,
                         side=args["side"], selected=selected, acks=acks,
                         discussion_hash=jh)  # fmt: skip
        except yp.Refused as exc:
            card["refused"], card["message"] = exc.code, exc.message
            return card
        card["proposal"] = p.record()
        card["teams"] = {"home": live.home, "away": live.away}
        if not p.noop:
            tok = confirm.mint(act="your_view", user_id=principal.user_id,
                               fixture_id=int(fixture_id), reply_seq=int(reply_seq),
                               run_id=run.id if run is not None else None,
                               thread_id=src.thread_id, bind=p.binding())  # fmt: skip
            claims = confirm.verify(tok, user_id=principal.user_id)
            card["token"], card["nonce"] = tok, claims["n"]
            self.book.issue(principal.user_id, fixture_id, claims["n"])
        return card

    # -------------------------------------------------------------------- apply
    def apply(self, principal, owner, research, judge, token: str, *,
              shown: dict | None = None) -> dict:  # fmt: skip
        """Apply an approved proposal, or say why nothing was saved. ``shown``: the market
        figures shown with the proposal (T-1: material changes are disclosed on the
        receipt; they never change what is saved)."""

        def out(key, **kw):
            return {"outcome": key, "message": OUTCOMES[key], **kw}

        try:  # the owner and the signature first; expiry is checked below
            c = confirm.verify(token, user_id=principal.user_id, now=0)
        except confirm.TokenInvalid:
            return out("invalid")
        if c["act"] != "your_view":
            return out("invalid")
        fid, x, nonce = c["f"], c["x"], c["n"]

        def replay():
            """B.2 step 1 / B.3: the original receipt of THIS approval (authenticated
            owner, authentic token, the owner's own record by nonce, and the record must
            be the one this token approved); never inferred from current values."""
            if self.recorder is None:
                return None
            got = self.recorder.receipt(principal, nonce)
            if got is None:
                return None
            if got.get("fixture_id") != int(fid) or got.get("preview_hash") != x["pv"]:
                return out("invalid")
            return out("repeated", receipt=got, repeated=True)

        found = replay()
        if found is not None:
            return found
        owner_src = x["src"].get("origin") == "owner"  # C1: no application record
        if not self.available:
            return out("unavailable")
        try:
            confirm.verify(token, user_id=principal.user_id)
        except confirm.TokenInvalid:
            return out("expired")
        why = self.book.verdict(principal.user_id, fid, nonce)
        if why is not None:
            # early answer (the transaction checks again); a duplicate of an approval
            # applied a moment ago still gets its original receipt
            if why == "consumed" and owner_src:  # C1: the owner's values, applied once
                return out("repeated")
            return replay() or out(why if why in OUTCOMES else "invalid")
        src_kind = x["src"]["kind"]
        needs = x.get("ack") or {}
        slots = [(k, s) for k, s, _ in x["slots"]]
        live = self.live(fid)
        if live is None or live.stamp != x["stamp"] or live.params_hash != x["params"]:
            self.book.retire(principal.user_id, fid, nonce)
            return out("stale", reason="baseline")
        seen: dict = {}
        record = {"fixture_id": fid, "source": x["src"], "baseline_stamp": x["stamp"],
                  "baseline_state": live.state, "params": x["params"],
                  "preview_hash": x["pv"], "acks": needs}  # fmt: skip

        def recheck(conn):
            # inside the application transaction: lock the source's run row first (every
            # revision and discussion writer conflicts with it), then read the source
            # through this same transaction
            if owner_src:  # C1: the owner's own values, bound in the approval itself
                src = yp.owner_source(x.get("vals"))
                if src.ident() != x["src"]:
                    raise yp.Refused("stale_source")
                seen["src"], seen["jh"] = src, None
                return
            self.source_lock(conn, x["src"]["run"], user_id=principal.user_id)
            with ambient.using(conn):
                src, run, jh = self._source(principal, owner, research, judge, fid, src_kind)
            if src.ident() != x["src"] or jh != x["jh"]:
                raise yp.Refused("stale_source")
            yp.check_baseline(run, live)
            seen["src"], seen["jh"] = src, jh

        def rebuild(current):
            p = yp.build(seen["src"], live, current, x["ver"], areas=sorted({k for k, _ in slots}),
                         selected=slots, acks=needs, discussion_hash=seen["jh"])  # fmt: skip
            if p.missing_acks:
                raise apply_svc.ApplyRefused("acknowledgement")
            if p.binding()["slots"] != x["slots"]:
                raise apply_svc.ApplyRefused("preview")
            seen["p"] = p
            record["slots_before_after"] = [(r["key"], r["side"], r["before"], r["after"])
                                            for r in p.rows if r["selected"]]  # fmt: skip
            return p.target, p.preview_hash

        def refused(reason):
            found = replay()  # B.3: the same approval applied by another request
            if found is not None:
                return found
            if reason in ("superseded", "expired", "cancelled"):
                return out(reason)
            if reason == "consumed":  # C1: single use is the consumed proposal itself
                return out("repeated") if owner_src else out("invalid")
            self.book.retire(principal.user_id, fid, nonce)
            return out("stale", reason=reason)

        try:
            done = apply_svc.apply(
                self.engine, principal, live.context, nonce=nonce,
                expected_version=x["ver"], expected_state_hash=x["sh"],
                expected_preview=x["pv"], rebuild=rebuild, recheck=recheck,
                recorder=None if owner_src else self.recorder, proposals=self.book,
                record=record, state_hash=yp.digest, record_application=not owner_src,
            )  # fmt: skip
        except apply_svc.ApplyUnavailable:
            return out("unavailable")
        except apply_svc.ApplyRefused as exc:
            if exc.reason == "acknowledgement":
                return out("acknowledge")
            return refused(exc.reason)
        except (yp.Refused, VersionConflict) as exc:
            return refused(getattr(exc, "code", "version"))
        except ambient.AmbientMismatch:
            return out("unavailable")
        except ServiceError as exc:
            return {"outcome": "refused", "message": exc.message}
        p = seen["p"]
        return out("applied", receipt={
            "version_before": done.version_before,
            "version_after": done.version_after,
            "goals": p.goals["after"],
            "slots": x["slots"],
            "market_notes": yp.market_changes(shown, p.comparisons),
            "market_as_of": (p.comparisons or {}).get("as_of"),
        })  # fmt: skip


__all__ = ["OUTCOMES", "ProposalBook", "YourViewDesk"]
