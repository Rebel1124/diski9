"""Lucy's research desk: Analyse Match over the accepted research services (CP9.6-E).

A thin, owner-scoped facade; it adds no research logic of its own:

* **Reuse first.** ``overview`` reports the newest eligible sealed run
  (``research_service.reuse.reuse_candidate``: same owner, fixture, kickoff, baseline,
  provenance and inputs, at most six hours old) and the newest sealed run of any age.
  An eligible run is opened, never silently replaced, and fresh research is always
  still available.
* **One explicit confirmation.** ``start`` refuses unless the owner confirmed, refuses
  when the remaining allowance cannot cover the investigation's reservation, and runs
  the production ``investigate`` workflow (reservation under the ledger lock,
  authorisation before dispatch, validation, sealing, settlement exactly once) on a
  background thread with a cancel token. No automatic retry.
* **Progress and cancellation.** ``progress`` reports elapsed time and the run status;
  ``cancel`` sets the token (the worker stops at its next checkpoint and the run is
  settled ``cancelled``).
* **Findings.** ``view`` builds the football-first view from the read-only
  ``research.summary/1`` (seal, input and revision chain verified first) and the
  deterministic recalculation (``match_research.calculation.preview``: Goal Model
  markets only). State C stays qualitative: no values, finals or probabilities.
* **Collaboration.** Revisions are decided only by the owner (``decide_revision``); the
  structured discussion, Lucy's assessments and the owner's agreement live in
  ``lucy.collaboration`` (the accepted collaboration service, persisted).

Nothing here writes Your View, selections, entries or portfolios (CP9.7).
"""

from __future__ import annotations

import contextlib
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from diski9.match_research import calculation
from diski9.match_research.framework import CATEGORY_KEYS, CONTEXT_KEY
from diski9.match_research.lifecycle import (
    LifecycleError,
    ResearchService,
    RevisionRejected,
    methodology_version,
)
from diski9.research_providers import pricing
from diski9.research_providers.workers import CancelToken
from diski9.research_service import reuse
from diski9.research_service.investigate import ASSISTANT, investigate
from diski9.research_service.settings import TrustedOwner

from . import recovery_view

ALL_KEYS = (CONTEXT_KEY, *CATEGORY_KEYS)


class RevisionSuperseded(LifecycleError):
    """A legacy conversation revision: decline-only (Option B, D-4)."""


AREAS = {
    "squad": "Squad & Availability",
    "fitness": "Fitness & Scheduling",
    "tactics": "Tactics & Management",
    "conditions": "Match Conditions & Motivation",
    "context": "Match Context",
}
MECHANISMS = {
    "availability_quality": "a key player's availability",
    "lineup_change": "expected line-up changes",
    "fatigue_rotation": "fatigue and rotation",
    "schedule_travel": "schedule and travel",
    "managerial_change": "a managerial change",
    "tactical_setup": "tactical set-up",
    "style_matchup": "how the styles match up",
    "weather_pitch": "weather and pitch",
    "venue": "the venue",
    "motivation": "motivation",
    "form_trend": "recent form",
    "standings_context": "the league situation",
    "head_to_head": "head-to-head history",
}


def anchor_label(view: dict) -> str:
    """The research a view rests on, in the same words everywhere (findings, Match
    Reference, conversation): the original sealed research or an approved revision."""
    a = view.get("anchor") or {}
    if a.get("kind") == "revision":
        return f"Approved revision {a.get('seq')}"
    return "Original research"


