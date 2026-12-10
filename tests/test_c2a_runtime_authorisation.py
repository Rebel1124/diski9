"""CP9.5-C2a runtime safeguard correction, offline (G1, G2, G3, R-1).

Synthetic football store, in-memory repository, scripted fake OpenAI client and
synthetic authorisers only. A network tripwire fails any socket connection. The
authoritative resolver on real PostgreSQL: ``tests/backend/test_backend_research_authorisation.py``.

Gates: A (preflight check), B (C2a before lock, row and reservation), D (research service
entry), C1 (generic pre-dispatch), C2 (C2a pre-send, last). Every refusal before dispatch
commitment means zero provider calls.
"""

from __future__ import annotations

import socket
import threading
import time
import uuid
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError, ResearchService
from diski9.match_research.provider import FakeProvider, ProviderFailure
from diski9.research_eval import c2a
from diski9.research_providers import pricing
from diski9.research_providers import workers as W
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import CancelToken, ExecutionHandle, ProviderWorkers
from diski9.research_service import authorisation as A
from diski9.research_service import fact_check as fc
from diski9.research_service.authorisation import (
    EntitlementAuthoriser,
    ResearchNotAuthorised,
    SyntheticAuthoriser,
)
from diski9.research_service.investigate import investigate
from diski9.research_service.settings import (
    ResearchRuntime,
    TrustedOwner,
    check_authoriser,
    runtime_from_env,
)

from . import football_tools_store as S
from .research_fakes import FakeClient, FakeStream, final_response, stream_events
from .test_c2a_runner import AUTH_OK, LEDGER, ROLE_OK, expected_from, make, pf, script
from .test_football_tools_analytics import single

EST, RESERVED = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
FEST, FRES = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)


# ------------------------------------------------------------------ tripwires and fixtures
@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    import diski9.research_providers.openai_responses as oa

    monkeypatch.setattr(oa, "build_client", lambda *a: pytest.fail("no real client offline"))


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("rsc") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


class Scripted:
    """Per-call authorisation decisions in gate order; ``None`` allows."""

    def __init__(self, *decisions, default=None):
        self.decisions, self.default, self.n = list(decisions), default, 0

    def __call__(self, uid):
        self.n += 1
        return self.decisions.pop(0) if self.decisions else self.default


def runtime(store, authorise, *, client=None, repo=None, poll_s=0.01, deadline=None):
    client = client or FakeClient()
    repo = repo if repo is not None else InMemoryRepository()
    inv = INVESTIGATION if deadline is None else INVESTIGATION.__class__(
        **{**INVESTIGATION.__dict__, "deadline_s": deadline})  # fmt: skip
    rt = ResearchRuntime(store, lambda o: repo,
                         OpenAIResponsesProvider(client, inv, clock=lambda: S.NOW),
                         OpenAIResponsesProvider(client, FACT_CHECK, clock=lambda: S.NOW),
                         ProviderWorkers(2, clock=lambda: S.NOW, poll_s=poll_s),
                         BudgetConfig(), lambda: S.NOW, enabled=True,
                         authorise=authorise)  # fmt: skip
    return rt, client, repo


def good(client):
    client.responses.script.append(
        FakeStream(stream_events(final_response(single("A", "home", -0.15)))))  # fmt: skip


def settlements(repo, op="research"):
    return [r for r in repo.ledger if r["operation"] == op and r["units"]["kind"] == "settlement"]


def owner():
    return TrustedOwner(str(uuid.uuid4()))


# ============================================================ the resolver (fake account view)
class View:
    def __init__(self, uid, status="active", features=("lucy.research",), roles=("owner",)):
        self.user_id, self.status = uid, status
        self.features, self.roles = frozenset(features), frozenset(roles)


@pytest.mark.parametrize(("kw", "role", "reason"), [
    ({}, None, "ok"),
    ({}, "owner", "ok"),
    ({"roles": ()}, None, "ok"),  # entitled non-owner: the generic policy allows
    ({"roles": ()}, "owner", "owner_role_absent"),  # the C2a policy refuses
    ({"features": ()}, None, "entitlement_absent"),  # absent, revoked, expired, future
    ({"status": "suspended"}, None, "account_suspended"),
    ({"status": "deleted"}, None, "account_deleted"),
    ({"status": "unknown"}, None, "account_inactive"),
])  # fmt: skip
def test_resolver_uses_the_account_view(monkeypatch, kw, role, reason):
    from diski9.backend.auth import accounts

    uid = uuid.uuid4()
    monkeypatch.setattr(accounts, "account", lambda conn, u: View(u, **kw))
    r = A.resolve(object(), str(uid), feature="lucy.research", require_role=role)
    assert (r.ok, r.reason) == (reason == "ok", reason)
    assert set(r.facts()) == {"ok", "reason", "account_status", "entitled", "role_ok"}


