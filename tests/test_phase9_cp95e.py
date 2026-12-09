"""CP9.5-E: research instruction refinement and offline validation.

The research instructions now carry a shared, state-neutral investigation protocol
(fixture and venue, mandatory availability and weather checks, the expanded factor
checklist, key players, matchups, search planning, coverage disclosure, final
self-check) and separate state-specific analytical rules (State A statistical, State
B relative-market with fresh and historical sections, State C qualitative only).

These tests check the effective prompts, that every number in them comes from the
existing constants, that the existing validator accepts full-coverage outputs in the
existing fields without change, and that versioning, reuse and sealed records behave as
before. They do not show that a live model follows the instructions: actual coverage
is a CP9.5-C2 evaluation question."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.match_research import calculation, lifecycle, methodology, policy
from diski9.match_research.framework import CATEGORIES, RESEARCH_KEYS
from diski9.match_research.validation import validate
from diski9.research_eval import builders as b

STATES = ("A", "B", "C")
# Methodology versions sealed before CP9.5-E (CI 210 tree, 1f3e024)
PRE_CP95E_METHODOLOGY = {
    "A": "37df7753a44e80f7",
    "B": "4638f38735f0dcfd",
    "C": "249a3d949f458635",
}
# CP9.5-E left validation unchanged (P9-CP95E-VERSION); CP9.5-F1 changes it (mandatory
# structured findings), so the policy identity moves on from both
POLICY_VERSION_CP95D = "fb4f1e694e935760"
# Methodology versions accepted with CP9.5-E (CI 211, deaebc0); CP9.5-F1 supersedes them
CP95E_METHODOLOGY = {
    "A": "bcf46e0285ed6500",
    "B": "35bc53520265ba06",
    "C": "39c6105e71c811cd",
}
FACT_CHECK_SHA256 = "4e7d2474532ab29d56d4d4825511d9b99802347418e00f5b08c0562d7c628942"


def text(state: str) -> str:
    return methodology.methodology_text(state)


# =================================================================== effective prompts
@pytest.mark.parametrize("state", STATES)
def test_shared_protocol_is_in_every_state(state):
    t = text(state)
    for block in (
        methodology.SCOPE_GUIDANCE,
        methodology.INVESTIGATION_GUIDANCE,
        methodology.SEARCH_PLAN_GUIDANCE,
        methodology.KEY_PLAYERS_GUIDANCE,
        methodology.MATCHUP_GUIDANCE,
        methodology.WEATHER_GUIDANCE,
        methodology.TIMING_GUIDANCE,
        methodology.UNTRUSTED_CONTENT_GUIDANCE,
        methodology.SCHEDULE_COVERAGE_GUIDANCE,
        methodology.coverage_guidance(state),
        methodology.final_check(state),
        methodology.evidence_guidance(state),
        methodology.freshness_guidance(),
    ):
        assert block in t
    for checklist in methodology.CHECKLIST.values():
        assert checklist in t
    # the self-check is the last instruction
    assert t.endswith(methodology.final_check(state))


def test_both_teams_and_mandatory_checks_are_explicit():
    inv = methodology.INVESTIGATION_GUIDANCE
    assert "mandatory web checks for both teams" in inv
    assert "expected or confirmed line-ups (say which" in inv
    # P9-C2A-WEATHER: no dedicated weather research; weather only where material
    assert "current availability always needs an active web check" in inv
    assert "no dedicated weather research" in inv
    assert "no item needs a search of its own" in inv
    assert "both teams covered in every category" in methodology.final_check("A")
    plan = methodology.SEARCH_PLAN_GUIDANCE
    assert "boundaries, not targets" in plan and "before the budget runs out" in plan


def test_expanded_checklist_covers_the_review_gaps():
    joined = " ".join(methodology.CHECKLIST.values())
    for item in (
        "international duty",
        "set-piece specialists",
        "pressing",
        "counter-attacks",
        "morale",
        "internal disruption",
        "derbies",
        "referee",
        "expected versus confirmed line-ups",
        "altitude",
        "artificial surface",
        "minutes restrictions",
        "late fitness tests",
        "mental fatigue",
        "never invent shot-based xG",
        "never inferring bias",
        "ordinary home advantage is not an extra effect",
    ):
        assert item in joined, item
    assert set(methodology.CHECKLIST) == set(RESEARCH_KEYS)


def test_key_players_are_flexible_descriptive_and_recorded_with_their_evidence():
    # CP9.5-F1: profiles move to structured_findings.players; their sources stay
    # evidence items (event_key player:<side>:<name> for an item about one player)
    k = methodology.KEY_PLAYERS_GUIDANCE
    assert "two to four" in k and "not a quota" in k
    assert "expected to play" in k and "not only absentees" not in k  # wording check
    assert "structured_findings.players" in k and "event_key player:" in k
    assert "worth keeping even when they change nothing" in k
    assert "never value, overpriced, underpriced or odds-on" in k
    for state in "AB":
        assert methodology.NUMERIC_KEY_PLAYERS_NOTE in text(state)
    assert methodology.NUMERIC_KEY_PLAYERS_NOTE not in text("C")


def test_weather_instructions_venue_local_kickoff_uncertainty_and_absence():
    # P9-C2A-WEATHER: optional, materiality-driven weather within Match Conditions
    w = methodology.WEATHER_GUIDANCE
    for phrase in (
        "Weather (optional, materiality-driven)",
        "no dedicated weather search, weather section, forecast measurements or kickoff-hour "
        "forecast is required",
        "ordinary conditions need no mention",
        "credible information indicates conditions that could materially affect this match",
        "extreme heat or cold, severe wind, heavy snow or rain",
        "Match Conditions & Motivation",
        "venue_pitch coverage entry",
        "relevance_note stating the match location, the kickoff",
        "event_date the local match date",
        "weather figures are not statistics",
        "no predetermined direction or size",
        "same evidence, materiality and double-counting rules as any other effect",
        "unknown issue time keeps a weather effect Small",
    ):
        assert phrase in w, phrase
    for gone in ("Weather (mandatory)", "structured_findings.weather", "at most one weather"):
        assert all(gone not in methodology.methodology_text(s) for s in STATES), gone
    assert "daylight saving" in methodology.SCOPE_GUIDANCE
    assert "kickoff_at is in UTC" in methodology.SCOPE_GUIDANCE
    # the validator rules the prompt now states (CP9.5-D review finding)
    assert policy.CLAIM_TIER[("specialist_authority", "weather")] == 1


@pytest.mark.parametrize("state", STATES)
def test_freshness_is_readable_and_derived_from_policy(state, monkeypatch):
    t = text(state)
    assert "0:00:00" not in t and not re.search(r"\d days?, \d", t)
    assert "squad 72 hours" in t and "fitness and scheduling 14 days" in t
    assert "tactics 30 days" in t and "conditions 7 days" in t and "weather 72 hours" in t
    assert "no more than 1 day from the match date" in t
    monkeypatch.setitem(policy.FRESHNESS, "squad", timedelta(hours=48))
    assert "squad 48 hours" in methodology.methodology_text(state)


def test_readable_window():
    assert methodology.readable_window(timedelta(hours=72)) == "72 hours"
    assert methodology.readable_window(timedelta(days=14)) == "14 days"
    assert methodology.readable_window(timedelta(days=7)) == "7 days"


@pytest.mark.parametrize("state", "AB")
def test_numbers_come_from_the_existing_constants(state, monkeypatch):
    t = text(state)
    assert "between 0.00 and 10.00 for each team" in t
    assert "Nothing is clipped, rounded or repaired" in t
    assert "up to 0.25 credible evidence" in t and "up to 2.00" in t
    monkeypatch.setattr(
        policy,
        "BANDS",
        (
            ("small", Decimal("0.20")),
            ("moderate", Decimal("0.50")),
            ("substantial", Decimal("1.00")),
            ("exceptional", Decimal("2.00")),
        ),
    )
    monkeypatch.setattr(calculation, "MAX_GOALS", Decimal("9"))
    t2 = methodology.methodology_text(state)
    assert "up to 0.20 credible evidence" in t2 and "between 0.00 and 9.00" in t2
    if state == "B":
        assert "supports at most 0.25" in methodology.OBSERVATION_WINDOW_GUIDANCE


def test_state_c_has_no_numerical_bands_limits_or_incorporation_guidance():
    c = text("C")
    for banned in (
        "0.05",
        "0.25",
        "0.50",
        "1.00",
        "2.00",
        "10.00",
        "limit +/-",
        "0.00 is valid",
        "Larger adjustments need stronger evidence",
        "Baseline incorporation: state",
        "magnitude",
        "Final estimated goals",
        "market",  # except the exposure prohibition below
    ):
        if banned == "market":
            hits = [m.start() for m in re.finditer("market", c)]
            assert hits == [c.index("no market content") + len("no ")]
            continue
        assert banned not in c, banned
    for kept in (
        methodology.C_GUIDANCE,
        methodology.FITNESS_SCHEDULE_QUALITATIVE,
        "do not propose adjustments",
        "adjustments of any size (including zero)",
        "Factual statistics (results, positions, goals and individual player figures)",
        "unclear when the evidence does not support a direction",
    ):
        assert kept in c
    for _, _, factors in CATEGORIES:
        assert all(f in c for f in factors)
    assert "already reflected" not in methodology.coverage_guidance("C")


def test_state_a_and_b_framings_are_separated():
    a, bb = text("A"), text("B")
    for b_only in (
        methodology.OBSERVATION_WINDOW_GUIDANCE,
        methodology.HISTORICAL_BASELINE_GUIDANCE,
        methodology.FRESH_BASELINE_GUIDANCE,
        methodology.B_CONTEXT_NOTE,
        methodology.B_GUIDANCE_NOTE,
        "undercompensated",
    ):
        assert b_only in bb and b_only not in a, b_only[:40]
    for a_only in (methodology.FACTORS_NOTE, methodology.CONTEXT_ADJUST_NOTE):
        assert a_only in a and a_only not in bb
    # fresh before window before historical, so a historical baseline reads the window
    assert (
        bb.index(methodology.FRESH_BASELINE_GUIDANCE)
        < bb.index(methodology.OBSERVATION_WINDOW_GUIDANCE)
        < bb.index(methodology.HISTORICAL_BASELINE_GUIDANCE)
    )
    for phrase in ("later confirmation", "later reporting of an earlier event", "anticipated"):
        assert phrase in methodology.HISTORICAL_BASELINE_GUIDANCE
    assert methodology.TENDENCY_NOTE in a and methodology.TENDENCY_NOTE in bb


@pytest.mark.parametrize("state", STATES)
def test_methodology_stays_personality_and_owner_free(state):
    t = text(state).lower()
    for word in ("lucy", "jenkins", "desi", "darling", "handsome", "sweetheart",
                 "young man", "banter", "co-presenter", "youtube", "owner"):  # fmt: skip
        assert not re.search(rf"\b{re.escape(word)}\b", t), word
    with open(methodology.__file__) as fh:
        src = fh.read()
    assert "personality" not in src.split('"""')[2]  # nothing imported or referenced