def _when(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value:
        try:
            return _when(datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


MESSAGES = {
    "not_confirmed": "Please confirm before Lucy starts a new investigation.",
    "already_running": "Lucy is already researching this match.",
    "insufficient_allowance": "The AI allowance left this month can't cover a new "
    "investigation (up to US${needed:.2f}).",
    "budget": "This month's AI allowance can't cover a new investigation.",
    "provider_busy": "Lucy is busy with another request. Try again in a moment.",
    "fixture_not_eligible": "This match can't be researched now (for example, it has kicked off).",
    "not_authorised": "Research is available to the owner only.",
    "cancelled": "Research stopped. Nothing was recorded as findings.",
    "failed": "Lucy couldn't complete the research. Your allowance was charged only for "
    "what was used; you can try again.",
    "rejected": "Lucy's findings didn't pass the research checks, so they weren't "
    "accepted. You can try again.",
}


# CP9.7 Stage 2a (T-4): the research instructions changed (methodology version), so earlier
# runs are not reusable as fresh research under the existing reuse contract. They stay
# sealed, viewable and discussable; nothing starts new paid research automatically.
EARLIER_INSTRUCTIONS_NOTE = (
    "This research was prepared under Lucy's earlier research instructions, so it can't be "
    "reused as a fresh investigation. It is still here to view and discuss at no cost, and "
    "it is unchanged. New research runs only if you start it."
)


def reserved_usd() -> Decimal:
    return pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)[1]


@dataclass
class Job:
    fixture_id: int
    started_at: datetime
    token: CancelToken = field(default_factory=CancelToken)
    thread: threading.Thread | None = None
    result: object = None
    error: str | None = None

    @property
    def done(self) -> bool:
        return self.thread is not None and not self.thread.is_alive()


class ResearchDesk:
    def __init__(self, runtime, *, run_in_thread: bool = True):
        self.rt = runtime
        self.run_in_thread = run_in_thread
        self._jobs: dict[tuple[str, int], Job] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _check(owner) -> TrustedOwner:
        if not isinstance(owner, TrustedOwner):
            raise TypeError("research needs a server-established TrustedOwner")
        return owner

    def _svc(self, owner) -> ResearchService:
        return ResearchService(self.rt.repo_for(owner))

    def _own_run(self, owner, run_id: str):
        run = self._svc(owner).repo.get(run_id)
        if run.user_id != owner.user_id or run.assistant != ASSISTANT:
            raise LifecycleError("not this owner's research")
        return run

    def latest_sealed(self, owner, fixture_id: int):
        repo = self.rt.repo_for(owner)
        runs = [r for r in repo.runs_for_fixture(owner.user_id, ASSISTANT, int(fixture_id))
                if r.sealed]  # fmt: skip
        runs.sort(key=lambda r: r.completed_at or r.requested_at, reverse=True)
        return runs[0] if runs else None

    def sealed_run_ids(self, owner, fixture_id: int) -> list[str]:
        """Every sealed research run of this owner for the fixture (newest first)."""
        owner = self._check(owner)
        repo = self.rt.repo_for(owner)
        runs = [r for r in repo.runs_for_fixture(owner.user_id, ASSISTANT, int(fixture_id))
                if r.sealed]  # fmt: skip
        runs.sort(key=lambda r: r.completed_at or r.requested_at, reverse=True)
        return [r.id for r in runs]

    def researched_since(self, owner, since) -> dict[int, datetime]:
        """Fixtures with completed research since ``since`` (fixture -> completion time);
        a light read, no records loaded, no charge."""
        owner = self._check(owner)
        repo = self.rt.repo_for(owner)
        return repo.researched_fixtures(owner.user_id, ASSISTANT, since)

    # ----------------------------------------------------------------- overview
    def overview(self, owner, fixture_id: int) -> dict:
        """What the research card shows: a running job, the newest sealed run and the
        reuse option (no provider call, no charge)."""
        owner = self._check(owner)
        fid = int(fixture_id)
        job = self._jobs.get((owner.user_id, fid))
        running = job is not None and not job.done
        latest = self.latest_sealed(owner, fid)
        cand, why = None, []
        if not running:
            try:
                res = reuse.reuse_candidate(self.rt, owner=owner, fixture_id=fid)
                cand = res.candidate
                if latest is not None:
                    why = dict(res.ineligible).get(latest.id) or []
            except Exception:  # noqa: BLE001 - reuse is an option, never blocking
                cand = None
        return {
            "running": running,
            "job": self.progress(owner, fid) if job else None,
            "latest_run_id": latest.id if latest else None,
            "latest_at": latest.completed_at if latest else None,
            "latest_accepted": bool(
                latest and latest.outcome is not None and latest.outcome.kind.endswith("accepted")
            ),  # fmt: skip
            "reuse": cand,
            # T-4 transparency: why the saved research is not reusable as fresh research
            # when the reason is the changed instructions (display only; nothing starts)
            "reuse_note": EARLIER_INSTRUCTIONS_NOTE if "methodology_changed" in why else None,
            "reserved_usd": reserved_usd(),
        }

    # -------------------------------------------------------------------- start
    def start(self, owner, fixture_id: int, *, confirmed: bool, remaining_usd=None,
              exclusive: bool = False, on_done=None) -> str:  # fmt: skip
        """Start a fresh paid investigation after the owner's explicit confirmation.
        Returns ``started`` or a refusal reason (see ``MESSAGES``).

        CP9.8 Stage D: ``exclusive`` passes the existing final execution gate to
        ``investigate`` (refused under the budget lock if the owner has any running research
        row, in any process); ``on_done(outcome)`` is told the terminal outcome (the
        completion announcement), after the result is stored."""
        owner = self._check(owner)
        fid = int(fixture_id)
        if not confirmed:
            return "not_confirmed"
        if remaining_usd is not None and Decimal(str(remaining_usd)) < reserved_usd():
            return "insufficient_allowance"
        with self._lock:
            job = self._jobs.get((owner.user_id, fid))
            if job is not None and not job.done:
                return "already_running"
            job = Job(fid, self.rt.clock())
            self._jobs[(owner.user_id, fid)] = job

        def work():
            try:
                job.result = investigate(self.rt, owner=owner, fixture_id=fid,
                                         origin="button", cancel=job.token,
                                         exclusive=exclusive)  # fmt: skip
            except Exception as exc:  # noqa: BLE001 - shown as a failure, never raised
                job.error = type(exc).__name__
            if on_done is not None:
                with contextlib.suppress(Exception):  # an announcement only
                    on_done(self._outcome(job))

        job.thread = threading.Thread(target=work, name=f"lucy-research-{fid}", daemon=True)
        job.thread.start()
        if not self.run_in_thread:
            job.thread.join()
        return "started"

    def progress(self, owner, fixture_id: int) -> dict | None:
        owner = self._check(owner)
        job = self._jobs.get((owner.user_id, int(fixture_id)))
        if job is None:
            return None
        elapsed = max(0.0, (self.rt.clock() - job.started_at).total_seconds())
        if not job.done:
            # The research worker reports no reliable stages to the workspace, so the
            # interface shows a plain indicator (elapsed time and Stop) and never implies
            # that particular areas have been checked (CP9.6-F requirement E).
            return {"status": "running", "elapsed_s": elapsed,
                    "cancelling": job.token.cancelled}  # fmt: skip
        return {"status": self._outcome(job), "run_id": self._run_id(job), "elapsed_s": elapsed}

    @staticmethod
    def _run_id(job: Job):
        r = job.result
        return r.run.id if r is not None and getattr(r, "run", None) is not None else None

    @staticmethod
    def _outcome(job: Job) -> str:
        r = job.result
        if job.error or r is None:
            return "failed"
        if r.status == "refused" and r.reason == "running_research_present":
            return "already_running"  # CP9.8 Stage D: the exclusive gate (another run)
        if r.status == "refused":
            return "budget" if r.reason in ("budget", "monthly_ceiling") else (
                "provider_busy" if r.reason == "provider_busy" else
                "cancelled" if r.reason == "cancelled" else "failed")  # fmt: skip
        if r.status == "unavailable":
            return "fixture_not_eligible"
        run = r.run
        if run is None or run.status != "succeeded":
            return (
                "cancelled"
                if (r.worker_status == "cancelled" or (run and run.status == "cancelled"))
                else "failed"
            )
        if run.outcome is None or not run.outcome.kind.endswith("accepted"):
            return "rejected"
        return "completed"

    def cancel(self, owner, fixture_id: int) -> bool:
        owner = self._check(owner)
        job = self._jobs.get((owner.user_id, int(fixture_id)))
        if job is None or job.done:
            return False
        job.token.cancel()
        return True

    # --------------------------------------------------------------------- view
    def view(self, owner, run_id: str) -> dict:
        """The football-first findings view of one of this owner's sealed runs."""
        owner = self._check(owner)
        run = self._own_run(owner, run_id)
        svc = self._svc(owner)
        s = svc.research_summary(run.id)
        if not s.get("authoritative", False):
            return {
                "available": False,
                "reason": "integrity",
                "message": "These findings could not be verified, so they are not shown.",
            }
        state = s["state"]
        orig = s.get("original_research") or {}
        cur = s.get("current") or {}
        ev_index = s.get("evidence_index") or {}
        factors = []
        for key in ALL_KEYS:
            c = (cur.get("adjustments") or {}).get(key) or (cur.get("qualitative") or {}).get(key)
            if not c:
                continue
            for idx, eff in enumerate(c.get("effects") or []):
                ev = [self._evidence(ev_index, run, i) for i in eff.get("evidence_ids") or []]
                factors.append({
                    "area": AREAS.get(key, key),
                    "category": key,
                    # the effect's reference in the current anchor (Stage 3 drafts)
                    "ref": f"categories.{key}.effects[{idx}]",
                    "event_key": next((e.get("event_key") for e in ev if e), None),
                    "side": eff["side"],
                    "value": eff.get("value"),
                    "direction": c.get(f"direction_{eff['side']}"),
                    "mechanism": MECHANISMS.get(eff.get("mechanism"), eff.get("mechanism")),
                    "rationale": c.get("rationale"),
                    "evidence": [e for e in ev if e],
                })  # fmt: skip
        # every evidence item of this run that is still listed (recovery's exclusions
        # never are), for presenting the ids cited in the sealed prose as source links
        # (CP9.6 enhancement F; display only - the records are not changed)
        rec_view = (recovery_view.view(run.record.get("recovery"), run.record.get("excluded"))
                    if isinstance(run.record, dict) else None)  # fmt: skip
        gone = {x["id"] for x in (rec_view or {}).get("excluded") or []}
        listed = [e.get("id") for e in ((run.record.get("proposal") or {}).get("evidence") or [])
                  if isinstance(e, dict)] if isinstance(run.record, dict) else []  # fmt: skip
        listed += list(ev_index) if isinstance(ev_index, dict) else []
        evidence_refs = {i: e for i in dict.fromkeys(listed)
                         if isinstance(i, str) and i not in gone
                         and (e := self._evidence(ev_index, run, i))}  # fmt: skip
        published = [w for f in factors for e in f["evidence"]
                     if (w := _when(e.get("published_at"))) is not None]  # fmt: skip
        source = cur.get("source", "original")
        quiet = [AREAS[k] for k in ALL_KEYS
                 if not any(f["area"] == AREAS[k] for f in factors)]  # fmt: skip
        out = {
            "available": True,
            "run_id": run.id,
            "state": state,
            "summary": orig.get("summary"),
            "uncertainty": orig.get("uncertainty"),
            "factors": factors,
            # the sealed recovery record, explained (presentation only; nothing rewritten)
            "recovery": rec_view,
            "evidence_refs": evidence_refs,
            "nothing_material": quiet,
            "sealed_at": run.completed_at,
            # the research everything else rests on: one anchor for the findings, the
            # discussion, the Match Reference and the conversation
            "anchor": {
                "run_id": run.id,
                "kind": source,
                "seq": cur.get("seq"),
                "at": cur.get("at") or run.completed_at,
            },  # fmt: skip
            # research age (when Lucy sealed it) is not evidence freshness (when the
            # newest source she relied on was published)
            "evidence_newest_at": max(published) if published else None,
            "evidence_oldest_at": min(published) if published else None,
            "source": source,
            "seq": cur.get("seq"),
            "revisions": [
                {
                    "seq": r["seq"],
                    "reason": r.get("reason"),
                    "decision": None if r.get("decision") in (None, "pending") else r["decision"],
                    "proposed_by": r.get("proposed_by_kind"),
                }
                for r in s.get("revisions") or []
            ],  # fmt: skip
        }
        # T-4: whether this sealed run was prepared under the current research
        # instructions (methodology version); earlier runs stay valid to view and discuss
        try:
            current = run.methodology_version == methodology_version(run.context.baseline.state)
        except Exception:  # noqa: BLE001 - presentation only
            current = True
        out["research_instructions"] = "current" if current else "earlier"
        if state in ("A", "B") and cur.get("finals"):
            out["finals"] = cur["finals"]
            out["probabilities"] = self._probabilities(run, cur)
        return out

    @staticmethod
    def _evidence(index: dict, run, ev_id: str) -> dict | None:
        items = {e["id"]: e for e in (run.record.get("proposal") or {}).get("evidence", [])
                 if isinstance(e, dict)} if isinstance(run.record, dict) else {}  # fmt: skip
        e = items.get(ev_id) or (index.get(ev_id) if isinstance(index, dict) else None)
        if not e:
            return None
        srcs = e.get("sources") or []
        first = srcs[0] if srcs else {}
        return {"id": ev_id, "claim": e.get("claim"), "publisher": first.get("publisher"),
                "url": first.get("url"), "published_at": first.get("published_at"),
                "class": e.get("evidence_class"), "event_key": e.get("event_key")}  # fmt: skip

    @staticmethod
    def _probabilities(run, cur: dict) -> dict:
        values = {
            k: {side: Decimal(str((cur["adjustments"].get(k) or {}).get(side, "0") or "0"))
                for side in ("home", "away")}
            for k in ALL_KEYS
        }  # fmt: skip
        p = calculation.preview(run.context.baseline, values)
        return {"baseline": p.baseline_probabilities, "research": p.probabilities}

    def assessment(self, owner, run_id: str, values: dict) -> dict | None:
        """Lucy's assessment for ``values`` ``{category: {side: "x.xx"}}`` on this sealed
        run: estimated goals (the same breakdown as the findings) and probabilities through
        ``calculation.preview`` - the research's own deterministic calculation, so with no
        accepted change it reproduces the research exactly. None in State C."""
        owner = self._check(owner)
        run = self._own_run(owner, run_id)
        base = run.context.baseline
        if base.state == "C" or base.estimated_goals is None or not values:
            return None
        vals = {k: {s: Decimal(str((values.get(k) or {}).get(s, "0")))
                    for s in ("home", "away")} for k in ALL_KEYS}  # fmt: skip
        p = calculation.preview(base, vals)
        finals = {s: {"baseline": f"{x.base:.2f}", "context": f"{x.context:.2f}",
                      "categories": f"{x.categories:.2f}", "final": f"{x.final:.2f}"}
                  for s, x in p.sides.items()}  # fmt: skip
        return {"finals": finals,
                "probabilities": {"baseline": p.baseline_probabilities,
                                  "research": p.probabilities}}  # fmt: skip

    # ------------------------------------------------------------ collaboration
    def propose_revision(self, owner, run_id: str, raw, *, reason: str, at=None) -> int:
        """Lucy's revision proposal (validated like research). Retired from every
        application path (Option B: conversation reassessments stay collaborative); kept
        for tests of legacy records, which are decline-only (:meth:`decide`)."""
        owner = self._check(owner)
        self._own_run(owner, run_id)
        try:
            rev = self._svc(owner).propose_revision(
                run_id, raw, reason=reason, proposed_by_kind="assistant",
                proposed_by=ASSISTANT, at=at or self.rt.clock(),
            )  # fmt: skip
        except RevisionRejected:
            raise
        return rev.seq

    def decide(self, owner, run_id: str, seq: int, decision: str) -> str:
        """The owner's approve/decline of a revision (owner only, once). Option B (D-4):
        a pending revision Lucy proposed in conversation (the retired path) is superseded
        by her current assessment and can only be declined - enforced here, server-side,
        whatever a screen offers."""
        owner = self._check(owner)
        run = self._own_run(owner, run_id)
        if decision == "approved" and 1 <= int(seq) <= len(run.revisions):
            rev = run.revisions[int(seq) - 1]
            if rev.decision is None and rev.content.get("proposed_by_kind") == "assistant":
                raise RevisionSuperseded("superseded by Lucy's current assessment")
        self._svc(owner).decide_revision(run_id, int(seq), user_id=owner.user_id,
                                         decision=decision, at=self.rt.clock())  # fmt: skip
        return decision

    # Agreement and structured discussion: ``lucy.collaboration.JudgementDesk`` (CP9.6-F,
    # persisted through the accepted collaboration service).


__all__ = ["AREAS", "MESSAGES", "ResearchDesk", "RevisionSuperseded", "reserved_usd"]
