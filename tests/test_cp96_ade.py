"""CP9.6 enhancement package, workstreams A, D and E (owner-approved 13 Dec 2026).

* A - League Outcome Statistics: home win / draw / away win over exactly the matches behind
  the league goals figure, shown in Match Lab "League Statistics" and given read-only to
  Lucy; the sealed research inputs and the ratings identity are byte-identical.
* D - Form Score retirement (option D-1): "Recent results" replaces "Recent form (Diski
  Form Score)"; Lucy's ``recent_form`` returns facts only; the engine payload is unchanged.
* E - Winning and losing streaks: one pure function over the full current-season league
  window, shared by the Match Lab and Lucy.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from dash import html
from sqlalchemy import select

from diski9.app import lab, power_tempo
from diski9.app.lab import render_detail
from diski9.db import make_engine
from diski9.db.schema import screener_results
from diski9.football_tools import FootballStore, research_context
from diski9.football_tools import ratings_tool as rtool
from diski9.football_tools.form_tool import recent_form
from diski9.football_tools.ratings_discussion import conversation_view
from diski9.ingestion.fixtures import store_fixtures
from diski9.lucy import assistant
from diski9.match_research import projection
from diski9.screener import cache, engine, streaks
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt
from diski9.screener.engine import Match, MatchStore

from . import football_tools_store as S
from . import lab_layout as L
from . import test_app as A
from .factories import fixture_item
from .test_app import EPL_FIX, T0, _find, _text

data, populated = A.data, A.populated  # the Match Lab fixtures of ``test_app``

STYLE = Path(__file__).resolve().parents[1] / "src/diski9/app/assets/style.css"
UTC_T = datetime(2026, 9, 1, 15, 0, tzinfo=T0.tzinfo)
H = timedelta(hours=1)
DAY = timedelta(days=1)


# ============================================================ synthetic stores
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp96_ade") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture(scope="module")
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def _payload(conn, fid):
    return json.loads(
        conn.execute(
            select(screener_results.c.payload).where(
                screener_results.c.fixture_id == fid,
                screener_results.c.superseded_at.is_(None),
                screener_results.c.basis == "overall",
            )
        ).scalar()
    )


# Extra results for the streak store (real ingestion, real classification, real cache).
LIVERPOOL_WINS = 10  # after Liverpool's last synthetic result (a win at NOW - 3 d)
CHELSEA_LOSSES = 3  # on top of Chelsea's two most recent synthetic losses


@pytest.fixture(scope="module")
def streak_path(store_path, tmp_path_factory):
    """The synthetic store plus a long Liverpool winning run (11, longer than the cached
    eight-match window) and a Chelsea losing run (5). Inside Liverpool's run: postponed,
    abandoned, awarded and play-off fixtures and a Champions League defeat - none of which
    may count or break the run. FIX_A's cache row is refreshed as production does."""
    dst = tmp_path_factory.mktemp("cp96_ade_streak") / "streak.sqlite"
    shutil.copy(store_path, dst)
    items, fid = [], 8100
    t = S.NOW - 60 * H

    def add(h, a, hg, ag, when, status="FT", league=S.EPL, rnd="Regular Season - 20"):
        nonlocal fid
        items.append(S._named(fixture_item(fid, h, a, league=league, season=2026, kickoff=when,
                                           ft=(hg, ag), status=status, round_name=rnd)))  # fmt: skip
        fid += 1

    for i in range(LIVERPOOL_WINS):
        add(S.LIVERPOOL, S.FILLERS[i % 10], 2, 0, t)
        if i == 3:
            add(S.LIVERPOOL, S.FILLERS[5], None, None, t + 1 * H, status="PST")
            add(S.FILLERS[6], S.LIVERPOOL, 1, 0, t + 2 * H, status="ABD")
            add(S.FILLERS[7], S.LIVERPOOL, 3, 0, t + 3 * H, status="AWD")
            add(S.FILLERS[8], S.LIVERPOOL, 2, 0, t + 3 * H + 30 * timedelta(minutes=1),
                rnd="Playoffs - 1")  # fmt: skip
            add(S.REAL_MADRID, S.LIVERPOOL, 4, 0, t + 4 * H, league=S.UCL,
                rnd="League Stage - 4")  # fmt: skip
        t += 5 * H
    for i in range(CHELSEA_LOSSES):
        add(S.CHELSEA, S.FILLERS[(i + 4) % 10], 0, 1, S.NOW - (58 - 5 * i) * H)
    eng = make_engine(f"sqlite:///{dst}")
    with eng.begin() as conn:
        store_fixtures(conn, items, lambda: S.NOW - H)
        cache.refresh(conn, [S.FIX_A], S.NOW, S.NOW)
    eng.dispose()
    return dst