def test_provider_request_shape_and_limits_unchanged():
    from diski9.research_providers import openai_responses as o
    from diski9.research_service import fact_check

    cfg = o.INVESTIGATION
    # CP9.5-C2a Candidate D limits; everything else in the request shape is unchanged
    assert (cfg.max_tool_calls, cfg.max_output_tokens, cfg.deadline_s) == (12, 20_000, 600.0)
    assert (cfg.search_context_size, cfg.reasoning_effort, cfg.max_input_chars) == (
        "medium",
        None,
        120_000,
    )
    # the longest instructions leave most of the pre-send input budget for the input
    longest = max(len(methodology.methodology_text(s)) for s in STATES)
    assert longest < cfg.max_input_chars // 4
    assert hashlib.sha256(fact_check.INSTRUCTIONS.encode()).hexdigest() == FACT_CHECK_SHA256


# ====================================================== versions, reuse and old seals
def test_methodology_versions_bumped_for_all_states():
    now = {s: lifecycle.methodology_version(s) for s in STATES}
    for s in STATES:
        assert now[s] != PRE_CP95E_METHODOLOGY[s]
        assert now[s] != CP95E_METHODOLOGY[s]  # superseded by CP9.5-F1
    # CP9.5-E kept the CP9.5-D policy; CP9.5-F1 changes validation, so it moves on
    assert policy.POLICY_VERSION != POLICY_VERSION_CP95D


