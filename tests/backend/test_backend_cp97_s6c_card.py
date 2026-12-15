"""CP9.7 single acceptance card (Option B), end to end on PostgreSQL (``app_0016``).

Through the production pieces: the sealed research and its revisions
(``PostgresResearchRepository``), the judgement thread (``PostgresJudgementRepository``),
the Your View desk built by ``create_app`` from the session flag and the schema
(``PostgresApprovalRecorder``, ``SharedProposalBook``, the run lock), and the
conversation's confirmation path. The research and the assessment are the offline
demonstration (scripted transport; no provider call).

A. an evidence-based reassessment: one acceptance card (never a revision); Accept makes it
   Lucy's current assessment; Your View "research" previews and applies her current
   assessment, recorded as a judgement source bound to the accepted snapshot.
B. a subjective reassessment (owner observation, no evidence): the same single card; the
   unaccepted reassessment is a Your View source only on explicit request (K-2).

And: "Not now" writes nothing and leaves the research as the "research" source; a stale
card writes nothing; a historical approved revision (the Newcastle record) keeps its
provenance as a "revision" source; a legacy pending conversation revision is
decline-only.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib

import pytest
import sqlalchemy as sa
from auth_helpers import FakeProvider, make_settings

from diski9.app import ScreenerData, create_app, lucy_your_view
from diski9.backend.auth import privileged as pv
from diski9.backend.db import transaction
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import your_view as yv
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy import cards, confirm
from diski9.lucy.collaboration import JudgementDesk
from diski9.lucy.demo import demo_runtime, ticking
from diski9.lucy.demo_model import demo_model
from diski9.lucy.demo_research import DemoAssessmentClient
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.production import principal_loader
from diski9.lucy.service import LucyService
from diski9.lucy.sessions import SessionStore
from diski9.research_providers.openai_responses import ASSESSMENT, OpenAIResponsesProvider
from tests import demo_store as D

APPS = "match_research.your_view_applications"
CONCRETE = "I disagree, the squad effect should be -0.25 instead. Please reassess."


def _owner(engine, uid):
    with transaction(engine) as conn:
        if pv.owner_count(conn) == 0:
            pv.bootstrap_owner(conn, uid, "S6C synthetic owner")
            return
        actor = conn.execute(sa.text("SELECT user_id FROM app.user_roles WHERE role = 'owner' "
                                     "LIMIT 1")).scalar_one()  # fmt: skip
        pv.grant_role(conn, actor, uid, "owner", "S6C synthetic owner")
        for f in pv.OWNER_FEATURES:
            pv.grant_feature(conn, actor, uid, f, "S6C synthetic owner")


S6V = pathlib.Path(__file__).resolve().parents[2] / "docs/architecture/phase9_cp97/s6_checks/s6v.sh"


def s6v_section2(engine, uid, *, sealed=None, mutate=lambda q: q):
    """The owner's S6V section-2 verdicts, run exactly as written in s6v.sh against these
    rows (owner, fixture, sealed hash and session start substituted)."""
    import re

    text = S6V.read_text()
    sec = text[text.index("=== 2.") : text.index('echo "=== 3.')]
    queries = re.findall(r'^V "(SELECT.*?)"$', sec, re.S | re.M)
    assert len(queries) == 3
    with transaction(engine) as conn:
        if sealed is None:
            sealed = conn.execute(sa.text(
                "SELECT r.record_hash FROM match_research.your_view_applications a JOIN "
                "match_research.runs r ON r.id = a.run_id WHERE a.user_id = :u"), {"u": uid}).scalar_one()  # fmt: skip
        out = []
        for q in queries:
            q = (mutate(q).replace("$W", f"user_id = '{uid}'").replace("$FIX", str(D.MAIN))
                 .replace("$SEALED", sealed).replace("$T1", "-infinity"))  # fmt: skip
            out.append(conn.execute(sa.text(q.replace(":", r"\:"))).scalar_one())
        return out


def _apps(engine, uid):
    with transaction(engine) as conn:
        return [dict(r) for r in conn.execute(sa.text(
            f"SELECT * FROM {APPS} WHERE user_id = :u ORDER BY id"), {"u": uid}).mappings()]  # fmt: skip


@pytest.fixture
def world(engine, tmp_path, monkeypatch):
    monkeypatch.setenv(lucy_your_view.APPLY_FLAG, "1")
    assert lucy_your_view.application_schema_ready(engine)
    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    import uuid

    from diski9.backend.auth import accounts as acct
    from diski9.backend.auth.provider import ProviderIdentity

    settings = make_settings()
    with transaction(engine) as conn:
        u = acct.ensure_app_user(conn, ProviderIdentity("supabase", f"s6c-{uuid.uuid4().hex}",
                                                        None, True))  # fmt: skip
        acct.complete_onboarding(conn, u, username=f"Sixc{uuid.uuid4().hex[:8]}",
                                 terms_version=settings.app_terms_version, accepted_terms=True,
                                 age_confirmed=True)  # fmt: skip
        uid = str(u)
    _owner(engine, uid)
    p = principal_loader(engine)(uid)
    assert p is not None and "lucy.research" in p.features
    clock = ticking(lambda: D.NOW)
    rt = dataclasses.replace(demo_runtime(store, clock),
                             repo_for=lambda o: PostgresResearchRepository(
                                 engine, user_id=str(o.user_id)))  # fmt: skip
    svc = LucyService(
        store=store, runtime=rt, model=demo_model(0), principal=lambda: p,
        judge=JudgementDesk(rt, OpenAIResponsesProvider(DemoAssessmentClient(0), ASSESSMENT,
                                                        clock=clock),
                            store=lambda u, actor: PostgresJudgementRepository(
                                engine, user_id=str(u), actor=actor),
                            run_in_thread=False),
        sessions=SessionStore(clock, history=InMemoryConversationStore(clock)),
    )  # fmt: skip
    from diski9.backend.auth.web import AuthRuntime

    # the competition backend (from the auth runtime; in-memory test identity provider, no
    # network) lets create_app build the production Your View desk (flag + schema)
    create_app(data, auth=AuthRuntime.create(engine, settings, FakeProvider()), lucy=svc)
    assert svc.your_view is not None and svc.your_view.available
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(uid, D.MAIN)].thread.join(30)
    svc.set_context(None, D.MAIN)
    lb = svc.your_view.live(D.MAIN)
    ctx = yv.LiveContext(D.MAIN, lb.stamp)
    v0 = yv.save_your_view(engine, p, ctx, yv.zero_state(), expected_version=0)
    return {"svc": svc, "engine": engine, "uid": uid, "p": p, "ctx": ctx, "v0": v0}


def _reassess(svc, monkeypatch=None, collaborative=False):
    """The owner's concrete point; R5 starts the paid (scripted) reassessment itself."""
    if collaborative:  # B: an owner observation the research did not assess
        import diski9.lucy.demo_research as dr

        real = dr.demo_assessment

        def subjective(payload):
            req = json.loads(payload["input"])
            req["owner_argument"]["elements"][0]["text"] = (
                "From what I've watched, their squad looks thinner.")  # fmt: skip
            out = real({**payload, "input": json.dumps(req)})
            out["outcome"] = "partial_agreement"
            for e in out["element_assessments"]:
                e["standing"] = "accepted_with_reservations"
            return out

        monkeypatch.setattr(dr, "demo_assessment", subjective)
    svc.send(None, CONCRETE, bound=svc.binding())