def test_resolver_fails_closed(monkeypatch):
    from sqlalchemy.exc import NoResultFound, ProgrammingError

    from diski9.backend.auth import accounts

    uid = uuid.uuid4()

    def missing(conn, u):
        raise NoResultFound()

    def denied(conn, u):
        raise ProgrammingError("SELECT secret FROM app.users", {}, Exception("permission denied"))

    monkeypatch.setattr(accounts, "account", missing)
    assert A.resolve(object(), str(uid), feature="lucy.research").reason == "account_not_found"
    monkeypatch.setattr(accounts, "account", denied)
    r = A.resolve(object(), str(uid), feature="lucy.research")
    assert r.reason == "resolution_error:ProgrammingError" and "secret" not in repr(r)
    monkeypatch.setattr(accounts, "account", lambda conn, u: View(uuid.uuid4()))
    assert A.resolve(object(), str(uid), feature="lucy.research").reason == "identity_mismatch"
    assert A.resolve(object(), "not-a-uuid", feature="lucy.research").reason == "invalid_identity"


def test_entitlement_authoriser_fails_closed_on_connection_failure():
    class Broken:
        def connect(self):
            raise OSError("postgresql://user:SECRET@host/db unreachable")

    r = EntitlementAuthoriser(Broken()).check(str(uuid.uuid4()))
    assert r.reason == "resolution_error:OSError" and "SECRET" not in repr(r)
    with pytest.raises(ResearchNotAuthorised):
        EntitlementAuthoriser(Broken())(owner())
    with pytest.raises(ValueError):
        EntitlementAuthoriser(None)
    with pytest.raises(ResearchNotAuthorised):  # a raw id is not a server-established owner
        EntitlementAuthoriser(Broken())(str(uuid.uuid4()))


# ============================================================ runtime trust boundary
class RealSdkClient:  # stands in for openai.OpenAI by its defining package only
    __module__ = "openai._client"

    def __init__(self):
        self.responses = FakeClient().responses

    def with_options(self, **kw):
        return self


def test_missing_or_ad_hoc_authoriser_is_refused(store):
    for bad in (None, lambda o: None, object()):
        rt, client, repo = runtime(store, bad)
        good(client)
        with pytest.raises(ResearchNotAuthorised) as e:
            investigate(rt, owner=owner(), fixture_id=S.FIX_A)
        assert e.value.reason == "authoriser_not_configured"
        assert client.responses.calls == [] and repo.ledger == [] and repo._rows == {}
        assert rt.workers.active == 0


def test_synthetic_authoriser_is_offline_only(store):
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    rt.production = True
    with pytest.raises(ResearchNotAuthorised) as e:
        check_authoriser(rt)
    assert e.value.reason == "synthetic_authoriser_not_allowed"
    rt, client, repo = runtime(store, SyntheticAuthoriser(), client=RealSdkClient())
    assert A.uses_real_sdk(rt.provider)
    with pytest.raises(ResearchNotAuthorised):
        investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert rt.provider.client.responses.calls == [] and repo.ledger == []


def test_production_construction_requires_the_authoritative_authoriser(store, monkeypatch):
    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-never-used")
    for bad in (None, SyntheticAuthoriser(), lambda o: None):
        with pytest.raises(TypeError):
            runtime_from_env(store, lambda o: None, authorise=bad)
    with pytest.raises(TypeError):
        runtime_from_env(store, lambda o: None)  # the keyword is required
    import diski9.research_providers.openai_responses as oa

    monkeypatch.setattr(oa, "build_client", lambda *a: RealSdkClient())
    rt = runtime_from_env(store, lambda o: None, authorise=EntitlementAuthoriser(object()))
    assert rt.production and isinstance(rt.authorise, EntitlementAuthoriser)
    rt.authorise = SyntheticAuthoriser()  # a later substitution is still refused
    with pytest.raises(ResearchNotAuthorised):
        check_authoriser(rt)


# ============================================================ D and C1 (generic service)
@pytest.mark.parametrize("reason", ["entitlement_absent", "account_suspended", "account_deleted",
                                    "account_not_found", "resolution_error:OperationalError",
                                    "identity_mismatch"])  # fmt: skip
def test_direct_investigate_refused_at_entry(store, reason):
    auth = SyntheticAuthoriser(lambda uid: reason)
    rt, client, repo = runtime(store, auth)
    good(client)
    with pytest.raises(ResearchNotAuthorised) as e:
        investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert e.value.reason == reason and auth.calls  # D ran
    assert client.responses.calls == [] and repo.ledger == [] and repo._rows == {}
    assert rt.workers.active == 0  # no worker slot taken


def test_resolver_exception_inside_the_synthetic_decision_fails_closed(store):
    def boom(uid):
        raise RuntimeError("db down")

    rt, client, repo = runtime(store, SyntheticAuthoriser(boom))
    with pytest.raises(ResearchNotAuthorised) as e:
        investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert e.value.reason == "resolution_error:RuntimeError" and client.responses.calls == []


def test_entitled_owner_succeeds_with_d_and_c1(store):
    auth = SyntheticAuthoriser()
    rt, client, repo = runtime(store, auth)
    good(client)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert r.run.status == "succeeded" and len(client.responses.calls) == 1
    assert len(auth.calls) == 2  # D at entry, C1 before dispatch
    assert len(settlements(repo)) == 1
    assert r.telemetry["dispatch"] == {"dispatch_committed": True, "provider_call_started": True,
                                       "provider_call_entry_refused": False,
                                       "provider_responded": True}  # fmt: skip