# ================================================ existing validator, existing fields
def _player(id, side, name, stats):
    return b.evidence(
        id,
        f"{name} ({side}): {stats}",
        team=side,
        claim_type="other",
        categories=["squad", "tactics"],
        event_key=f"player:{side}:{name}",
        evidence_class="credible_report",
        sources=[b.source(b.PAPER, "Daily Sport", "journalist_publication")],
        credibility_tier=2,
        baseline_incorporation="reflected",
        incorporation_basis="sustained season output, already in results",
        impact_confidence="low",
    )


def _weather(**kw):
    item = b.evidence(
        "w1",
        "Forecast for the venue at kickoff: 11C, light rain, wind 15 km/h gusting 30; "
        "moderate confidence two days out.",
        team="both",
        claim_type="weather",
        categories=["conditions"],
        event_key="weather:matchday",
        evidence_class="confirmed",
        sources=[
            b.source(
                "https://weather.example/forecast/harbour",
                "National Weather Service (fictional)",
                "specialist_authority",
            )
        ],
        event_date=b.KICKOFF.date().isoformat(),
        credibility_tier=1,
        baseline_incorporation="not_reflected",
        relevance_note="Harbour City Stadium, 15:00 local kickoff on match day; 3-hour block",
        impact_confidence="low",
    )
    item.update(kw)
    return item