@pytest.fixture(scope="module")
def streak_store(streak_path):
    st = FootballStore(f"sqlite:///{streak_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


@pytest.fixture(scope="module")
def streak_engine(streak_path):
    eng = make_engine(f"sqlite:///{streak_path}")
    yield eng
    eng.dispose()


# ====================================================== in-memory match helpers
def _m(fid, h, a, hg, ag, when, *, comp=39, season=2026, venue="home_ground", eligible=True,
       status="FT"):  # fmt: skip
    return Match(fid, when, comp, season, h, a, hg, ag, venue, eligible, "Regular Season - 1",
                 None, status, f"c{fid}")  # fmt: skip


def _season(n, *, start=UTC_T, comp=39):
    """``n`` eligible league matches among teams 1-10 with a fixed H/D/A pattern."""
    pat = ((2, 0), (1, 1), (0, 1), (3, 1), (0, 0))
    return [
        _m(i + 1, 1 + i % 10, 1 + (i + 3) % 10, *pat[i % 5], start + i * DAY, comp=comp)
        for i in range(n)
    ]


def _snap(matches, comp=39):
    return rt.RatingsSnapshot.from_matches(comp, 2026, matches, {t: f"T{t}" for t in range(1, 60)},
                                           competition="Test League")  # fmt: skip


def _t(component) -> str:
    return " ".join(_text(component).split())


def _hda(ms):
    return (
        sum(m.home_goals > m.away_goals for m in ms),
        sum(m.home_goals == m.away_goals for m in ms),
        sum(m.home_goals < m.away_goals for m in ms),
    )


# =============================================================== A. outcomes
def test_outcomes_count_exactly_the_goals_figure_matches():
    base = _season(30)
    cutoff = base[-1].kickoff + DAY
    extra = [
        # not eligible (postponed/abandoned/awarded/void/play-off are all ``stats_eligible``
        # False in the store); a neutral venue; another season and another competition
        _m(901, 1, 2, 5, 0, UTC_T + 2 * H, eligible=False, status="AWD"),
        _m(902, 3, 4, 0, 4, UTC_T + 3 * H, eligible=False, status="ABD"),
        _m(903, 5, 6, 0, 2, UTC_T + 4 * H, eligible=False),  # play-off round
        _m(904, 7, 8, 3, 0, UTC_T + 5 * H, venue="neutral"),
        _m(905, 1, 9, 4, 0, UTC_T + 6 * H, season=2025),
        _m(906, 2, 9, 0, 3, UTC_T + 7 * H, comp=40),
        _m(907, 4, 5, 6, 0, cutoff),  # kicks off exactly at the cutoff: excluded
        _m(908, 4, 5, 6, 0, cutoff + H),  # after the cutoff: excluded
    ]
    lg = rt.league_ratings(_snap(base + extra), cutoff)
    o, lr = lg["outcomes"], lg["league_rates"]
    assert o["available"] and o["matches"] == lr["matches"] == 30
    current = _snap(base + extra).store.league_matches(39, 2026, cutoff)
    assert [m.fixture_id for m in current] == [m.fixture_id for m in base]
    h, d, a = _hda(base)
    assert o["counts"] == {"home": h, "draw": d, "away": a} and h + d + a == 30
    assert (o["home"], o["draw"], o["away"]) == (h / 30, d / 30, a / 30)
    assert gm.league_frequencies(current)["home"] == o["home"]  # one implementation


def test_cutoff_exactly_at_kickoff_excludes_that_match():
    ms = _season(25)
    at = ms[-1].kickoff
    assert rt.league_ratings(_snap(ms), at)["outcomes"]["matches"] == 24
    assert rt.league_ratings(_snap(ms), at + timedelta(seconds=1))["outcomes"]["matches"] == 25


def test_below_twenty_matches_shows_the_not_enough_message():
    ms = _season(19)
    lg = rt.league_ratings(_snap(ms), ms[-1].kickoff + DAY)
    o = lg["outcomes"]
    assert not o["available"] and o["reason"] == "competition_matches_insufficient"
    assert (o["matches"], o["minimum"]) == (19, 20) and "counts" not in o
    text = _t(power_tempo._outcomes_block(lg))
    assert "Not enough completed league matches yet (19 of 20)." in text
    assert rt.league_ratings(_snap(_season(20)), UTC_T + 30 * DAY)["outcomes"]["available"]


def test_uefa_has_no_outcomes():
    o = rt.league_outcomes(_season(40, comp=2), 2)
    assert not o["available"] and o["reason"] == "european_competition"


def test_whole_percentages_are_never_rebalanced_and_counts_stay_exact():
    # 10 / 10 / 10 of 30: 33% each (99 in total), counts exact in the accessible label
    ms = [_m(i + 1, 1 + i % 10, 11 + i % 10, *((1, 0), (1, 1), (0, 1))[i % 3], UTC_T + i * H)
          for i in range(30)]  # fmt: skip
    lg = rt.league_ratings(_snap(ms), UTC_T + 40 * H)
    assert lg["outcomes"]["percent"] == {"home": 33, "draw": 33, "away": 33}
    block = power_tempo._outcomes_block(lg)
    bar = _find(block, lambda c: "pt-hda-bar" in str(getattr(c, "className", "")))[0]
    assert bar.role == "img"
    assert getattr(bar, "aria-label") == (
        "Test League results this season: 10 home wins, 10 draws, 10 away wins, from 30 matches"
    )
    assert "Home win 33% Draw 33% Away win 33% 30 matches" in _t(block)
    # half-up on exact fractions: 1/8 = 12.5% -> 13%
    assert rt._whole_pct(1, 8) == 13 and rt._whole_pct(67, 152) == 44


def test_outcomes_never_enter_league_rates_or_its_display():
    lg = rt.league_ratings(_snap(_season(30)), UTC_T + 40 * DAY)
    assert set(lg["league_rates"]) == {"available", "reason", "matches", "home_goals",
                                       "away_goals", "home_rate", "away_rate",
                                       "league_scoring_baseline", "display", "note"}  # fmt: skip
    assert set(lg["league_rates"]["display"]) == {"league_scoring_baseline", "home_rate",
                                                  "away_rate"}  # fmt: skip


def _vm(store_path, fid=S.FIX_A):
    eng = make_engine(f"sqlite:///{store_path}")
    with eng.connect() as conn:
        payload = _payload(conn, fid)
    power_tempo._CACHE.clear()
    vm = power_tempo.view_model(eng, fid, payload, S.NOW)
    eng.dispose()
    return vm, payload


def test_match_lab_league_statistics_section(store_path):
    vm, _ = _vm(store_path)
    o = vm["league"]["outcomes"]
    assert o["available"]
    sec = power_tempo._goals_section(vm)
    assert _text(sec.children[0]) == "League Statistics"
    t = _t(sec)
    assert "Average goals per match" in t and "goals per match on average" in t
    assert "Results this season" in t
    pct = o["percent"]
    assert (f"Home win {pct['home']}% Draw {pct['draw']}% Away win {pct['away']}% "
            f"{o['matches']} matches") in t  # fmt: skip
    assert "Descriptive league context, not a probability for this match." in t
    # the same matches as the goals sentence
    assert f"({vm['league']['league_rates']['matches']} matches)" in t
    segs = _find(sec, lambda c: "pt-hda-seg" in str(getattr(c, "className", "")))
    assert [s.className.split()[-1] for s in segs] == ["pt-hda-home", "pt-hda-draw",
                                                      "pt-hda-away"]  # fmt: skip
    css = STYLE.read_text()
    for cls, token in (("home", "--out-home"), ("draw", "--out-draw"), ("away", "--out-away")):
        assert f".pt-hda-{cls} {{ background: var({token}); }}" in css


def test_lucy_league_outcomes_equal_the_match_lab_figures(store, store_path):
    vm, payload = _vm(store_path)
    res = rtool.team_ratings(store, fixture_id=S.FIX_A)
    assert res.status == "ok" and res.data["research_state"] == "A"
    lo = res.data["league"]["league_outcomes"]
    o = vm["league"]["outcomes"]
    assert lo["available"] and lo["matches"] == o["matches"]
    assert (lo["home_win"], lo["draw"], lo["away_win"]) == tuple(
        f"{o['percent'][k]}%" for k in ("home", "draw", "away")
    )
    assert lo["counts"] == {"home_wins": o["counts"]["home"], "draws": o["counts"]["draw"],
                            "away_wins": o["counts"]["away"]}  # fmt: skip
    assert lo["as_of"] == payload["cutoff"] == vm["league"]["cutoff"].isoformat()
    assert "never a probability for this match" in lo["note"]
    # the model-facing conversation view carries them too (league context)
    view = conversation_view(res, focus=(S.LIVERPOOL, S.CHELSEA))
    assert view["league"]["league_outcomes"] == lo
    # league mode (no fixture) uses the same service; words-only mode gives none
    words = rtool.team_ratings_qualitative(store, fixture_id=S.FIX_A)
    assert "league_outcomes" not in words.data["league"]


def test_sealed_first_outcomes_use_the_sealed_cutoff_and_never_mix(store, monkeypatch):
    ctx = research_context(store, S.FIX_A)
    profile = ctx.data["research_input"]["statistical_profile"]
    res = rtool.team_ratings(store, fixture_id=S.FIX_A)
    lo = res.data["league"]["league_outcomes"]
    assert lo["as_of"] == profile["cutoff"]
    with store.read() as conn:
        snap = rt.read_snapshot(conn, S.EPL, 2026)
    at_seal = rt.league_ratings(snap, datetime.fromisoformat(profile["cutoff"]))
    seal_digest = profile["identity"]["calculation_digest"]
    assert at_seal["provenance"]["calculation_digest"] == seal_digest
    assert lo["counts"]["home_wins"] == at_seal["outcomes"]["counts"]["home"]
    # a research context whose matches differ from this read: no outcomes, never mixed
    real = rtool.research_context

    def drifted(st, fid):
        r = real(st, fid)
        p = r.data["research_input"]["statistical_profile"]
        p["identity"] = {**p["identity"], "calculation_digest": "0" * 64}
        return r

    monkeypatch.setattr(rtool, "research_context", drifted)
    lo2 = rtool.team_ratings(store, fixture_id=S.FIX_A).data["league"]["league_outcomes"]
    assert lo2 == {"available": False, "reason": "ratings_inconsistent"}
    # an existing sealed run: the sealed profile only, never a back-filled calculation
    sealed = rtool.sealed_ratings(ctx.data["research_input"])
    assert "outcomes" not in json.dumps(sealed, default=str)
    assert "not part of the sealed profile" in rtool.SEALED_OUTCOMES_NOTE
    src = (Path(rtool.__file__).parents[1] / "owner_tools/tools.py").read_text()
    assert "ratings_tool.SEALED_OUTCOMES_NOTE" in src


# --------------------------------------------- integrity: golden, byte-identical
def _h(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


# Recorded from the unchanged HEAD (7ad97d4) on the same deterministic synthetic store:
# canonical-JSON hashes and fingerprints of research inputs /2 and /1 and the profile.
GOLDEN = {
    S.FIX_A: ("47f3c8b9e010c5970c02a4fff870165d013efd0483e563a0c39615e56ea6b19c",
              "baac7ca9facab6f8c70105ddf95e3957e10ccc395b1f7dd5fdc5e52899f1e35a",
              "7161c85be47a8942f96941457f247693de591049bf86226e0a10435574c13abd"),
    S.FIX_B: ("f78d69dbc887af38ebcc4c8faa24ee5d5b924648ba369b094cef964284559931",
              "f78d69dbc887af38ebcc4c8faa24ee5d5b924648ba369b094cef964284559931",
              "ca02e8b3fdf3a0ce19e311756a06a0e3b32479f1af15f695744869f447cc374c"),
    S.FIX_C: ("5156ad086ee5ea600e88885bed514e5d365604fef21888939f50121c1c016bf6",
              "5156ad086ee5ea600e88885bed514e5d365604fef21888939f50121c1c016bf6",
              "4d2d5274913b8eb12bcb7f72c20c3cf5dd517ff33629ff93def6cf2df1219d53"),
}  # fmt: skip
GOLDEN_PROFILE = "8972791344c53a8eb9a746f0b32f1ca6d51d9f05a120f83472240483ad387147"
GOLDEN_RATING_ID = "ptr1:f36e1bd86f66144edc3232d106ada7cf"
GOLDEN_DIGEST = "f52cbbba4382cd434702cc47655034877aa855493088eb42593138581d4f7d57"
PROFILE_KEYS = ["available", "contract", "cutoff", "identity", "league", "matchup", "note",
                "provenance", "reason", "teams"]  # fmt: skip
PROFILE_LEAGUE_KEYS = ["away_rate", "competition", "display", "early_season_wording",
                       "home_rate", "league_early_season", "league_scoring_baseline",
                       "league_scoring_note", "matches", "rated_teams", "scores",
                       "season_label", "season_teams"]  # fmt: skip


def test_research_inputs_and_profile_are_byte_identical_to_head(store):
    for fx, (h2, fp2, h1) in GOLDEN.items():
        ri = research_context(store, fx).data["research_input"]
        v1 = {k: v for k, v in ri.items() if k != "statistical_profile"}
        v1["input_version"] = projection.INPUT_VERSION_V1
        assert (_h(ri), projection.fingerprint(ri), _h(v1)) == (h2, fp2, h1), fx
        assert projection.fingerprint(v1) == h1
    p = research_context(store, S.FIX_A).data["research_input"]["statistical_profile"]
    assert _h(p) == GOLDEN_PROFILE
    assert sorted(p) == PROFILE_KEYS and sorted(p["league"]) == PROFILE_LEAGUE_KEYS
    assert "outcomes" not in json.dumps(p, default=str)
    assert p["identity"]["rating_id"] == GOLDEN_RATING_ID
    assert p["identity"]["calculation_digest"] == GOLDEN_DIGEST


def test_engine_version_is_unchanged():
    assert engine.ENGINE_VERSION == "3.1.0"


# ============================================================ D. Recent results
FORBIDDEN = ("Form Score", "out of 5", "League Form Score average", "Venue context",
             "Form Difference", "form difference", "form_score", "league average form")  # fmt: skip


def _investigate(d):
    return L.panel(d, "investigate")


def test_recent_results_card_replaces_the_form_score(data):
    r, ov, off = data.detail(EPL_FIX)
    d = render_detail(r, ov, off, "1X2", data)
    inv = _investigate(d)
    card = _find(inv, lambda c: "inv-form" in str(getattr(c, "className", "")))[0]
    assert _text(card.children[0]) == "Recent results"
    t = _text(card)
    for bad in FORBIDDEN:
        assert bad not in _text(d), bad
    assert "Most recent first." in t
    # the results window and match list are the payload's, unchanged
    rows = _find(card, lambda c: getattr(c, "className", None) == "recent-row")
    assert len(rows) == 2
    for row, s in zip(rows, ("home", "away"), strict=True):
        chips = _find(row, lambda c: str(getattr(c, "className", "")).startswith("res res-"))
        assert "-".join(_text(c) for c in chips) == r["teams"][s]["form"]["sequence"]
        assert _text(row).startswith(r["teams"][s]["team"])
    matches = [c for c in _find(card, lambda c: isinstance(c, html.Details))
               if _text(c.children[0]) == "Recent league matches"]  # fmt: skip
    assert len(matches) == 1 and not getattr(matches[0], "open", False)
    for s in ("home", "away"):
        for m in r["teams"][s]["form"]["matches"]:
            assert m["opponent"] in _text(matches[0]) and m["score"] in _text(matches[0])


def test_recent_facts_line_from_the_payload(data):
    r, *_ = data.detail(EPL_FIX)
    for s in ("home", "away"):
        rows = r["teams"][s]["form"]["matches"]
        n = len(rows)
        w, dr, lo = (sum(m["result"] == x for m in rows) for x in "WDL")
        gf = sum(int(m["score"].split("-")[0]) for m in rows)
        ga = sum(int(m["score"].split("-")[1]) for m in rows)
        expect = f"Last {n} league matches: W{w} D{dr} L{lo} · scored {gf}, conceded {ga}"
        # no league position here: the League positions card is the single place for it
        assert lab.recent_facts(r, s) == expect


def test_short_and_empty_windows_and_old_payloads_render(data):
    r, *_ = data.detail(EPL_FIX)
    old = json.loads(json.dumps(r))
    # an old payload keeps every dormant Form Score field: they are simply not shown
    assert old["teams"]["home"]["form"]["display"] and "league_benchmark" in old["match_result"]
    form = old["teams"]["home"]["form"]
    form["matches"] = form["matches"][:2]
    form["sequence"] = "-".join(m["result"] for m in form["matches"])
    old["teams"]["away"]["form"].update(matches=[], sequence="")
    old.pop("league_position")
    old.pop("config")
    t = _t(lab.recent_results(old, {"home": None, "away": None}))
    assert "2 league matches so far: " in t and "No league matches yet" in t
    for bad in FORBIDDEN:
        assert bad not in t


def test_goal_model_and_probabilities_unchanged_by_the_card(data):
    r, ov, off = data.detail(EPL_FIX)
    before = json.dumps(r, sort_keys=True)
    render_detail(r, ov, off, "1X2", data)
    assert json.dumps(r, sort_keys=True) == before  # the payload is read, never changed


def test_lucy_recent_form_returns_facts_only(streak_store):
    res = recent_form(streak_store, S.FIX_A)
    assert res.status == "ok" and res.data["order"] == "most_recent_first"
    dump = json.dumps(res.data) + " ".join(res.notes)
    for bad in FORBIDDEN + ("league_form_score_average", "form_difference"):
        assert bad not in dump, bad
    home = res.data["teams"]["home"]
    assert set(home) == {"team", "results_most_recent_first", "matches_listed", "won", "drawn",
                         "lost", "goals_for", "goals_against", "league_position",
                         "limited_data", "matches", "streak"}  # fmt: skip
    notes = " ".join(res.notes)
    assert "most recent first" in notes
    assert "already uses" in notes and "never an automatic" in notes
    assert "counted twice" in notes and "Match Context adjustment" in notes
    assert "not Power" in notes and "describes the past, not the next result" in notes


def test_lucy_instructions_and_tool_descriptions_have_no_form_score():
    rules = assistant.WORKSPACE_RULES
    assert "Form Score" not in rules
    m = re.search(r"- Recent form: (.*?)\n", rules, re.S)
    rule = m.group(1)
    for phrase in ("recent_form", "Keep three things apart", "Power", "already includes",
                   "describes the past, not the next result", "never an automatic",
                   "counted twice", "Match Context adjustment",
                   "never a probability for this match"):  # fmt: skip
        assert phrase in rule, phrase
    from diski9.lucy import registry

    src = Path(registry.__file__).read_text()
    assert "Form Score" not in src
    assert "streak" in src and "home win, draw and away win" in src


# ================================================================ E. streaks
@pytest.mark.parametrize(
    "seq, expected",
    [
        ("", None),
        ("W", None),
        ("WW", None),  # two: no streak
        ("LLD", None),
        ("WWW", ("won", 3)),
        ("LLL", ("lost", 3)),
        ("WWWD", ("won", 3)),  # a draw ends the run
        ("LLLLW", ("lost", 4)),
        ("W" * 11 + "L", ("won", 11)),  # true length, beyond eight
        ("WLWLWL", None),  # alternation
        ("DDDDD", None),  # draws: no indicator of any kind
        ("DWWW", None),  # the run must start at the most recent result
    ],
)
def test_streak_rule(seq, expected):
    assert streaks.streak(list(seq)) == expected


def test_labels_are_exact():
    assert streaks.label("won", 4) == "Won last 4"
    assert streaks.label("lost", 11) == "Lost last 11"
    assert set(streaks.LABEL) == {"won", "lost"}


def _store(matches):
    return MatchStore.from_matches(matches, {t: f"T{t}" for t in range(1, 60)}, {39: "L"})


def _team_run(results, *, team=1, start=UTC_T, season=2026, comp=39, first_id=1):
    """Team ``team`` plays opponents 20+ with ``results`` (oldest first)."""
    score = {"W": (2, 0), "D": (1, 1), "L": (0, 1)}
    return [_m(first_id + i, team, 20 + i, *score[r], start + i * DAY, season=season, comp=comp)
            for i, r in enumerate(results)]  # fmt: skip


def test_full_season_window_beyond_eight_and_season_start():
    ms = _team_run("DL" + "W" * 12)
    st = _store(ms)
    s = streaks.team_streak(st, 1, 39, 2026, ms[-1].kickoff + H)
    assert s == {"kind": "won", "length": 12, "matches_considered": 14,
                 "as_of": (ms[-1].kickoff + H).isoformat()}  # fmt: skip
    # season start: a run from the first match of the season counts its true length only
    ms = _team_run("LLL")
    assert streaks.team_streak(_store(ms), 1, 39, 2026, ms[-1].kickoff + H)["length"] == 3
    ms = _team_run("WW")  # fewer than three matches: none
    assert streaks.team_streak(_store(ms), 1, 39, 2026, ms[-1].kickoff + H) is None


def test_no_carry_across_seasons_or_competitions():
    last = _team_run("WWWWW", season=2025, start=UTC_T - 100 * DAY)
    this = _team_run("WW", first_id=50)
    cup = _team_run("L", comp=45, first_id=80, start=UTC_T + 1 * DAY + H)
    st = _store(last + this + cup)
    assert streaks.team_streak(st, 1, 39, 2026, UTC_T + 10 * DAY) is None  # 2, not 7
    this3 = _team_run("WWW", first_id=50)
    st = _store(last + this3 + cup)  # the cup defeat neither counts nor breaks it
    assert streaks.team_streak(st, 1, 39, 2026, UTC_T + 10 * DAY)["length"] == 3


def test_cutoff_boundary_and_ineligible_matches_inside_a_run():
    ms = _team_run("LWWW")
    st = _store(ms)
    at = ms[-1].kickoff  # kicks off exactly at the cutoff: not yet in the window
    assert streaks.team_streak(st, 1, 39, 2026, at) is None
    assert streaks.team_streak(st, 1, 39, 2026, at + timedelta(seconds=1))["length"] == 3
    # postponed / abandoned / awarded / void / play-off inside the run (ineligible)
    inside = [_m(90 + i, 1, 40 + i, 0, 3, ms[1].kickoff + (i + 1) * H, eligible=False,
                 status=s) for i, s in enumerate(("PST", "ABD", "AWD", "CANC", "FT"))]  # fmt: skip
    st = _store(ms + inside)
    assert streaks.team_streak(st, 1, 39, 2026, at + H)["length"] == 3


def test_streak_agrees_with_the_cached_eight_match_sequence():
    import random

    rnd = random.Random(96)
    for _ in range(200):
        results = "".join(rnd.choice("WWDLL") for _ in range(rnd.randint(0, 20)))
        ms = _team_run(results) + _team_run("W" * 3, team=5, first_id=500)
        st = _store(ms)
        cutoff = UTC_T + 40 * DAY
        fx = SimpleNamespace(id=999, competition_id=39, season=2026, home_team_id=1,
                             away_team_id=5, kickoff_utc=cutoff)  # fmt: skip
        payload = engine.compute_fixture(st, fx, cutoff, "overall")
        seq = payload["teams"]["home"]["form"]["sequence"]
        s = streaks.team_streak(st, 1, 39, 2026, cutoff)
        recent = results[::-1]
        assert seq == "-".join(recent[:8])
        assert streaks.streak(list(recent)) == ((s["kind"], s["length"]) if s else None)
        if s:
            assert streaks.consistent_with_sequence(s, seq)
            assert streaks.streak(seq.split("-")[: s["length"]] or [])[0] == s["kind"]
        else:
            # the cached prefix never shows a run of three or more that the season lacks
            assert streaks.streak(seq.split("-") if seq else []) is None


def test_inconsistent_store_read_shows_no_streak():
    s = {"kind": "won", "length": 3}
    assert streaks.consistent_with_sequence(s, "W-W-W-L")
    assert not streaks.consistent_with_sequence(s, "W-W-W-W")  # cached shows a longer run
    assert not streaks.consistent_with_sequence(s, "W-L-W")
    assert not streaks.consistent_with_sequence({"kind": "won", "length": 5}, "W-W-W")
    assert streaks.consistent_with_sequence({"kind": "won", "length": 11}, "-".join("W" * 8))
    assert not streaks.consistent_with_sequence(s, "")


def test_match_lab_and_lucy_agree_on_streaks(streak_store, streak_engine):
    with streak_engine.connect() as conn:
        payload = _payload(conn, S.FIX_A)
    home_seq = payload["teams"]["home"]["form"]["sequence"]
    away_seq = payload["teams"]["away"]["form"]["sequence"]
    assert home_seq == "-".join("W" * 8) and away_seq.startswith("L-L-L-L-L")
    ml = lab.streaks_for(SimpleNamespace(engine=streak_engine), payload)
    lucy = recent_form(streak_store, S.FIX_A).data["teams"]
    expected = {"home": ("won", LIVERPOOL_WINS + 1), "away": ("lost", CHELSEA_LOSSES + 2)}
    for side, (kind, n) in expected.items():
        assert (ml[side]["kind"], ml[side]["length"]) == (kind, n)
        assert ml[side]["as_of"] == payload["cutoff"]
        st = lucy[side]["streak"]
        assert {k: st[k] for k in ("kind", "length", "matches_considered", "as_of")} == ml[side]
        assert st["label"] == streaks.label(kind, n)
    # Liverpool's postponed, abandoned, awarded, play-off and Champions League matches
    # inside the run neither count nor break it; the window is the full season
    assert ml["home"]["length"] > 8
    card = lab.recent_results(payload, ml)
    pills = _find(card, lambda c: "streak-pill" in str(getattr(c, "className", "")))
    assert [(p.children[0], p.className) for p in pills] == [
        (f"Won last {LIVERPOOL_WINS + 1}", "streak-pill streak-won"),
        (f"Lost last {CHELSEA_LOSSES + 2}", "streak-pill streak-lost"),
    ]
    # the accessible text says the same words, with "most recent league matches"
    assert _text(pills[0]).replace(" :", ":") == (
        f"Won last {LIVERPOOL_WINS + 1}: the {LIVERPOOL_WINS + 1} most recent league matches "
        "this season"
    )
    assert pills[0].children[1].className == "sr-only"
    t = _t(card)
    assert lab.STREAK_WINDOW_NOTE in t and "Most recent first." in t
    assert t.count("res-") == 0  # chips are classes, not text
    for row in _find(card, lambda c: getattr(c, "className", None) == "recent-row"):
        chips = _find(row, lambda c: str(getattr(c, "className", "")).startswith("res res-"))
        assert len(chips) == 8  # the visible window stays the cached eight per team


def test_no_pill_without_a_store_or_below_three(data):
    r, ov, off = data.detail(EPL_FIX)
    t = _text(lab.recent_results(r, None))
    assert "Won last" not in t and "Lost last" not in t
    assert lab.STREAK_WINDOW_NOTE not in t
    assert lab.streaks_for(SimpleNamespace(), r) is None


def test_streak_pill_tokens_and_no_other_indicators():
    css = STYLE.read_text()
    for token, value in (("--streak-won", "#7ee08f"), ("--streak-won-dim", "rgba(63, 185, 80, 0.13)"),
                         ("--streak-won-line", "rgba(63, 185, 80, 0.45)"),
                         ("--streak-lost", "#ff9a93"),
                         ("--streak-lost-dim", "rgba(248, 81, 73, 0.12)"),
                         ("--streak-lost-line", "rgba(248, 81, 73, 0.45)")):  # fmt: skip
        assert f"{token}: {value};" in css
    assert "color: var(--streak-won); background: var(--streak-won-dim)" in css
    assert "color: var(--streak-lost); background: var(--streak-lost-dim)" in css
    src = Path(streaks.__file__).read_text() + Path(lab.__file__).read_text()
    for word in ("Unbeaten", "Winless", "Drew last", "in form", "slump"):
        assert word not in src


# ================================================== browser: three widths, screenshots
ADE_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    await p.goto(PAGE);
    await p.waitForSelector('#pt-card');
    const stats = p.locator('details.pt-more', { hasText: 'League Statistics' });
    await stats.locator('summary').focus(); await p.keyboard.press('Enter');
    r.statsOpen = await stats.evaluate(d => d.open);
    r.legend = await p.locator('.pt-hda-legend').innerText();
    r.barLabel = await p.locator('.pt-hda-bar').getAttribute('aria-label');
    r.segColours = await p.locator('.pt-hda-seg').evaluateAll(es => es.map(e => getComputedStyle(e).backgroundColor));
    r.segWidths = await p.locator('.pt-hda-seg').evaluateAll(es => es.map(e => e.getBoundingClientRect().width));
    r.barWidth = await p.locator('.pt-hda-bar').evaluate(e => e.getBoundingClientRect().width);
    r.pills = await p.locator('.streak-pill').evaluateAll(es => es.map(e => ({
      text: e.childNodes[0].textContent,
      hidden: e.querySelector('.sr-only').getBoundingClientRect().width <= 1, colour: getComputedStyle(e).color, bg: getComputedStyle(e).backgroundColor,
      fits: e.getBoundingClientRect().right <= window.innerWidth && e.scrollWidth <= e.clientWidth + 1 })));
    r.overflow = await p.evaluate(() => document.scrollingElement.scrollWidth - window.innerWidth);
    if (SHOTS) {
      await (await p.$('details.pt-more[open]')).screenshot({ path: `${SHOTS}/ade_league_statistics_${w}.png` });
      await (await p.$('.inv-form')).screenshot({ path: `${SHOTS}/ade_recent_results_${w}.png` });
    }
    out.widths[w] = r;
    await ctx.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_league_statistics_and_recent_results_in_the_browser(store_path, streak_engine):
    import os
    import subprocess
    import threading

    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from dash import Dash
    from werkzeug.serving import make_server

    from diski9.app.app import ASSETS

    vm, _ = _vm(store_path)
    with streak_engine.connect() as conn:
        payload = _payload(conn, S.FIX_A)
    st = lab.streaks_for(SimpleNamespace(engine=streak_engine), payload)
    app = Dash(__name__, assets_folder=str(ASSETS), title="CP9.6 ADE")
    app.layout = html.Div(
        [
            html.Div(power_tempo.card(vm), className="detail"),
            html.Div(
                lab._as_card(lab.recent_results(payload, st), "inv-form"), className="inv-grid"
            ),  # fmt: skip
        ],
        id="lab-page",
        className="page",
    )
    power_tempo.register(app)
    port = A._free_port()
    srv = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    head = (f"const PAGE = 'http://127.0.0.1:{port}/'; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + ADE_BROWSER], capture_output=True,
                             text=True, timeout=300)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        srv.shutdown()
    assert out["errors"] == []
    o = vm["league"]["outcomes"]
    for w, r in out["widths"].items():
        assert r["statsOpen"], w
        assert " ".join(r["legend"].split()) == (
            f"Home win {o['percent']['home']}% Draw {o['percent']['draw']}% "
            f"Away win {o['percent']['away']}% {o['matches']} matches"
        ), (w, r["legend"])
        assert r["barLabel"].endswith(f"from {o['matches']} matches")
        assert r["segColours"] == ["rgb(96, 165, 250)", "rgb(54, 201, 168)", "rgb(229, 174, 82)"]
        assert abs(sum(r["segWidths"]) - r["barWidth"]) <= 1.5, (w, r)
        assert [x["text"] for x in r["pills"]] == [f"Won last {LIVERPOOL_WINS + 1}",
                                                   f"Lost last {CHELSEA_LOSSES + 2}"]  # fmt: skip
        assert r["pills"][0]["colour"] == "rgb(126, 224, 143)"
        assert r["pills"][0]["bg"] == "rgba(63, 185, 80, 0.13)"
        assert r["pills"][1]["colour"] == "rgb(255, 154, 147)"
        assert r["pills"][1]["bg"] == "rgba(248, 81, 73, 0.12)"
        assert all(x["fits"] and x["hidden"] for x in r["pills"]), (w, r["pills"])
        assert r["overflow"] <= 0, (w, r["overflow"])