def _cards(svc):
    return [x for v in svc.cards_for(svc.open(), D.MAIN).values() for x in v]


def _preview_and_apply(svc, source):
    """The owner asks; the server builds the deterministic preview; the owner applies."""
    reply = svc.sessions.history.bind(svc._owner()[0].user_id).latest_reply_seq(D.MAIN)
    card = svc.propose_your_view({"source": source, "areas": ["squad"], "side": None},
                                 D.MAIN, reply_seq=reply)  # fmt: skip
    return card, reply


def _accept(svc):
    shown = _cards(svc)
    assert [c["act"] for _, c, _, _ in shown] == ["agree"]  # exactly one card, never decide
    tok, c, words, state = shown[0]
    assert words["title"] == cards.ACCEPT_TITLE and words["kind"] == "acceptance"
    assert state is None and c["x"]["scope"] == svc.research_view(D.MAIN)["unaccepted"]["scope"]
    return tok, words


def test_pathway_a_evidence_reassessment_accept_then_apply_current(world):
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _reassess(svc)
    tok, words = _accept(svc)
    assert words["go"] == "Accept reassessment" and "Your View is not changed" in words["cost"]
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == [] and v["assessment"]["kind"] == "research"  # nothing yet
    assert yv.get_your_view(engine, p, ctx).version == world["v0"].version
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agree_returned"
    v = svc.research_view(D.MAIN)
    assert v["assessment"]["kind"] == "accepted" and v["revisions"] == []
    assert v["assessment"]["values"]["squad"]["home"] == "-0.20"
    assert yv.get_your_view(engine, p, ctx).version == world["v0"].version  # Lucy only
    # Your View: a separate request, preview, explicit Apply - of her CURRENT assessment
    card, reply = _preview_and_apply(svc, "research")
    assert card and not card.get("refused"), card
    src = card["proposal"]["source"]
    assert (src["kind"], src["origin"]) == ("research", "judgement")
    assert src["hash"] == v["assessment"]["accepted_snapshot"]
    assert _apps(engine, uid) == []  # previewing writes nothing
    out = svc.apply_your_view(D.MAIN, reply, bound=svc.binding())
    assert out["outcome"] == "applied", out
    [row] = _apps(engine, uid)
    assert row["source_kind"] == "judgement" and row["thread_id"] is not None
    assert row["revision_seq"] is None and row["source_hash"] == src["hash"]
    saved = yv.get_your_view(engine, p, ctx)
    assert saved.version == world["v0"].version + 1
    assert saved.state["cats"]["squad"]["home"] == -0.20  # Lucy's accepted value
    others = [(k, s, x) for k, sides in saved.state["cats"].items() for s, x in sides.items()
              if (k, s) != ("squad", "home")]  # fmt: skip
    assert all(x == 0 for _, _, x in others) and saved.state["manual"] == {"home": 0.0, "away": 0.0}
    v = s6v_section2(engine, uid)  # the S6V source check passes for it
    assert v[0].startswith("PASS  one application, 1 -> 2, source judgement"), v
    assert v[1].startswith("PASS") and v[2].startswith("PASS"), v
    assert s6v_section2(engine, uid, sealed="0" * 64)[0].startswith("CHECK"), "not the sealed run"