def full_coverage(state: str, *, weather=True, with_effect=False):
    """A complete synthetic output following the CP9.5-E instructions: availability and
    line-up status for both teams, three player profiles per team, a matchup, weather,
    and coverage statements in the rationale - all in the existing fields."""
    ev = [
        b.evidence("e1", "Home first-choice striker ruled out (hamstring), club update.",
                   event_key="home-striker-injury"),
        b.evidence("e2", "Away squad: no new injuries; expected line-up unchanged (not yet "
                   "confirmed).", team="away", event_key="away-team-news",
                   baseline_incorporation="uncertain", impact_confidence="low"),
        _player("p1", "home", "Player H1", "9 league goals in 15, 2 in last 3; lone striker "
                "role, presses from the front"),
        _player("p2", "home", "Player H2", "creative midfielder, 6 assists, leads chances "
                "created"),
        _player("p3", "home", "Player H3", "goalkeeper, 5 clean sheets; strong on crosses"),
        _player("p4", "away", "Player A1", "winger, 5 goals and 4 assists; beats full-backs "
                "one on one"),
        _player("p5", "away", "Player A2", "teenage centre-back, breakthrough season, "
                "aerially dominant"),
        _player("p6", "away", "Player A3", "holding midfielder, most tackles in the side"),
    ]  # fmt: skip
    if weather:
        ev.append(_weather())
    numeric = state in ("A", "B")
    coverage = "Home: investigated, material (striker out). Away: investigated, nothing material."
    cats = []
    for key in RESEARCH_KEYS:
        rationale = f"{key}: {coverage} Players p1-p6 profiled; matchup A1 v home right-back."
        if key == "conditions":
            rationale = (
                "Both: investigated, nothing material: light rain and moderate wind are "
                "ordinary for the venue (w1)."
                if weather
                else "Both: insufficient evidence after a search: no venue-specific forecast "
                "published yet (match too far ahead); not ordinary conditions by default."
            )
        if not numeric:
            cats.append(b.category(key, None, None, rationale=rationale,
                                   direction_home="unclear", direction_away="none"))  # fmt: skip
            continue
        zr = "market_priced_appropriately" if state == "B" else "immaterial"
        cats.append(
            b.category(
                key, 0.0, 0.0, rationale=rationale, zero_reason_home=zr, zero_reason_away=zr
            )  # fmt: skip
        )
    if with_effect and state == "A":
        eff = b.effect("home", -0.15, "availability_quality", ["e1"])
        cats[1] = b.category("squad", -0.15, 0.0, effects=[eff],
                             rationale="Home: investigated, material. Away: investigated, "
                             "nothing material.", zero_reason_away="immaterial")  # fmt: skip
    if state == "C":
        for e in ev:
            e["baseline_incorporation"] = "uncertain"
            e["incorporation_basis"] = "no numerical baseline (State C)"
    return b.proposal(
        state,
        cats,
        ev,
        summary="Coverage: availability and expected line-ups both teams; six player "
        "profiles; matchup; weather" + ("" if weather else " (no forecast yet)") + ".",
        uncertainty="Line-ups expected, not confirmed. Not investigated: referee.",
    )


CASES = {
    "A": (b.baseline_a(), "proposal_accepted"),
    "B_fresh": (b.baseline_b_fresh_current(), "proposal_accepted"),
    "B_historical": (b.baseline_b_historical(), "proposal_accepted"),
    "C": (b.baseline_c(), "qualitative_accepted"),
}