def test_entitled_non_owner_is_allowed_by_the_generic_service(store):
    """Feature-based access (no role) stays available to a future public assistant."""
    rt, client, repo = runtime(store, SyntheticAuthoriser(require_role=None))
    good(client)
    assert investigate(rt, owner=owner(), fixture_id=S.FIX_A).run.status == "succeeded"


def test_revoked_after_reservation_before_dispatch_is_never_sent(store):
    auth = SyntheticAuthoriser(Scripted(None, "entitlement_absent"))  # D allows, C1 refuses
    rt, client, repo = runtime(store, auth)
    good(client)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert client.responses.calls == []  # zero provider invocations
    assert r.run.status == "failed" and r.run.record["failure"]["reason"] == "not_authorised"
    (s,) = settlements(repo)  # exactly one settlement
    assert (s["units"]["charge_basis"], s["cap_relevant_usd"], s["estimated_usd"]) == (
        "not_sent", 0, 0)  # fmt: skip
    assert r.telemetry["dispatch"]["dispatch_committed"] is False
    assert len(repo._rows) == 1  # the reserved run, sealed failed
    assert rt.workers.active == 0 or _wait(lambda: rt.workers.active == 0)


def test_repository_bound_to_another_owner_is_refused_before_reservation(store):
    class Bound(InMemoryRepository):
        user_id = str(uuid.uuid4())

    rt, client, repo = runtime(store, SyntheticAuthoriser(), repo=Bound())
    with pytest.raises(ResearchNotAuthorised) as e:
        investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert e.value.reason == "identity_mismatch"
    assert repo.ledger == [] and repo._rows == {} and rt.workers.active == 0


# ============================================================ fact-check (G3)
def test_direct_fact_check_refused_at_entry(store):
    rt, client, repo = runtime(store, SyntheticAuthoriser(lambda uid: "entitlement_absent"))
    with pytest.raises(ResearchNotAuthorised):
        fc.fact_check(rt, owner=owner(), question="Who won the 2025 FA Cup final?")
    assert client.responses.calls == [] and repo.ledger == [] and rt.workers.active == 0


def test_fact_check_revoked_after_reservation_is_not_sent_and_costs_nothing(store):
    """C3-M usage_v2 (P9-C3M-SETTLE; supersedes the historical pre-charge semantics of
    P9-CP95B-FINAL-ACCEPT for new calls): a request refused before dispatch is settled
    ``not_sent`` at 0 and its reservation released; no provider expenditure recorded."""
    rt, client, repo = runtime(store, SyntheticAuthoriser(Scripted(None, "entitlement_absent")))
    r = fc.fact_check(rt, owner=owner(), question="Who won the 2025 FA Cup final?")
    assert client.responses.calls == [] and r.reason == "not_authorised"
    rows = [x for x in repo.ledger if x["operation"] == "lookup"]
    kinds = [x["units"]["kind"] for x in rows]
    assert kinds == ["reservation", "settlement"]
    res, st = rows
    assert (res["estimated_usd"], res["cap_relevant_usd"]) == (FEST, 0)
    assert res["units"]["reserved_usd"] == str(FRES)
    assert st["units"]["charge_basis"] == "not_sent"
    assert (st["estimated_usd"], st["cap_relevant_usd"]) == (0, 0)
    s = repo.usage_summary(S.NOW, BudgetConfig(), user_id=rows[0]["user_id"])
    assert Decimal(s["committed_usd"]) == 0  # reservation released, nothing sent
    assert Decimal(s["settled_estimated_provider_usd"]) == 0  # no provider expenditure
    assert s["fact_check_precharges"]["count"] == 0  # usage_v2 rows are not pre-charges
    assert s["open_lookup_reservations"]["count"] == 0  # settled not_sent


# ============================================================ G2: unreserved execution
def started(svc):
    """A running (unreserved) synthetic run, as the offline examples start one."""
    from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
    from diski9.research_eval import builders as b
    from diski9.research_eval import structured_examples as X

    raw, ctx, _ = X.case("A")
    fix = FixtureRef(b.FIXTURE[0], 39, "Synthetic League", b.FIXTURE[1], b.FIXTURE[2],
                     b.KICKOFF, "Harbour Stadium")  # fmt: skip
    inp = build_research_input(fix, ctx.baseline, b.AS_OF,
                               freshness=Freshness(ctx.baseline.information_cutoff or b.CUTOFF_A,
                                                   None))  # fmt: skip
    run = svc.start(user_id="owner", assistant="lucy", origin="voice", context=ctx,
                    research_input=inp, provider={"provider": "fake", "model": "fake"},
                    requested_at=b.AS_OF)  # fmt: skip
    return run, raw, b.AS_OF


