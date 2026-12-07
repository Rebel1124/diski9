"""CP9.5-C2a runtime safeguard correction on real PostgreSQL (G1, G2, G3).

The authoritative resolver (``accounts.account``) against real accounts, roles and
entitlement grants: revoked, expired and not-yet-valid grants, suspended and deleted
accounts, missing accounts, the C2a owner-role policy, missing privilege; then the
research service end to end with the research role and row-level security, including a
revocation after the reservation (never sent, zero charge). Disposable local test
database only; scripted fake provider client; no network.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from pg_helpers import make_user
from sqlalchemy import create_engine, event, pool, text
from sqlalchemy.exc import DBAPIError

from diski9.backend.db import transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.football_tools import FootballStore
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import LifecycleError, ResearchService
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service.authorisation import (
    EntitlementAuthoriser,
    ResearchNotAuthorised,
    resolve,
)
from diski9.research_service.investigate import investigate
from diski9.research_service.settings import ResearchRuntime, TrustedOwner

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests import football_tools_store as S  # noqa: E402
from tests.research_fakes import FakeClient, FakeStream, final_response, stream_events  # noqa: E402
from tests.test_football_tools_analytics import single  # noqa: E402

FEATURE = "lucy.research"


def grant(conn, uid, *, valid_from="now()", valid_to="NULL", revoked=False, feature=FEATURE):
    conn.execute(text(
        f"INSERT INTO app.entitlement_grants (user_id, feature_key, source, valid_from, "
        f"valid_to, revoked_at) VALUES (:u, :f, 'manual', {valid_from}, {valid_to}, "
        f"{'now()' if revoked else 'NULL'})"), {"u": uid, "f": feature})  # fmt: skip


def owner_role(conn, uid):
    conn.execute(text("INSERT INTO app.user_roles (user_id, role) VALUES (:u, 'owner')"),
                 {"u": uid})  # fmt: skip


def account(engine, *, grants=(dict(),), role=True, status="active"):
    with transaction(engine) as conn:
        uid = make_user(conn)
        for g in grants:
            grant(conn, uid, **g)
        if role:
            owner_role(conn, uid)
        if status == "suspended":
            conn.execute(text("UPDATE app.users SET status = 'suspended' WHERE id = :u"),
                         {"u": uid})  # fmt: skip
        elif status == "deleted":
            conn.execute(text("UPDATE app.users SET status = 'deleted', deleted_at = now() "
                              "WHERE id = :u"), {"u": uid})  # fmt: skip
    return str(uid)


CASES = [
    ("active, entitled owner", {}, "ok", "ok"),
    ("no grant", {"grants": ()}, "entitlement_absent", "entitlement_absent"),
    ("revoked grant", {"grants": (dict(revoked=True),)}, "entitlement_absent",
     "entitlement_absent"),
    ("expired grant", {"grants": (dict(valid_from="now() - interval '2 days'",
                                       valid_to="now() - interval '1 day'"),)},
     "entitlement_absent", "entitlement_absent"),
    ("future-dated grant", {"grants": (dict(valid_from="now() + interval '1 day'"),)},
     "entitlement_absent", "entitlement_absent"),
    ("other feature only", {"grants": (dict(feature="lucy.voice"),)}, "entitlement_absent",
     "entitlement_absent"),
    ("suspended", {"status": "suspended"}, "account_suspended", "account_suspended"),
    ("deleted", {"status": "deleted"}, "account_deleted", "account_deleted"),
    ("entitled non-owner", {"role": False}, "ok", "owner_role_absent"),
]  # fmt: skip


@pytest.mark.parametrize(("name", "kw", "generic", "c2a_policy"), CASES, ids=[c[0] for c in CASES])
def test_authoritative_semantics(engine, name, kw, generic, c2a_policy):
    uid = account(engine, **kw)
    assert EntitlementAuthoriser(engine).check(uid).reason == generic
    assert EntitlementAuthoriser(engine, require_role="owner").check(uid).reason == c2a_policy


def test_missing_account_and_invalid_identity(engine):
    a = EntitlementAuthoriser(engine, require_role="owner")
    assert a.check(str(uuid.uuid4())).reason == "account_not_found"
    assert a.check("not-a-uuid").reason == "invalid_identity"


def test_missing_privilege_fails_closed(pg_url, engine):
    """A connecting role that cannot read the account tables (here: the research role,
    which has no grants on them) is refused, never treated as authorised."""
    uid = account(engine)
    limited = create_engine(pg_url, poolclass=pool.NullPool)

    @event.listens_for(limited, "connect")
    def as_research(dbapi_conn, _record):
        with dbapi_conn.cursor() as cur:
            cur.execute("SET ROLE diski9_research")

    try:
        r = EntitlementAuthoriser(limited, require_role="owner").check(uid)
        assert not r.ok and r.reason.startswith("resolution_error:")
        assert "app." not in r.reason and "permission" not in r.reason  # code only
    finally:
        limited.dispose()


def test_resolution_runs_read_only(engine):
    uid = account(engine)
    with engine.connect() as conn, conn.begin():
        conn.execute(text("SET TRANSACTION READ ONLY"))
        assert resolve(conn, uid, feature=FEATURE, require_role="owner").ok
        with pytest.raises(DBAPIError):  # the same transaction mode refuses writes
            conn.execute(text("UPDATE app.users SET status = status WHERE id = :u"), {"u": uid})


# ------------------------------------------------------------------ service end to end
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("rsc_pg") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def rt_for(engine, store, repo, client):
    return ResearchRuntime(store, lambda o: repo,
                           OpenAIResponsesProvider(client, INVESTIGATION, clock=lambda: S.NOW),
                           OpenAIResponsesProvider(client, FACT_CHECK, clock=lambda: S.NOW),
                           ProviderWorkers(1, clock=lambda: S.NOW, poll_s=0.01),
                           BudgetConfig(), lambda: S.NOW, enabled=True,
                           authorise=EntitlementAuthoriser(engine))  # fmt: skip


def rows(engine, uid):
    with engine.connect() as conn:
        runs = conn.execute(text("SELECT status FROM match_research.runs WHERE user_id = :u"),
                            {"u": uid}).scalars().all()  # fmt: skip
        led = conn.execute(text(
            "SELECT units->>'kind', units->>'charge_basis', cap_relevant_usd "
            "FROM match_research.usage_ledger WHERE user_id = :u ORDER BY id"),
            {"u": uid}).all()  # fmt: skip
    return runs, led


def good(client):
    client.responses.script.append(
        FakeStream(stream_events(final_response(single("A", "home", -0.15)))))  # fmt: skip


def test_entitled_owner_end_to_end(engine, store):
    uid = account(engine)
    client = FakeClient()
    good(client)
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    r = investigate(rt_for(engine, store, repo, client), owner=TrustedOwner(uid),
                    fixture_id=S.FIX_A)  # fmt: skip
    assert r.run.status == "succeeded" and len(client.responses.calls) == 1
    runs, led = rows(engine, uid)
    assert runs == ["succeeded"] and [k for k, *_ in led] == ["settlement"]


def test_unentitled_owner_is_refused_with_no_rows(engine, store):
    uid = account(engine, grants=(dict(revoked=True),))
    client = FakeClient()
    good(client)
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    with pytest.raises(ResearchNotAuthorised) as e:
        investigate(rt_for(engine, store, repo, client), owner=TrustedOwner(uid),
                    fixture_id=S.FIX_A)  # fmt: skip
    assert e.value.reason == "entitlement_absent" and client.responses.calls == []
    assert rows(engine, uid) == ([], [])


def test_revoked_after_reservation_is_never_sent_on_postgresql(engine, store):
    uid = account(engine)

    class RevokeAfterReserve(PostgresResearchRepository):
        def reserve_and_insert(self, run, reservation, *, reconcile):
            super().reserve_and_insert(run, reservation, reconcile=reconcile)
            with transaction(engine) as conn:  # an owner revokes the grant concurrently
                conn.execute(text("UPDATE app.entitlement_grants SET revoked_at = now() "
                                  "WHERE user_id = :u AND revoked_at IS NULL"), {"u": uid})  # fmt: skip

    client = FakeClient()
    good(client)
    repo = RevokeAfterReserve(engine, user_id=uid, db_role="diski9_research")
    r = investigate(rt_for(engine, store, repo, client), owner=TrustedOwner(uid),
                    fixture_id=S.FIX_A)  # fmt: skip
    assert client.responses.calls == []  # zero provider invocations
    assert r.run.status == "failed" and r.run.record["failure"]["reason"] == "not_authorised"
    runs, led = rows(engine, uid)
    assert runs == ["failed"]
    assert [(k, b, float(c)) for k, b, c in led] == [("settlement", "not_sent", 0.0)]


def test_unreserved_execution_on_postgresql_refuses_a_provider_client(engine):
    """G2 on PostgreSQL: only the exact offline FakeProvider may seal unreserved runs (the
    existing PostgreSQL suites seed sealed runs that way); a provider with a client, fake
    or real, is refused before any call."""
    from diski9.research_eval import judgement_examples as J

    uid = str(make_user_tx(engine))
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    svc = ResearchService(repo)
    client = FakeClient()
    from tests.test_c2a_runtime_authorisation import started

    run, raw, at = started(svc_with_user(svc, uid))
    with pytest.raises(LifecycleError, match="offline FakeProvider"):
        svc.execute(run.id, OpenAIResponsesProvider(client, INVESTIGATION), completed_at=at)
    assert client.responses.calls == [] and repo.get(run.id).status == "running"
    assert J  # the offline seeding path itself is exercised by the existing PG suites


def make_user_tx(engine):
    with transaction(engine) as conn:
        return make_user(conn)


class svc_with_user:  # noqa: N801 - adapter: start() with this repository's owner
    def __init__(self, svc, uid):
        self._svc, self._uid = svc, uid

    def start(self, **kw):
        kw["user_id"] = self._uid
        return self._svc.start(**kw)


# ------------------------------------------------------------------ trust-boundary refinement
FACT_Q = "Who won the 2025 FA Cup final?"


def both_refused(rt, uid):
    from diski9.research_service import fact_check as fc

    reasons = []
    for op in (lambda: investigate(rt, owner=TrustedOwner(uid), fixture_id=S.FIX_A),
               lambda: fc.fact_check(rt, owner=TrustedOwner(uid), question=FACT_Q)):  # fmt: skip
        with pytest.raises(ResearchNotAuthorised) as e:
            op()
        reasons.append(e.value.reason)
    return reasons


def test_production_runtime_refuses_an_unbound_repository(engine, store):
    """(D) The authoritative runtime with an in-memory (unbound) repository: refused at the
    binding check, after entry authorisation, before any reservation; no rows anywhere."""
    from diski9.match_research.lifecycle import InMemoryRepository

    uid = account(engine)
    client = FakeClient()
    good(client)
    mem = InMemoryRepository()
    rt = rt_for(engine, store, mem, client)
    assert both_refused(rt, uid) == ["repository_owner_unbound"] * 2
    assert client.responses.calls == [] and mem.ledger == [] and mem._rows == {}
    assert rows(engine, uid) == ([], []) and rt.workers.active == 0


def test_production_runtime_refuses_a_repository_bound_to_another_owner(engine, store):
    """(D) Both accounts are active and entitled; the repository (and therefore its RLS
    owner setting) belongs to the other one: refused, nothing written for either."""
    uid, other = account(engine), account(engine)
    client = FakeClient()
    good(client)
    repo = PostgresResearchRepository(engine, user_id=other, db_role="diski9_research")
    rt = rt_for(engine, store, repo, client)
    assert both_refused(rt, uid) == ["identity_mismatch"] * 2
    assert client.responses.calls == []
    assert rows(engine, uid) == ([], []) and rows(engine, other) == ([], [])


def test_unrelated_feature_grant_never_authorises_either_operation(engine, store):
    """(C) An active owner holding only lucy.voice and lucy.presenter grants."""
    uid = account(engine, grants=(dict(feature="lucy.voice"), dict(feature="lucy.presenter")))
    client = FakeClient()
    good(client)
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    rt = rt_for(engine, store, repo, client)
    assert both_refused(rt, uid) == ["entitlement_absent"] * 2
    assert client.responses.calls == [] and rows(engine, uid) == ([], [])
    with pytest.raises(ValueError):
        EntitlementAuthoriser(engine, feature="lucy.voice")


def test_repository_rls_owner_setting_is_the_bound_owner(engine):
    """The RLS owner setting each repository transaction applies is the bound user_id that
    require_repository_owner compares with the authorised TrustedOwner."""
    uid = account(engine)
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    with repo._tx() as conn:
        got = conn.execute(text("SELECT current_setting('match_research.user_id', true), "
                                "current_user")).one()  # fmt: skip
    assert got == (uid, "diski9_research")


def test_entitled_owner_fact_check_end_to_end(engine, store):
    from diski9.research_service import fact_check as fc

    uid = account(engine)
    client = FakeClient()
    from tests.test_research_service import fc_answer

    client.responses.script.append(final_response(fc_answer()))
    repo = PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    r = fc.fact_check(rt_for(engine, store, repo, client), owner=TrustedOwner(uid),
                      question=FACT_Q)  # fmt: skip
    assert len(client.responses.calls) == 1 and r.status == "verified"
    _, led = rows(engine, uid)
    assert [k for k, *_ in led] == ["reservation", "settlement"]