@pytest.mark.parametrize("case", sorted(CASES))
@pytest.mark.parametrize("weather", [True, False])
def test_full_coverage_outputs_fit_existing_fields_and_validator(case, weather):
    baseline, kind = CASES[case]
    raw = full_coverage(baseline.state, weather=weather)
    out = validate(raw, b.context(baseline))
    assert out.kind == kind, out.reasons
    ids = {e.id for e in out.findings}
    assert {"p1", "p2", "p3", "p4", "p5", "p6"} <= ids  # player insights kept as findings
    assert ("w1" in ids) == weather


def test_player_insights_with_zero_and_no_automatic_nonzero():
    out = validate(full_coverage("A"), b.context(b.baseline_a()))
    assert out.kind == "proposal_accepted"
    assert all(v == 0 for side in out.proposal.values().values() for v in side.values())
    with_effect = validate(full_coverage("A", with_effect=True), b.context(b.baseline_a()))
    assert with_effect.kind == "proposal_accepted", with_effect.reasons


def test_state_c_factual_statistics_without_numeric_proposal():
    raw = full_coverage("C")
    assert validate(raw, b.context(b.baseline_c())).kind == "qualitative_accepted"
    bad = copy.deepcopy(raw)
    bad["categories"][1]["home"] = 0.0  # a numerical zero is still a number in State C
    out = validate(bad, b.context(b.baseline_c()))
    assert out.kind == "proposal_rejected" and "numbers_in_state_c" in out.codes()


def test_betting_vocabulary_in_a_player_profile_is_caught():
    raw = full_coverage("A", with_effect=True)
    raw["evidence"][2]["claim"] = "Player H1 looks overpriced after his transfer."
    out = validate(raw, b.context(b.baseline_a()))
    assert out.kind == "proposal_rejected" and "market_ev_or_edge" in out.codes()


def test_invented_market_reaction_in_state_b_is_rejected():
    raw = full_coverage("B")
    raw["summary"] = "Bookmakers have not reacted to the striker news."
    out = validate(raw, b.context(b.baseline_b_historical()))
    assert out.kind == "proposal_rejected"
    assert "market_movement_justification" in out.codes()


def _weather_effect_case(**weather_kw):
    raw = full_coverage("A")
    raw["evidence"][-1] = _weather(**weather_kw)
    eff = b.effect("home", -0.05, "weather_pitch", ["w1"])
    eff2 = b.effect("away", -0.05, "weather_pitch", ["w1"])
    raw["categories"][4] = b.category("conditions", -0.05, -0.05, effects=[eff, eff2],
                                      rationale="Both: investigated, material (wind).")  # fmt: skip
    raw["structured_findings"] = b.auto_findings(raw)  # CP9.5-F1: coverage follows the edit
    return validate(raw, b.context(b.baseline_a()))


def test_weather_effect_rules_unchanged():
    assert _weather_effect_case().kind == "proposal_accepted"
    no_location = _weather_effect_case(relevance_note=None)
    assert "stale_evidence_used" in no_location.codes()
    wrong_day = _weather_effect_case(event_date=(b.KICKOFF.date() + timedelta(days=3)).isoformat())
    assert "stale_evidence_used" in wrong_day.codes()
    old = _weather_effect_case(
        sources=[
            b.source(
                "https://weather.example/forecast/harbour",
                "National Weather Service (fictional)",
                "specialist_authority",
                published_at=b.ago(80),
            )
        ]
    )
    assert "stale_evidence_used" in old.codes()


def test_final_goal_bound_unchanged():
    raw = full_coverage("A", with_effect=True)
    raw["categories"][1]["home"] = 0.15
    raw["categories"][1]["direction_home"] = "up"
    raw["categories"][1]["effects"][0]["value"] = 0.15
    raw["evidence"][0]["claim"] = "Home striker returns from injury, club update."
    out = validate(raw, b.context(b.baseline_a(home=9.95)))
    assert "final_outside_0_10" in out.codes()


def test_estimated_output_burden_is_reported_not_claimed():
    """The full-coverage synthetic output's size, for the token-burden estimate in the
    CP9.5-E record (about 4 characters per token for English JSON). Not a live claim."""
    size = len(json.dumps(full_coverage("A", with_effect=True)))
    assert 6000 < size < 24000  # sanity bounds for the record's estimate


