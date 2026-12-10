"""CP9.6-B/C: the Match Lab Power & Tempo card and Training Ground topics 8-10.

Focus (owner, CP9.6-A acceptance): correct use of the accepted ratings service (the UI
computes nothing), accurate scores, ranks and wording, chart correctness, unavailable
states, progressive disclosure, and the static worked example reconciling exactly with
the production Goal Model and ratings service. Browser checks at three widths are in
``test_cp96_power_tempo_browser``.
"""

from __future__ import annotations

import json
import math

import pytest
from dash import html
from sqlalchemy import select

from diski9.app import power_tempo as pt
from diski9.app.challenge import training, training_pt
from diski9.db import make_engine
from diski9.db.schema import screener_results
from diski9.screener import example_league as ex
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt

from . import football_tools_store as S

BANNED = ("bet on", "back ", "edge over the market", "value bet", "sure thing")


def text_of(node) -> str:
    if node is None:
        return ""
    if isinstance(node, (str, int, float)):
        return str(node)
    if isinstance(node, (list, tuple)):
        return " ".join(text_of(x) for x in node)
    return text_of(getattr(node, "children", None))


def find(node, pred) -> list:
    out = []
    if pred(node):
        out.append(node)
    kids = getattr(node, "children", None)
    if isinstance(kids, (list, tuple)):
        for k in kids:
            out += find(k, pred)
    elif kids is not None and not isinstance(kids, (str, int, float)):
        out += find(kids, pred)
    return out