def test_pathway_b_subjective_reassessment_unaccepted_only_on_explicit_request(world, monkeypatch):
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _reassess(svc, monkeypatch, collaborative=True)
    tok, _ = _accept(svc)
    # K-2: the unaccepted reassessment is a source only when asked for explicitly
    card, _ = _preview_and_apply(svc, "discussed")
    src = card["proposal"]["source"]
    assert (src["kind"], src["origin"]) == ("discussed", "judgement")
    card, _ = _preview_and_apply(svc, "research")  # "research" never picks it implicitly
    assert card["proposal"]["source"]["origin"] == "original"
    assert _apps(engine, uid) == [] and yv.get_your_view(engine, p, ctx).version == 1
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    card, reply = _preview_and_apply(svc, "research")
    assert card["proposal"]["source"]["origin"] == "judgement", card
    out = svc.apply_your_view(D.MAIN, reply, bound=svc.binding())
    assert out["outcome"] == "applied", out
    [row] = _apps(engine, uid)
    assert row["source_kind"] == "judgement" and row["revision_seq"] is None
    assert yv.get_your_view(engine, p, ctx).state["cats"]["squad"]["home"] == -0.20


def test_not_now_writes_nothing_and_research_stays_the_source(world):
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _reassess(svc)
    tok = _cards(svc)[0][0]
    svc.dismiss_card(tok)
    (_, _, words, state) = _cards(svc)[0]
    assert state == "dismissed" and "Nothing was saved" in words["later"]
    v = svc.research_view(D.MAIN)
    assert v["assessment"]["kind"] == "research" and v["unaccepted"] and v["revisions"] == []
    assert _apps(engine, uid) == [] and yv.get_your_view(engine, p, ctx).version == 1
    card, _ = _preview_and_apply(svc, "research")
    assert card["proposal"]["source"]["origin"] == "original"
    # deferred, not lost: the Research panel still offers the same acceptance
    assert svc.panel_tokens(D.MAIN).get("agree")