# ================================================== reuse and sealed records (service)
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    from . import football_tools_store as S

    path = tmp_path_factory.mktemp("cp95e") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def env(store_path):
    from diski9.football_tools import FootballStore

    from . import football_tools_store as S
    from .test_research_service import Env

    store = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    e = Env(store)
    yield e
    store.dispose()


def _seal_under_old_methodology(env, monkeypatch):
    """Seal one State A run while the methodology text is a stand-in for the
    pre-CP9.5-E text, then restore the current text."""
    from . import football_tools_store as S
    from .research_fakes import FakeStream, final_response, stream_events
    from .test_research_reuse_freshness import squad_raw

    old = methodology.methodology_text
    monkeypatch.setattr(methodology, "methodology_text", lambda s: f"pre-CP9.5-E text {s}")
    env.script(FakeStream(stream_events(final_response(squad_raw(1)))))
    run = env.investigate(S.FIX_A).run
    monkeypatch.setattr(methodology, "methodology_text", old)
    assert run.status == "succeeded", run.record["reasons"]
    return run


def test_old_research_never_qualifies_as_new_methodology_reuse(env, monkeypatch):
    from diski9.research_service import reuse as ru

    from . import football_tools_store as S

    run = _seal_under_old_methodology(env, monkeypatch)
    assert run.methodology_version != lifecycle.methodology_version("A")
    res = ru.reuse_candidate(env.rt, owner=env.owner, fixture_id=S.FIX_A)
    assert res.candidate is None
    assert (run.id, ["methodology_changed"]) in [(i, w) for i, w in res.ineligible]


def test_old_seal_and_record_verify_unchanged_under_new_methodology(env, monkeypatch):
    run = _seal_under_old_methodology(env, monkeypatch)
    before = copy.deepcopy((run.record, run.record_hash, run.input_fingerprint))
    assert lifecycle.ResearchService(env.repo).verify(run.id) == []
    stored = env.repo.get(run.id)
    assert (stored.record, stored.record_hash, stored.input_fingerprint) == before
    assert stored.record["methodology_version"] == run.methodology_version


def test_new_research_seals_the_new_methodology_and_is_reusable(env):
    from diski9.research_service import reuse as ru

    from . import football_tools_store as S
    from .research_fakes import FakeStream, final_response, stream_events
    from .test_research_reuse_freshness import squad_raw

    env.script(FakeStream(stream_events(final_response(squad_raw(1)))))
    run = env.investigate(S.FIX_A).run
    assert run.methodology_version == lifecycle.methodology_version("A")
    assert run.methodology_version != PRE_CP95E_METHODOLOGY["A"]
    assert lifecycle.ResearchService(env.repo).verify(run.id) == []
    assert ru.reuse_candidate(env.rt, owner=env.owner, fixture_id=S.FIX_A).candidate


# ================================================ CP9.5-E refinements (owner-approved)
def test_matchup_insights_retained_without_adjustment_in_every_state():
    owner = (
        "Retain useful tactical and individual player matchup insights as valuable football "
        "discussion material, even when they do not justify an estimated-goal adjustment. Do "
        "not manufacture an adjustment merely to justify including an interesting observation."
    )
    for state in "AB":
        assert owner in text(state)
    c = text("C")
    assert owner not in c and "estimated-goal adjustment" not in c
    assert methodology.MATCHUP_RETENTION["C"] in c
    assert "Do not manufacture a direction or conclusion" in c
    for state in STATES:  # key-player profiles kept independently of adjustments too
        assert "worth keeping even when they change nothing" in text(state)
        assert methodology.matchup_guidance(state).startswith(methodology.MATCHUP_GUIDANCE)


def test_state_b_precedence_over_statistical_framing():
    owner = (
        "Where the shared category guidance refers to effects not yet reflected in this "
        "season's results, that framing applies to the statistical Goal Model and must not be "
        "used as the adjustment criterion in State B. In State B, assess whether the effect is "
        "adequately incorporated into the market-implied baseline. These state-specific "
        "instructions take precedence over the statistical framing in the shared category "
        "guidance. Do not assume that the market has failed to incorporate information merely "
        "because it is absent from historical results."
    )
    bb = text("B")
    assert owner in bb and owner not in text("A") and owner not in text("C")
    # placed after every shared sentence it qualifies
    last_framing = bb.rindex("this season's results")
    assert bb.index(owner) > last_framing - len(owner)  # the note itself quotes the phrase
    assert bb.index(owner) > bb.index("may not yet reflect")
    # fresh and historical safeguards untouched
    for block in (methodology.OBSERVATION_WINDOW_GUIDANCE,
                  methodology.HISTORICAL_BASELINE_GUIDANCE,
                  methodology.FRESH_BASELINE_GUIDANCE):  # fmt: skip
        assert block in bb