# ------------------------------------------------------------------ the store
@pytest.fixture(scope="module")
def world(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp96") / "store.sqlite"
    S.build(path)
    eng = make_engine(f"sqlite:///{path}")
    with eng.connect() as c:
        rows = c.execute(select(screener_results).where(screener_results.c.basis == "overall"))
        payloads = {r.fixture_id: (json.loads(r.payload) if isinstance(r.payload, str)
                                   else r.payload) for r in rows}  # fmt: skip
    yield eng, payloads
    eng.dispose()


@pytest.fixture(scope="module")
def vm_a():
    """A complete State A view model for the Example League fixture, built from the
    service exactly as ``power_tempo._compute`` builds it (the synthetic store's league
    is too small for league-relative scores)."""
    w = ex.worked_example()
    snap = ex.snapshot()
    h, a = ex.ID[ex.HOME], ex.ID[ex.AWAY]
    return {
        "status": "ok",
        "league": w["league"],
        "home": w["home"],
        "away": w["away"],
        "home_name": ex.HOME,
        "away_name": ex.AWAY,
        "environments": rt.league_scoring_environments([snap], ex.CUTOFF),
        "matchup": w["matchup"],
        "history": {
            "home": rt.team_history(snap, h, ex.CUTOFF),
            "away": rt.team_history(snap, a, ex.CUTOFF),
        },
    }


# ------------------------------------------------------------------ view model
def test_state_a_from_the_store_uses_the_service_unchanged(world):
    eng, payloads = world
    vm = pt.view_model(eng, S.FIX_A, payloads[S.FIX_A], S.NOW)
    # the synthetic EPL has raw ratings but too few rated teams for scores: stated, not 50
    assert vm["status"] == "scores_unavailable"
    assert vm["message"].startswith(
        rt.REASONS[vm["league"]["standardisation"]["power"]["reason"]].rstrip(".")
    )
    with eng.connect() as conn:
        from diski9.db.schema import fixtures

        row = conn.execute(select(fixtures).where(fixtures.c.id == S.FIX_A)).first()
        snap = rt.read_snapshot(conn, row.competition_id, row.season)
    from datetime import datetime

    lg = rt.league_ratings(snap, datetime.fromisoformat(payloads[S.FIX_A]["cutoff"]))
    assert vm["home"] == rt.team(lg, row.home_team_id)
    assert vm["away"] == rt.team(lg, row.away_team_id)


def test_example_view_model_matches_the_service(vm_a):
    assert vm_a["matchup"]["available"] and vm_a["home"]["display"]["power_score"] == "56.8"


def test_card_shows_service_display_strings(vm_a):
    card = pt.card(vm_a)
    txt = text_of(card)
    for team in (vm_a["home"], vm_a["away"]):
        d = team["display"]
        for key in ("power_score", "tempo_score", "power_rank", "tempo_rank"):
            assert d[key] in txt
    assert "50 = league average" in txt
    assert not any(b in txt.lower() for b in BANNED)


def test_level_one_hides_raw_numbers_level_three_has_them(vm_a):
    card = pt.card(vm_a)
    details = find(card, lambda n: isinstance(n, html.Details) and "pt-more" in
                   (getattr(n, "className", "") or ""))  # fmt: skip
    assert [text_of(d.children[0]) for d in details][-1] == "Technical details"
    tech = text_of(details[-1])
    default = text_of([c for c in card.children if c not in details and
                       getattr(c, "className", "") != "pt-more-list"])  # fmt: skip
    for team in (vm_a["home"], vm_a["away"]):
        raw = team["display"]["raw_power"]
        assert raw in tech and raw not in default  # raw ratings only in technical details
    assert vm_a["matchup"]["display"]["power_ratio"] in tech
    assert vm_a["matchup"]["display"]["power_ratio"] not in default


@pytest.mark.parametrize(
    "fixture,status,needle",
    [
        (S.FIX_UCL, "unavailable", "European competitions"),
        (S.FIX_PSL, "unavailable", "20 eligible matches this season (currently 12)"),
        (
            S.FIX_B,
            "scores_unavailable",
            "every team has played at least twice (2 still to qualify)",
        ),
    ],
)
def test_unavailable_states(world, fixture, status, needle):
    eng, payloads = world
    vm = pt.view_model(eng, fixture, payloads.get(fixture), S.NOW)
    assert vm["status"] == status and needle in vm["message"]
    txt = text_of(pt.card(vm))
    assert needle in txt and "How they compare" not in txt


def test_no_goal_model_estimate_shows_ratings_without_matchup(vm_a):
    vm = {**vm_a, "matchup": {"available": False, "reason": "matchup_requires_state_a_baseline"}}
    txt = text_of(pt.card(vm))
    assert rt.REASONS["matchup_requires_state_a_baseline"] in txt
    assert "How they compare" not in txt and vm_a["home"]["display"]["power_score"] in txt


def test_section_never_breaks_match_lab():
    class Broken:
        url = "x"

        def connect(self):
            raise RuntimeError("store down")

    out = pt.section(Broken(), {"fixture": {"id": 1}}, S.NOW)
    assert "temporarily unavailable" in text_of(out)
    assert pt.section(None, {"fixture": {"id": 1}}, S.NOW) is None


# ------------------------------------------------------------------ wording
def test_tempo_influence_uses_the_service_bands():
    f = pt.tempo_influence
    assert f(rt.tempo_effect_descriptor(-1.5)) == "Slightly lower-scoring influence"
    assert f(rt.tempo_effect_descriptor(1.4)) == "Slightly higher-scoring influence"
    assert f(rt.tempo_effect_descriptor(3.0)) == "Moderately higher-scoring influence"
    assert f(rt.tempo_effect_descriptor(-6.0)) == "Clearly lower-scoring influence"
    assert f(rt.tempo_effect_descriptor(0.0)) == "Neutral scoring influence"


def test_story_for_the_example_fixture():
    w = ex.worked_example()
    story = " ".join(pt.matchup_story(w["matchup"], ex.HOME, ex.AWAY, w["home"], w["away"]))
    assert story == (
        "Ashford have the stronger underlying scoring strength, but Brookvale's home "
        "advantage makes the contest more evenly matched. Despite their contrasting Tempo "
        "scores, the overall Tempo influence on this match is negligible. The model expects "
        "a fairly typical scoring environment for this league."
    )


# ------------------------------------------------------------------ charts
def test_scatter_axes_include_50_and_every_team(vm_a):
    fig = pt.scatter_figure(vm_a)
    xs = [x for tr in fig.data for x in tr.x]
    ys = [y for tr in fig.data for y in tr.y]
    xr, yr = fig.layout.xaxis.range, fig.layout.yaxis.range
    assert xr[0] < min([*xs, 50]) and xr[1] > max([*xs, 50])
    assert yr[0] < min([*ys, 50]) and yr[1] > max([*ys, 50])
    assert fig.layout.xaxis.title.text.startswith(
        "Tempo score"
    ) and fig.layout.yaxis.title.text.startswith("Power score")
    named = [tr for tr in fig.data if tr.text]
    assert [tr.text[0] for tr in named] == [vm_a["home"]["team_name"], vm_a["away"]["team_name"]]
    assert {tr.marker.color for tr in named} == {pt.HOME, pt.AWAY}
    assert len(xs) == len(vm_a["league"]["teams"])


def test_history_figure_follows_the_service_points(vm_a):
    for metric in ("power", "tempo"):
        fig = pt.history_figure(vm_a, metric)
        for tr, side in zip(fig.data, ("home", "away"), strict=True):
            pts = vm_a["history"][side]["points"]
            want = [p[f"{metric}_score"] if p.get("status") == "rated" else None for p in pts]
            assert list(tr.y) == want


def test_card_follows_the_analysis_card_before_the_selection_panel(world):
    from diski9.app.app import split_detail, with_power_tempo

    eng, payloads = world

    class Data:
        engine = eng

        @staticmethod
        def clock():
            return S.NOW

    detail = html.Div([html.Div("head"), html.Section("lab"), html.Div("bookmaker"),
                       html.P("note")], className="detail")  # fmt: skip
    body, ref = split_detail(detail)
    body = with_power_tempo(body, Data, payloads[S.FIX_A])
    assert [getattr(k, "id", None) for k in body.children][-1] == pt.CARD_ID
    assert len(body.children) == 3 and text_of(ref.children[0]) == "bookmaker"
    # no engine: Match Lab unchanged
    Data.engine = None
    assert (
        with_power_tempo(split_detail(detail)[0], Data, payloads[S.FIX_A]).children[-1].children
        == "lab"
    )


# ------------------------------------------------------------------ Training Ground
def test_topics_one_to_seven_unchanged_and_three_appended():
    anchors = [t[0] for t in training.TOPICS]
    assert anchors[:7] == ["tg-how-it-works", "tg-odds", "tg-combining", "tg-diversify",
                           "tg-recovery", "tg-estimated-goals", "tg-probabilities"]  # fmt: skip
    assert anchors[7:] == ["tg-power", "tg-tempo", "tg-power-tempo"]
    page = text_of([t[3]() for t in training_pt.TOPICS])
    assert "A likely winner is not necessarily a good bet" in page
    assert "underlying scoring strength according to our model" in page
    assert not any(b in page.lower() for b in BANNED)
    assert len(training.page().children[2].children) == 10  # ten navigation chips


def test_worked_example_reconciles_with_production():
    w = ex.worked_example()
    a, b = w["steps"]["Ashford"], w["steps"]["Brookvale"]
    # the C3-A design figures (also pinned by the C3-B golden test)
    assert (w["H"], w["A"]) == (1.7, 1.225)
    assert round(a["raw_power"], 4) == 157.0265 and w["away"]["display"]["power_score"] == "67.6"
    assert w["away"]["display"]["tempo_score"] == "63.8"
    assert (
        w["home"]["display"]["power_score"] == "56.8"
        and w["home"]["display"]["tempo_rank"] == "10th of 10"
    )
    # λ by the model formula equals the production estimate exactly
    lh = w["H"] * (b["strength"] / a["strength"]) * b["tempo"] * a["tempo"]
    assert lh == pytest.approx(w["lambda_home"], abs=1e-12) and w["check_lambda"]
    assert w["probabilities"] == gm.markets(w["lambda_home"], w["lambda_away"])
    assert round(100 * w["probabilities"]["home"], 1) == 40.7
    # standardisation: mean of scores is exactly 50 (population SD)
    scores = [t["power_score"] for t in w["league"]["teams"]]
    assert math.fsum(scores) / len(scores) == pytest.approx(50, abs=1e-9)


def test_worked_example_section_shows_every_step_and_the_given_parameters():
    sec = training_pt.worked_example_section()
    txt = text_of(sec)
    titles = [text_of(d.children[0]) for d in find(sec, lambda n: isinstance(n, html.Details))]
    for i in range(1, 16):
        assert any(t.startswith(f"{i}. ") for t in titles), i
    for needle in ("157.03", "67.6", "1.5117", "1.3756", "40.7%", "24.8%", "34.6%", "58.3%",
                   "k_s = 12", "k_t = 96", "taken as given", "Hypothetical"):  # fmt: skip
        assert needle in txt, needle
    # static: no inputs, sliders or callbacks in the worked example
    assert not find(sec, lambda n: type(n).__name__ in ("Input", "Slider", "RadioItems"))


def test_standard_deviation_only_in_expandable_detail():
    for _, _, _, body in training_pt.TOPICS:
        kids = body()
        top = [k for k in kids if not isinstance(k, html.Details)]
        assert "standard deviation" not in text_of(top).lower()
    detail = text_of([k for _, _, _, b in training_pt.TOPICS for k in b()
                      if isinstance(k, html.Details)]).lower()  # fmt: skip
    assert "standard deviation" in detail


# ------------------------------------------------------------------ CP9.6-B/C refinements
def test_tempo_help_describes_a_model_effect(vm_a):
    h, a = vm_a["home"], vm_a["away"]  # Brookvale -1.5% (decrease), Ashford +1.4% (increase)
    assert pt.tempo_help_text(a, "Ashford") == (
        "Ashford's Tempo increases the model's estimated goals for both teams by approximately "
        "1.4%, compared with neutral Tempo, all else being equal. This is a very small effect "
        "and is already included in the estimated goals."
    )
    assert pt.tempo_help_text(h, "Brookvale").startswith(
        "Brookvale's Tempo reduces the model's estimated goals for both teams by approximately 1.5%"
    )
    modest = {**a, "descriptors": {**a["descriptors"], "tempo_effect": rt.tempo_effect_descriptor(3.2)},
              "display": {**a["display"], "team_tempo_effect_pct": "+3.2%"}}  # fmt: skip
    assert "This is a modest effect" in pt.tempo_help_text(modest, "X")
    assert "matches involving" not in text_of(pt.card(vm_a)).lower()  # no observed-goals wording


def test_history_legend_and_power_tempo_movement_tables(vm_a):
    card = pt.card(vm_a)
    legend = find(card, lambda n: getattr(n, "className", "") == "pt-legend")
    assert legend and text_of(legend[0]).split() == [ex.HOME, ex.AWAY]
    move = find(card, lambda n: getattr(n, "id", None) == "pt-move")[0]
    kinds = [k.className for k in move.children]
    assert kinds.count("pt-move-power") == 2 and kinds.count("pt-move-tempo") == 2
    tempo_text = text_of([k for k in move.children if k.className == "pt-move-tempo"])
    for side in ("home", "away"):  # every rated point's service Tempo strings are shown
        for p in vm_a["history"][side]["points"]:
            if p.get("status") == "rated":
                assert p["display"]["tempo_score"] in tempo_text
                if p.get("change"):
                    assert p["change"]["movement"]["tempo"]["text"] in tempo_text
    fig = pt.scatter_figure(vm_a)
    assert (
        "higher-scoring" in fig.layout.xaxis.title.text
        and "stronger" in fig.layout.yaxis.title.text
    )


def test_view_model_is_per_fixture_no_stale_reuse(world):
    eng, payloads = world
    a = pt.view_model(eng, S.FIX_A, payloads[S.FIX_A], S.NOW)
    b = pt.view_model(eng, S.FIX_PSL, payloads[S.FIX_PSL], S.NOW)
    assert a is not b and a["message"] != b["message"]
    assert pt.view_model(eng, S.FIX_A, payloads[S.FIX_A], S.NOW) is a  # cached per fixture


def test_worked_example_intermediate_values_match_production_exactly():
    """Every step of the Training Ground example equals the production Goal Model and
    ratings service values (identical floats, not approximations)."""
    w = ex.worked_example()
    est = w["estimate"]
    for name, side in ((ex.HOME, "home_team"), (ex.AWAY, "away_team")):
        st = w["steps"][name]
        gm_team = est[side]
        rt_team = rt.team(w["league"], ex.ID[name])
        for key_step, key_gm in (("a_s", "attack_strength_k_s"), ("d_s", "defence_strength_k_s"),
                                 ("a_t", "attack_tempo_k_t"), ("d_t", "defence_tempo_k_t"),
                                 ("strength", "strength"), ("tempo", "tempo")):  # fmt: skip
            assert st[key_step] == gm_team[key_gm] == rt_team[key_gm], (name, key_step)
        assert st["raw_power"] == pytest.approx(rt_team["raw_power"], rel=1e-15)
        assert st["raw_tempo"] == pytest.approx(rt_team["raw_tempo"], rel=1e-15)
        assert st["tempo_effect_pct"] == pytest.approx(rt_team["team_tempo_effect_pct"], rel=1e-12)
    m = w["matchup"]
    assert m["lambda_home"] == w["lambda_home"] == est["lambda_home"]
    assert m["lambda_away"] == w["lambda_away"] == est["lambda_away"]
    assert m["matchup_tempo_multiplier"] == pytest.approx(
        w["steps"][ex.HOME]["tempo"] * w["steps"][ex.AWAY]["tempo"], rel=1e-15
    )
    assert w["probabilities"] == gm.markets(w["lambda_home"], w["lambda_away"])
    p = w["probabilities"]
    assert p["home"] + p["draw"] + p["away"] == pytest.approx(1, abs=1e-12)
    assert w["poisson_home"] == gm.poisson_pmf(w["lambda_home"], 6)
    # the displayed figures are the rounded production values
    txt = text_of(training_pt.worked_example_section())
    for value, places in ((w["steps"][ex.AWAY]["a_s"], 6), (w["steps"][ex.HOME]["strength"], 6),
                          (w["lambda_home"], 4), (m["matchup_tempo_multiplier"], 6)):  # fmt: skip
        assert f"{value:.{places}f}" in txt
    assert "100.1%" in txt and "rounding only" in txt and "fixed parameter" in txt


def test_training_precision_wording():
    txt = text_of([t[3]() for t in training_pt.TOPICS])
    assert (
        "83.333...%" in txt and "only a higher true chance gives a positive expected value" in txt
    )
    assert "lose about 4 on average" in txt
    assert "does not make leagues comparable" in txt
    assert (
        f"{gm.COMPETITION_MIN} eligible matches" in txt
        and f"at least {rt.SCORE_MIN_TEAMS} rated teams" in txt
    )
    assert "suggest a one-sided match" not in txt
    assert rt.SCORE_MIN_TEAMS == 10 and gm.TEAM_MIN == 2 and gm.COMPETITION_MIN == 20