def test_stale_card_writes_nothing(world):
    svc, engine, uid = world["svc"], world["engine"], world["uid"]
    _reassess(svc)
    tok = _cards(svc)[0][0]
    svc.send(None, "Thanks. What about the weather?", bound=svc.binding())  # newer reply
    assert _cards(svc)[0][3] == "stale"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "stale"
    assert svc.research_view(D.MAIN)["assessment"]["kind"] == "research"
    card, reply = _preview_and_apply(svc, "research")
    assert card["proposal"]["source"]["origin"] == "original"
    # an application needs the preview the owner was shown
    assert svc.apply_your_view(D.MAIN, reply + 99, bound=svc.binding())["outcome"] != "applied"
    assert svc.apply_your_view(D.MAIN, reply - 1, bound=svc.binding())["outcome"] != "applied"
    assert _apps(engine, uid) == []
    assert confirm.verify(tok, user_id=uid)["act"] == "agree"


def _legacy_revision(svc, *, approve: bool):
    """A revision Lucy proposed from conversation before Option B (the Newcastle record is
    one, approved by the owner at the time); approved, if so, as it was then - through the
    research service itself, not the retired card."""
    _, owner = svc._owner()
    run_id = svc.research_view(D.MAIN)["run_id"]
    o = svc.desk._check(owner)
    raw = svc.desk._own_run(o, run_id).record["proposal"]
    raw = json.loads(json.dumps(raw).replace('"-0.15"', '"-0.20"'))
    seq = svc.desk.propose_revision(owner, run_id, raw, reason="legacy conversation revision")
    if approve:
        svc.desk._svc(o).decide_revision(run_id, seq, user_id=o.user_id, decision="approved",
                                         at=svc.runtime.clock())  # fmt: skip
    return run_id, seq


def test_historical_approved_revision_keeps_its_provenance(world):
    svc, engine, uid = world["svc"], world["engine"], world["uid"]
    run_id, seq = _legacy_revision(svc, approve=True)
    svc.send(None, "Please use your research for my view.", bound=svc.binding())  # a reply
    v = svc.research_view(D.MAIN)
    assert v["source"] == "revision" and v["revisions"][0]["decision"] == "approved"
    assert v["assessment"]["kind"] == "research" and v["assessment"]["anchor"]["kind"] == "revision"
    card, reply = _preview_and_apply(svc, "research")
    src = card["proposal"]["source"]
    assert (src["origin"], src["seq"]) == ("revision", seq)
    assert svc.apply_your_view(D.MAIN, reply, bound=svc.binding())["outcome"] == "applied"
    [row] = _apps(engine, uid)
    assert row["source_kind"] == "revision" and row["revision_seq"] == seq
    v = s6v_section2(engine, uid)
    assert v[0].startswith(
        f"PASS  one application, 1 -> 2, source revision (approved revision {seq}"
    ), v


def test_legacy_pending_conversation_revision_is_decline_only(world):
    svc = world["svc"]
    run_id, seq = _legacy_revision(svc, approve=False)
    p, _ = svc._owner()
    toks = svc.panel_tokens(D.MAIN)["decide"][seq]
    assert set(toks) == {"declined"}
    forged = confirm.mint(act="decide", user_id=p.user_id, fixture_id=D.MAIN,
                          reply_seq=confirm.verify(toks["declined"], user_id=p.user_id)["seq"],
                          run_id=run_id, revision=seq, decision="approved")  # fmt: skip
    assert svc.confirm_card(forged, bound=svc.binding())["outcome"] == "superseded"
    assert svc.research_view(D.MAIN)["revisions"][0]["decision"] is None
    assert svc.confirm_card(toks["declined"], bound=svc.binding())["outcome"] == "declined"
    assert svc.research_view(D.MAIN)["source"] == "original"