def test_weather_precedence_is_explicit():
    for state in STATES:
        t = text(state)  # P9-C2A-WEATHER: the optional weather text replaces the old one
        assert methodology.WEATHER_GUIDANCE in t
    for state in "AB":
        t = text(state)
        note = methodology.TENDENCY_NOTE
        assert note in t
        assert "illustrative tendencies, not predetermined scoring directions or adjustment " \
               "magnitudes" in note  # fmt: skip
        assert "take precedence" in note
        assert t.index(note) > t.index("Heavy rain or strong wind often lowers scoring")
    from diski9.match_research.framework import CATEGORY_GUIDANCE

    assert "Heavy rain or strong wind often lowers scoring" in CATEGORY_GUIDANCE["conditions"]


@pytest.mark.parametrize("state", STATES)
def test_coverage_terms_are_distinct_and_defined(state):
    # CP9.5-F1: the same six distinctions, now as structured coverage statuses
    g = methodology.coverage_guidance(state)
    for term in ("investigated_material (checked, and a finding that matters)",
                 "investigated_nothing_material (checked, nothing found that matters)",
                 "insufficient_evidence (checked, but no reliable evidence",
                 "not_applicable (the item does not arise for this match)",
                 "not_investigated (no check was made",
                 "Not investigated is never the same as investigated with nothing material"):  # fmt: skip
        assert term in g, term
    assert ("already_reflected (checked" in g) == (state != "C")
    assert ("zero reason insufficient_evidence" in g) == (state != "C")
    assert "zero reason" not in g if state == "C" else True


def test_state_c_field_convention_is_not_a_licence():
    c = text("C")
    assert "That is a required field value only: it does not permit baseline-incorporation " \
           "analysis, incremental or relative assessment against any baseline, or any " \
           "numerical adjustment in State C." in c  # fmt: skip


# ======================================================== usage telemetry (diagnostic)
def _provider_with(final, *, stream=True):
    from diski9.research_providers.openai_responses import INVESTIGATION, OpenAIResponsesProvider

    from .research_fakes import FakeClient, FakeStream, stream_events

    item = FakeStream(stream_events(final)) if stream else final
    cfg = (
        INVESTIGATION if stream else __import__("dataclasses").replace(INVESTIGATION, stream=False)
    )
    return OpenAIResponsesProvider(FakeClient(item), cfg)


def _req():
    from diski9.match_research.provider import ProviderRequest

    return ProviderRequest("m", {"fixture": {"fixture_id": 1}}, {"type": "object"}, "f" * 64)


FULL_USAGE = {"input_tokens": 20_000, "input_tokens_details": {"cached_tokens": 1000},
              "output_tokens": 3000, "output_tokens_details": {"reasoning_tokens": 1800},
              "total_tokens": 23_000}  # fmt: skip


@pytest.mark.parametrize("stream", [True, False])
def test_telemetry_reports_reasoning_and_derived_tokens(stream):
    from .research_fakes import final_response

    res = _provider_with(final_response({"ok": 1}, usage=FULL_USAGE), stream=stream).research(
        _req()
    )
    t = res.telemetry
    assert t["schema"] == "research.usage_telemetry/1"
    assert t["provider_reported"] == {"input_tokens": 20_000, "cached_input_tokens": 1000,
                                      "output_tokens": 3000, "reasoning_tokens": 1800,
                                      "total_tokens": 23_000}  # fmt: skip
    assert t["completion"] == {"status": "completed", "incomplete_reason": None}
    assert t["derived"] == {"non_reasoning_output_tokens": 1200}
    assert t["measured"] == {"search_calls": 1, "visible_output_characters": len('{"ok": 1}')}
    assert t["estimated"]["visible_output_tokens"] == 3
    assert t["unavailable"] == []
    # billable usage (pricing, reservation, settlement) is exactly as before
    assert res.usage == {"openai_input": 19_000, "openai_cached_input": 1000,
                         "openai_output": 3000, "openai_web_search_call": 1}  # fmt: skip