def test_unreserved_execution_refuses_any_paid_capable_provider():
    client = FakeClient()
    sdk = RealSdkClient()
    for paid in (OpenAIResponsesProvider(client, INVESTIGATION),
                 OpenAIResponsesProvider(sdk, INVESTIGATION)):  # fmt: skip
        svc = ResearchService(InMemoryRepository())
        run, raw, at = started(svc)
        with pytest.raises(LifecycleError, match="offline FakeProvider"):
            svc.execute(run.id, paid, completed_at=at)
        assert svc.repo.get(run.id).status == "running"  # nothing sealed
    assert client.responses.calls == [] and sdk.responses.calls == []  # never invoked

    class Sub(FakeProvider):  # a subclass could override research(): refused
        def research(self, request, *, handle=None):
            raise AssertionError("must not be called")

    svc = ResearchService(InMemoryRepository())
    run, raw, at = started(svc)
    with pytest.raises(LifecycleError):
        svc.execute(run.id, Sub(output=raw), completed_at=at)


def test_existing_offline_examples_still_seal():
    from diski9.research_eval import judgement_examples as J

    svc, run = J.sealed("A")
    assert run.sealed and run.status == "succeeded"
    svc2 = ResearchService(InMemoryRepository())
    run2, raw, at = started(svc2)
    assert svc2.execute(run2.id, FakeProvider(raw), completed_at=at).sealed
    assert svc2.repo.ledger == []  # unreserved offline sealing: no budget rows at all


# ============================================================ C2a: gates A, B, C2
def test_preflight_has_28_checks_and_the_named_authorisation_check(store):
    # CP9.5-C2a Candidate D adds three: limits consistency, the exact US$10 application
    # ceiling and no running research row
    d = make(store)
    p = pf(store, d)
    assert p.ready and len(p.checks) == 28
    names = {c.name for c in p.checks}
    assert {
        c2a.CONFIG_CHECK,
        c2a.RUNNING_CHECK,
        "budget: application ceiling exactly the C2a US$10",
    } <= names
    assert [c for c in p.checks if c.name == c2a.AUTHORISATION_CHECK][0].ok
    assert p.facts["research_authorisation"] == AUTH_OK


@pytest.mark.parametrize("auth", [
    None,
    {"ok": False, "reason": "entitlement_absent"},
    {"ok": False, "reason": "owner_role_absent"},
    {"ok": False, "reason": "account_suspended"},
    {"ok": False, "reason": "account_deleted"},
    {"ok": False, "reason": "account_not_found"},
    {"ok": False, "reason": "resolution_error:ProgrammingError"},
    {"ok": "yes", "reason": "ok"},  # only a literal True passes
])  # fmt: skip
def test_gate_a_refuses(store, auth):
    d = make(store)
    p = pf(store, d, research_authorisation=auth)
    bad = [c for c in p.checks if not c.ok]
    assert not p.ready and [c.name for c in bad] == [c2a.AUTHORISATION_CHECK]
    assert d.client.responses.calls == [] and d.repo.ledger == []


def run_c2a(store, d, tmp_path, decisions, **kw):
    p = pf(store, d)
    auth = SyntheticAuthoriser(Scripted(*decisions), feature=c2a.C2A_FEATURE,
                               require_role=c2a.C2A_ROLE)  # fmt: skip
    d.runtime.authorise = auth
    names = p.facts["fixture"]
    return auth, c2a.run_one(
        runtime=d.runtime,
        owner=d.owner,
        fixture_id=S.FIX_A,
        confirm=f"{names['home_team']} v {names['away_team']}",
        preflight_result=p,
        out_dir=tmp_path,
        expected=expected_from(p),
        probe_ledger=lambda: LEDGER,
        probe_role=lambda: ROLE_OK,
        **kw,
    )


def test_c2a_success_runs_all_four_runtime_gates(store, tmp_path):
    d = make(store)
    script(d)
    auth, rep = run_c2a(store, d, tmp_path, [])
    assert auth._decide.n == 4  # B, D, C1, C2
    assert len(d.client.responses.calls) == 1 and rep["outcome"]["run_status"] == "succeeded"
    assert rep["bindings"]["research_authorisation"]["before_run"]["ok"] is True
    assert rep["research_authorisation"] == AUTH_OK
    assert rep["telemetry"]["dispatch"]["dispatch_committed"] is True


def test_gate_b_refuses_before_lock_row_and_reservation(store, tmp_path):
    d = make(store)
    script(d)
    with pytest.raises(c2a.C2aRefused, match="authorisation: entitlement_absent"):
        run_c2a(store, d, tmp_path, ["entitlement_absent"])
    assert d.client.responses.calls == [] and d.repo.ledger == [] and d.repo._rows == {}
    assert not (tmp_path / c2a.RUN_LOCK).exists()