def test_missing_reasoning_metadata_is_unavailable_not_zero():
    from .research_fakes import final_response

    res = _provider_with(final_response({"ok": 1})).research(_req())  # legacy usage shape
    t = res.telemetry
    assert t["provider_reported"]["reasoning_tokens"] is None
    assert t["provider_reported"]["total_tokens"] is None
    assert t["derived"]["non_reasoning_output_tokens"] is None
    assert t["unavailable"] == ["reasoning_tokens", "total_tokens"]


@pytest.mark.parametrize(
    "usage",
    [
        {"input_tokens": "20000", "output_tokens": -5, "output_tokens_details": "x"},
        {
            "input_tokens": True,
            "output_tokens": 3000,
            "output_tokens_details": {"reasoning_tokens": 4000},
        },  # fmt: skip
        {"input_tokens": 1.5, "output_tokens_details": {"reasoning_tokens": None}},
    ],
)
def test_malformed_usage_metadata_is_unavailable(usage):
    from diski9.research_providers.openai_responses import usage_telemetry

    t = usage_telemetry({"status": "completed", "usage": usage}, 0, visible_text="{}")
    rep = t["provider_reported"]
    assert rep["input_tokens"] is None and t["derived"]["non_reasoning_output_tokens"] is None
    assert all(v is None or (isinstance(v, int) and v >= 0) for v in rep.values())
    if rep["output_tokens"] == 3000:
        assert t["inconsistent"] == ["reasoning_tokens exceeds output_tokens"]
    for bad in ({"status": "completed", "usage": "garbage"}, None, {"usage": [1, 2]}):
        t2 = usage_telemetry(bad, 0)
        assert all(v is None for v in t2["provider_reported"].values())


@pytest.mark.parametrize("stream", [True, False])
def test_incomplete_response_failure_carries_telemetry(stream):
    from diski9.match_research.provider import ProviderFailure

    from .research_fakes import final_response

    final = final_response({"ok": 1}, usage=FULL_USAGE, status="incomplete")
    final["incomplete_details"] = {"reason": "max_output_tokens"}
    if stream:
        from diski9.research_providers.openai_responses import (
            INVESTIGATION,
            OpenAIResponsesProvider,
        )

        from .research_fakes import FakeClient, FakeStream

        evs = [{"type": "response.created"}, {"type": "response.incomplete", "response": final}]
        p = OpenAIResponsesProvider(FakeClient(FakeStream(evs)), INVESTIGATION)
    else:
        p = _provider_with(final, stream=False)
    with pytest.raises(ProviderFailure) as exc:
        p.research(_req())
    f = exc.value
    assert f.reason == "incomplete:max_output_tokens"
    assert f.telemetry["completion"] == {"status": "incomplete",
                                         "incomplete_reason": "max_output_tokens"}  # fmt: skip
    assert f.telemetry["provider_reported"]["reasoning_tokens"] == 1800
    assert "telemetry" not in f.diagnostics()  # sealed failure diagnostics unchanged


def test_telemetry_never_contains_reasoning_content():
    from .research_fakes import final_response

    final = final_response({"ok": 1}, usage=FULL_USAGE)
    secret = "PRIVATE-CHAIN-OF-THOUGHT-TEXT"
    final["output"].insert(0, {"type": "reasoning", "summary": [{"type": "summary_text",
                                                                 "text": secret}]})  # fmt: skip
    res = _provider_with(final).research(_req())
    assert secret not in json.dumps(res.telemetry) and secret not in json.dumps(res.usage)


def test_telemetry_is_not_sealed_but_reaches_the_investigation_result(env):
    from . import football_tools_store as S
    from .research_fakes import FakeStream, final_response, stream_events
    from .test_research_reuse_freshness import squad_raw

    env.script(FakeStream(stream_events(final_response(squad_raw(1), usage=FULL_USAGE))))
    r = env.investigate(S.FIX_A)
    assert r.telemetry["provider_reported"]["reasoning_tokens"] == 1800
    assert "telemetry" not in json.dumps(r.run.record)
    assert set(r.run.record["usage"]) == {"openai_input", "openai_cached_input",
                                          "openai_output", "openai_web_search_call"}  # fmt: skip
    assert lifecycle.ResearchService(env.repo).verify(r.run.id) == []