def test_gate_b_requires_the_c2a_policy(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    d.runtime.authorise = SyntheticAuthoriser()  # no owner-role requirement
    with pytest.raises(c2a.C2aRefused, match="owner role"):
        c2a.run_one(runtime=d.runtime, owner=d.owner, fixture_id=S.FIX_A,
                    confirm="Liverpool v Chelsea", preflight_result=p, out_dir=tmp_path,
                    expected=expected_from(p), probe_ledger=lambda: LEDGER,
                    probe_role=lambda: ROLE_OK)  # fmt: skip
    assert d.client.responses.calls == [] and not (tmp_path / c2a.RUN_LOCK).exists()


def test_revoked_between_b_and_d_refuses_without_reservation(store, tmp_path):
    d = make(store)
    script(d)
    auth, rep = run_c2a(store, d, tmp_path, [None, "entitlement_absent"])
    assert rep["outcome"]["service_status"] == "exception"
    assert rep["outcome"]["reason"] == "ResearchNotAuthorised"
    assert d.client.responses.calls == [] and d.repo.ledger == [] and d.repo._rows == {}
    assert (tmp_path / c2a.RUN_LOCK).exists()  # the single-run lock stays used


@pytest.mark.parametrize(("decisions", "gate"), [
    ([None, None, "entitlement_absent"], "C1"),
    ([None, None, None, "entitlement_absent"], "C2"),
])  # fmt: skip
def test_revoked_after_reservation_is_sealed_not_sent(store, tmp_path, decisions, gate):
    d = make(store)
    script(d)
    auth, rep = run_c2a(store, d, tmp_path, decisions)
    assert d.client.responses.calls == []
    o, cost = rep["outcome"], rep["cost"]
    assert o["run_status"] == "failed" and o["failure"]["reason"] == "not_authorised"
    assert (cost["charge_basis"], Decimal(cost["cap_relevant_usd"])) == ("not_sent", 0)
    assert cost["ledger_rows"] == 1 and rep["telemetry"]["dispatch"]["dispatch_committed"] is False


def test_pre_send_guard_without_authoriser_refuses(store):
    d = make(store)
    p = pf(store, d)
    g = c2a._PreSendGuard(d.runtime.provider, expected_from(p), p.facts["fixture"],
                          d.store, lambda: S.NOW)  # fmt: skip
    with pytest.raises(c2a.C2aRefused, match="cannot be re-verified"):
        g._reauthorise()


# ============================================================ R-1: dispatch commitment
def _wait(pred, timeout=5.0):
    t0 = time.monotonic()
    while not pred():
        if time.monotonic() - t0 > timeout:
            return False
        time.sleep(0.01)
    return True


def test_handle_commit_and_stop_are_mutually_exclusive():
    h = ExecutionHandle(CancelToken())
    h.stop()
    assert h.commit_dispatch() is False and not h.sent  # stopped first: never dispatches
    h = ExecutionHandle(CancelToken())
    assert h.commit_dispatch() is True
    h.stop()
    assert h.sent  # committed first: stays possibly sent
    tok = CancelToken()
    h = ExecutionHandle(tok)
    tok.cancel()
    assert h.commit_dispatch() is False and not h.sent


class Park:
    """Parks the worker immediately before (or after) commit_dispatch, then makes the
    caller's deadline expire or the cancellation arrive. Deterministic: events only."""

    def __init__(self, monkeypatch, where, mode, cancel):
        self.reached, self.go = threading.Event(), threading.Event()
        orig = ExecutionHandle.commit_dispatch
        me = self

        def parked(h):
            if where == "before":
                me._arrive(mode, cancel)
                return orig(h)
            ok = orig(h)
            me._arrive(mode, cancel)
            return ok

        monkeypatch.setattr(ExecutionHandle, "commit_dispatch", parked)
        real = time.monotonic
        monkeypatch.setattr(
            W,
            "time",
            type(
                "T",
                (),
                {
                    "monotonic": staticmethod(
                        lambda: (
                            real() + (10_000 if me.reached.is_set() and mode == "timeout" else 0)
                        )
                    )
                },
            ),
        )

    def _arrive(self, mode, cancel):
        self.reached.set()
        if mode == "cancel":
            cancel.cancel()
        self.go.wait(10)


@pytest.mark.parametrize("mode", ["timeout", "cancel"])
def test_stop_before_commit_never_dispatches(store, monkeypatch, mode):
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    cancel = CancelToken()
    park = Park(monkeypatch, "before", mode, cancel)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A, cancel=cancel)
    assert park.reached.is_set() and r.worker_status == ("timeout" if mode == "timeout"
                                                        else "cancelled")  # fmt: skip
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "not_sent" and s["cap_relevant_usd"] == 0
    park.go.set()
    assert _wait(lambda: rt.workers.active == 0)  # the worker has finished
    assert client.responses.calls == []  # settled not_sent and never dispatched
    assert len(settlements(repo)) == 1


@pytest.mark.parametrize("mode", ["timeout", "cancel"])
def test_commit_before_stop_is_settled_conservatively(store, monkeypatch, mode):
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    cancel = CancelToken()
    park = Park(monkeypatch, "after", mode, cancel)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A, cancel=cancel)
    assert park.reached.is_set()
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "unreported_reservation"  # possibly sent
    assert s["cap_relevant_usd"] == RESERVED
    assert r.telemetry["dispatch"] == {"dispatch_committed": True, "provider_call_started": False,
                                       "provider_call_entry_refused": False,
                                       "provider_responded": False}  # fmt: skip
    park.go.set()
    assert _wait(lambda: rt.workers.active == 0)
    # targeted corrections B/E3: the caller stopped after commitment and before the final
    # entry check, which observes the stop and refuses SDK invocation (still settled
    # conservatively, exactly once)
    assert client.responses.calls == [] and len(settlements(repo)) == 1


def test_fake_provider_also_respects_the_commit(store):
    h = ExecutionHandle(CancelToken())
    h.stop()
    fp = FakeProvider(output={})
    with pytest.raises(ProviderFailure):
        fp.research(object(), handle=h)
    assert fp.calls == []


def test_stop_waits_for_an_in_progress_commit(store, monkeypatch):
    """The worker is parked *inside* commit_dispatch (holding the handle's lock) when the
    deadline expires: the caller's stop() must wait for the commit to finish, so the run is
    settled as possibly sent, never not_sent followed by a dispatch."""
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    local = threading.local()
    reached, go = threading.Event(), threading.Event()
    orig_commit = ExecutionHandle.commit_dispatch

    def commit(h):
        local.inside = True
        try:
            return orig_commit(h)
        finally:
            local.inside = False

    def clock():
        if getattr(local, "inside", False):  # called under the handle's lock
            reached.set()
            go.wait(10)
        return S.NOW

    monkeypatch.setattr(ExecutionHandle, "commit_dispatch", commit)
    rt.workers.clock = clock
    real = time.monotonic
    monkeypatch.setattr(
        W,
        "time",
        type(
            "T",
            (),
            {"monotonic": staticmethod(lambda: real() + (10_000 if reached.is_set() else 0))},
        ),
    )
    threading.Timer(0.3, go.set).start()  # releases the commit; stop() is blocked until then
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert reached.is_set() and r.worker_status == "timeout"
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "unreported_reservation"  # never not_sent here
    assert _wait(lambda: rt.workers.active == 0) and len(settlements(repo)) == 1


# ============================================================ trust-boundary refinement
# (A) positive offline enforcement, (B) authoritative authoriser type, (C) research feature
# policy, (D) repository identity binding. Every refusal: zero provider invocations, no
# run, no reservation, no settlement, no ledger row, no worker slot held.
def assert_nothing_happened(rt, client, repo):
    assert client.responses.calls == []
    assert repo.ledger == [] and repo._rows == {}
    assert rt.workers.active == 0


def both_operations(rt):
    """Run investigate() and fact_check(); return the two ResearchNotAuthorised reasons."""
    reasons = []
    for op in (lambda: investigate(rt, owner=owner(), fixture_id=S.FIX_A),
               lambda: fc.fact_check(rt, owner=owner(), question="Who won the 2025 FA Cup final?")):  # fmt: skip
        with pytest.raises(ResearchNotAuthorised) as e:
            op()
        reasons.append(e.value.reason)
    return reasons


class AppWrapper:
    """An application-defined client wrapper (delegates to whatever it wraps)."""

    def __init__(self, inner):
        self._inner = inner
        self.responses = inner.responses

    def with_options(self, **kw):
        return self


class UnknownProvider:
    """An unknown provider implementation that looks offline (no client attribute)."""

    model, cfg, name = "gpt-6.2-sol", INVESTIGATION, "openai"

    def __init__(self, client):
        self._client = client  # private: no public client attribute

    def check_input(self, req):
        pass

    def metadata(self):
        return {"provider": "openai", "model": self.model}

    def research(self, req, *, handle=None):
        raise AssertionError("must never be called")

    def lookup(self, *a, **k):
        raise AssertionError("must never be called")


def _synthetic_with(store, provider_for):
    client = FakeClient()
    good(client)
    rt, _, repo = runtime(store, SyntheticAuthoriser(), client=client)
    rt.provider = provider_for(client, INVESTIGATION)
    rt.fact_provider = provider_for(client, FACT_CHECK)
    return rt, client, repo


class SubClient(FakeClient):  # a subclass of a registered transport is not registered
    pass


class SubProvider(OpenAIResponsesProvider):  # not the exact adapter type
    pass


@pytest.mark.parametrize("provider_for", [
    lambda c, s: OpenAIResponsesProvider(AppWrapper(c), s, clock=lambda: S.NOW),
    lambda c, s: UnknownProvider(c),
    lambda c, s: OpenAIResponsesProvider(SubClient(), s, clock=lambda: S.NOW),
    lambda c, s: SubProvider(c, s, clock=lambda: S.NOW),
], ids=["app_client_wrapper", "unknown_provider_without_client", "unregistered_client_subclass",
        "adapter_subclass"])  # fmt: skip
def test_synthetic_authoriser_refuses_providers_not_positively_offline(store, provider_for):
    rt, client, repo = _synthetic_with(store, provider_for)
    assert not A.offline_provider(rt.provider) and not A.offline_provider(rt.fact_provider)
    assert not A.uses_real_sdk(rt.provider)  # the old negative test would have allowed it
    assert both_operations(rt) == ["synthetic_authoriser_not_allowed"] * 2
    assert_nothing_happened(rt, client, repo)
    assert rt.authorise.calls == []  # refused before any authorisation decision


def test_one_non_offline_provider_is_enough_to_refuse(store):
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    rt.fact_provider = UnknownProvider(client)  # the investigation provider is offline
    assert both_operations(rt) == ["synthetic_authoriser_not_allowed"] * 2
    assert_nothing_happened(rt, client, repo)


def test_provider_without_any_client_attribute_is_not_offline():
    p = OpenAIResponsesProvider(FakeClient(), INVESTIGATION)
    del p.client
    assert not A.offline_provider(p)
    assert not A.offline_provider(object()) and not A.offline_provider(None)


def test_permitted_offline_transports_and_providers(store):
    from diski9.research_eval.dry_run import DryRun, ScriptedClient

    assert A.offline_provider(OpenAIResponsesProvider(FakeClient(), INVESTIGATION))
    assert A.offline_provider(OpenAIResponsesProvider(ScriptedClient(), FACT_CHECK))
    assert A.offline_provider(FakeProvider())
    guard = c2a._PreSendGuard(OpenAIResponsesProvider(FakeClient(), INVESTIGATION), None, {})
    assert A.offline_provider(guard)  # the registered C2a guard is examined through
    assert not A.offline_provider(c2a._PreSendGuard(UnknownProvider(None), None, {}))
    # the scripted runtimes still work end to end
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    assert investigate(rt, owner=owner(), fixture_id=S.FIX_A).run.status == "succeeded"
    d = DryRun(store, clock=lambda: S.NOW)
    from .research_fakes import CONSULTED_URL

    res, _ = d.investigate(S.FIX_A, single("A", "home", -0.15), consulted=[CONSULTED_URL])
    assert res.run.status == "succeeded" and len(d.client.responses.calls) == 1


def test_the_real_sdk_can_never_be_registered_as_offline():
    with pytest.raises(ValueError):
        A.register_offline_transport(RealSdkClient)
    with pytest.raises(TypeError):
        A.register_offline_transport(FakeClient())  # an instance, not a class
    assert not A.offline_provider(OpenAIResponsesProvider(RealSdkClient(), INVESTIGATION))


def test_synthetic_authoriser_refused_unless_production_is_exactly_false(store):
    for flag in (True, None, "no", 0.0001):
        rt, client, repo = runtime(store, SyntheticAuthoriser())
        rt.production = flag
        assert both_operations(rt) == ["synthetic_authoriser_not_allowed"] * 2
        assert_nothing_happened(rt, client, repo)


# ------------------------------------------------------------------ (B) authoritative type
def test_entitlement_authoriser_cannot_be_subclassed():
    with pytest.raises(TypeError, match="final"):

        class Permissive(EntitlementAuthoriser):  # noqa: F841 - definition itself fails
            def check(self, owner_or_id):
                return A.AuthorisationResult(True, "ok")


def test_entitlement_authoriser_decision_cannot_be_replaced_on_an_instance():
    a = EntitlementAuthoriser(object())
    for attr, value in (("check", lambda o: A.AuthorisationResult(True, "ok")),
                        ("__call__", lambda o: None), ("feature", "lucy.voice"),
                        ("require_role", None)):  # fmt: skip
        with pytest.raises(AttributeError):
            setattr(a, attr, value)


class LookAlike:
    """Duck-typed like the authoritative authoriser, but permissive."""

    feature, require_role = "lucy.research", None

    def check(self, owner_or_id):
        return A.AuthorisationResult(True, "ok", "active", True, None)

    def __call__(self, owner):
        return None


class Masquerade(LookAlike):
    """Reports the authoritative class through ``__class__``: ``isinstance`` would accept
    it; the exact-type checks do not."""

    @property
    def __class__(self):
        return EntitlementAuthoriser


def test_authoriser_masquerading_as_the_authoritative_class_is_refused(store, monkeypatch):
    fake = Masquerade()
    assert isinstance(fake, EntitlementAuthoriser) and not A.is_authoritative(fake)
    rt, client, repo = runtime(store, fake)
    good(client)
    assert both_operations(rt) == ["authoriser_not_configured"] * 2
    assert_nothing_happened(rt, client, repo)
    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-never-used")
    with pytest.raises(TypeError):
        runtime_from_env(store, lambda o: None, authorise=fake)


def test_look_alike_authoriser_is_refused_everywhere(store, monkeypatch):
    rt, client, repo = runtime(store, LookAlike())
    good(client)
    assert both_operations(rt) == ["authoriser_not_configured"] * 2
    assert_nothing_happened(rt, client, repo)
    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-never-used")
    with pytest.raises(TypeError):
        runtime_from_env(store, lambda o: None, authorise=LookAlike())


# ------------------------------------------------------------------ (C) feature policy
@pytest.mark.parametrize("feature", ["lucy.voice", "lucy.presenter", "", "jenkins.research"])
def test_unrelated_features_cannot_configure_a_research_authoriser(feature):
    with pytest.raises(ValueError):
        EntitlementAuthoriser(object(), feature=feature)
    with pytest.raises(ValueError):
        SyntheticAuthoriser(feature=feature)


def test_research_feature_policy_is_enforced_at_every_operation(store, monkeypatch):
    # a synthetic authoriser whose feature was changed after construction
    auth = SyntheticAuthoriser()
    auth.feature = "lucy.voice"
    rt, client, repo = runtime(store, auth)
    good(client)
    assert both_operations(rt) == ["feature_not_research"] * 2
    assert_nothing_happened(rt, client, repo)
    assert auth.calls == []
    # the authoritative authoriser, its private policy forced to another feature
    ent = EntitlementAuthoriser(object())
    object.__setattr__(ent, "_feature", "lucy.voice")
    rt, client, repo = runtime(store, ent)
    assert both_operations(rt) == ["feature_not_research"] * 2
    assert_nothing_happened(rt, client, repo)
    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-never-used")
    with pytest.raises(TypeError):
        runtime_from_env(store, lambda o: None, authorise=ent)


def test_c2a_and_generic_policies_share_the_research_feature():
    assert c2a.C2A_FEATURE == A.FEATURE_RESEARCH
    assert sorted(A.RESEARCH_FEATURES) == ["lucy.research"]
    assert EntitlementAuthoriser(object()).require_role is None  # generic: feature only
    assert EntitlementAuthoriser(object(), require_role="owner").require_role == "owner"


# ------------------------------------------------------------------ (D) repository identity
@pytest.fixture
def authoritative(monkeypatch):
    """The exact EntitlementAuthoriser on a throwaway SQLite engine, its account decision
    stubbed to "ok" (offline): exercises the authoritative runtime path without a
    database. The real resolver: tests/backend/test_backend_research_authorisation.py."""
    from sqlalchemy import create_engine

    engine = create_engine("sqlite://")
    monkeypatch.setattr(A, "resolve", lambda conn, uid, **k: A.AuthorisationResult(
        True, "ok", "active", True, None))  # fmt: skip
    yield EntitlementAuthoriser(engine)
    engine.dispose()


class BoundRepository(InMemoryRepository):
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id


def test_authoritative_runtime_requires_a_bound_repository(store, authoritative):
    rt, client, repo = runtime(store, authoritative)  # unbound in-memory repository
    good(client)
    assert both_operations(rt) == ["repository_owner_unbound"] * 2
    assert_nothing_happened(rt, client, repo)


@pytest.mark.parametrize("bound", [lambda o: str(uuid.uuid4()), lambda o: "not-a-uuid",
                                   lambda o: o.upper() + "x"])  # fmt: skip
def test_authoritative_runtime_refuses_a_repository_bound_to_another_owner(
    store, authoritative, bound
):
    o = owner()
    repo = BoundRepository(bound(o.user_id))
    rt, client, _ = runtime(store, authoritative, repo=repo)
    good(client)
    for op in (lambda: investigate(rt, owner=o, fixture_id=S.FIX_A),
               lambda: fc.fact_check(rt, owner=o, question="Who won the 2025 FA Cup final?")):  # fmt: skip
        with pytest.raises(ResearchNotAuthorised) as e:
            op()
        assert e.value.reason == "identity_mismatch"
    assert_nothing_happened(rt, client, repo)


def test_authoritative_runtime_with_the_owner_bound_repository_succeeds(store, authoritative):
    o = owner()
    repo = BoundRepository(o.user_id.upper())  # the same UUID, normalised before comparing
    rt, client, _ = runtime(store, authoritative, repo=repo)
    good(client)
    r = investigate(rt, owner=o, fixture_id=S.FIX_A)
    assert r.run.status == "succeeded" and len(client.responses.calls) == 1


def test_offline_synthetic_runtime_may_use_an_unbound_repository_but_never_a_mismatched_one(
        store):  # fmt: skip
    rt, client, repo = runtime(store, SyntheticAuthoriser())
    good(client)
    assert investigate(rt, owner=owner(), fixture_id=S.FIX_A).run.status == "succeeded"
    rt, client, repo = runtime(store, SyntheticAuthoriser(), repo=BoundRepository(
        str(uuid.uuid4())))  # fmt: skip
    assert both_operations(rt) == ["identity_mismatch"] * 2
    assert_nothing_happened(rt, client, repo)


def test_c2a_gate_b_requires_the_repository_binding(store, authoritative):
    from sqlalchemy import create_engine

    engine = create_engine("sqlite://")
    c2a_auth = EntitlementAuthoriser(engine, feature=c2a.C2A_FEATURE, require_role=c2a.C2A_ROLE)
    o = owner()
    rt, client, repo = runtime(store, c2a_auth)  # unbound
    with pytest.raises(c2a.C2aRefused, match="repository_owner_unbound"):
        c2a.authorise_run(rt, o)
    rt, client, repo = runtime(store, c2a_auth, repo=BoundRepository(str(uuid.uuid4())))
    with pytest.raises(c2a.C2aRefused, match="identity_mismatch"):
        c2a.authorise_run(rt, o)
    rt, client, repo = runtime(store, c2a_auth, repo=BoundRepository(o.user_id))
    assert c2a.authorise_run(rt, o).ok
    engine.dispose()
