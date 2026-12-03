"""Test 4 retest preparation (CP9.1(b)): production keyterm list, supplementary
generalisation phrases and content-free miss diagnostics. Offline only."""

import asyncio
import json

import pytest

from lucy_spike import agent, metrics_log, profiles, terms


def test_benchmark_and_scorer_unchanged():
    assert terms.SCORER_VERSION == "v2"
    assert len(terms.PHRASES) == 28 and terms.term_count() == 58
    assert (
        sorted({t for _, ts in terms.PHRASES for t in ts} | {"Diski 9", "xG", "PSL"})
        == terms.BENCHMARK_KEYTERMS
    )


def test_production_keyterms_superset_within_deepgram_limit():
    kt = terms.FOOTBALL_KEYTERMS
    assert set(terms.BENCHMARK_KEYTERMS) <= set(kt)  # comparable with Run 2
    assert len(kt) < terms.KEYTERM_LIMIT == 100  # room for the owner's name
    full = agent.stt_keyterms(True, profiles.OwnerProfile(display_name="Sam"))
    assert "Sam" in full and len(full) <= 100
    assert agent.stt_keyterms(False) == []
    for common in ("edge", "Inter", "fair odds"):  # everyday words are not boosted
        assert common not in kt
    assert len(" ".join(kt).split()) < 300


def test_supplementary_is_separate_from_the_benchmark():
    bench = {terms.norm(t) for _, ts in terms.PHRASES for t in ts}
    kt = {terms.norm(k) for k in terms.FOOTBALL_KEYTERMS}
    n = 0
    for phrase, ts in terms.SUPPLEMENTARY:
        for term, cov in ts:
            n += 1
            assert terms.norm(term) not in bench, term  # new vocabulary only
            assert terms.norm(term) in terms.norm(phrase), term
            assert (terms.norm(term) in kt) == (cov == "keyterm"), term
    covs = [c for _, ts in terms.SUPPLEMENTARY for _, c in ts]
    assert n == len(covs) and covs.count("keyterm") >= 10 and covs.count("uncovered") >= 8
    assert len(terms.retest_phrases()) == 28 + len(terms.SUPPLEMENTARY)


def test_miss_diagnosis_and_fragment_gap():
    s = terms.TermScorer(
        [
            (
                "Mamelodi Sundowns host Kaizer Chiefs on Saturday.",
                ["Mamelodi Sundowns", "Kaizer Chiefs"],
            )
        ]
    )
    assert s.feed("Mamelodi sundays host", now=10.0) is None
    r = s.feed("Kaiser chiefs on Saturday", now=11.25)
    assert r["fragments"] == 2 and r["max_gap_s"] == pytest.approx(1.25)
    assert r["misses"] == {"Mamelodi Sundowns": "partial", "Kaizer Chiefs": "partial"}
    assert terms.miss_kind("something else entirely", "Stamford Bridge") == "absent"


class _Metrics:
    def __init__(self):
        self.rows = []

    def write(self, event, **f):
        self.rows.append({"event": event, **f})


async def _noop(_msg):
    return None


def _retest_agent(monkeypatch):
    monkeypatch.setattr(agent, "TERM_SET", "retest")
    m = _Metrics()
    return agent.TermTestAgent(m, _noop, keyterms=True), m


def test_retest_records_supplementary_as_separate_events(monkeypatch):
    a, m = _retest_agent(monkeypatch)
    assert len(a.scorer.phrases) == 28 + len(terms.SUPPLEMENTARY)
    a.scorer.i = 28  # first supplementary phrase
    phrase, _ = terms.SUPPLEMENTARY[0]
    res = a.scorer.feed(phrase.replace("Kings Park", "kings pack"), now=1.0)
    asyncio.run(a._record(res))
    supp = [r for r in m.rows if r["event"] == "term_supp"]
    assert supp and not [r for r in m.rows if r["event"] == "term"]
    assert {r["cov"] for r in supp} == {"keyterm", "uncovered"}
    miss = [r for r in supp if not r["hit"]]
    assert miss and miss[0]["label"] == "Kings Park" and miss[0]["miss"] == "partial"
    ph = [r for r in m.rows if r["event"] == "phrase"][0]
    assert ph["set"] == "supplementary" and ph["ktl"] == "football-v2" and ph["fragments"] == 1


def test_records_are_content_free(tmp_path, monkeypatch):
    a, _ = _retest_agent(monkeypatch)
    log = metrics_log.MetricsLog("s1", tmp_path / "m.jsonl")
    a.metrics = log
    res = a.scorer.feed("Lucy, open the Match Lab for this fixture.", now=1.0)
    asyncio.run(a._record(res))
    text = (tmp_path / "m.jsonl").read_text()
    assert "open the" not in text and "fixture" not in text
    rows = [json.loads(x) for x in text.splitlines()]
    assert {r["event"] for r in rows} == {"term", "phrase"}


def _rows(session, ktl, hits, n=58, t0=0):
    out = []
    for i in range(n):
        r = {
            "event": "term",
            "t": t0 + i,
            "session": session,
            "hit": i < hits,
            "keyterms": True,
            "label": f"x{i}",
            "sv": "v2",
            "stt": "nova-3",
        }
        if ktl:
            r["ktl"] = ktl
        out.append(r)
    return out


def test_retest_never_pooled_with_run2_or_supplementary(tmp_path):
    p = tmp_path / "metrics-20261203.jsonl"
    rows = _rows("run2", None, 51) + _rows("retest", "football-v2", 54, t0=1000)
    rows += [
        {
            "event": "term_supp",
            "t": 2000,
            "session": "retest",
            "hit": False,
            "keyterms": True,
            "label": "Kings Park",
            "cov": "uncovered",
            "miss": "absent",
            "sv": "v2",
            "stt": "nova-3",
        }
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = metrics_log.summarise(p)
    assert s["term_accuracy_keyterms_on_list_benchmark-v1"]["rate"] == pytest.approx(51 / 58)
    assert s["term_accuracy_keyterms_on_list_football-v2"]["rate"] == pytest.approx(54 / 58)
    assert s["term_accuracy_keyterms_on_list_football-v2"]["n"] == 58  # supplementary excluded
    sup = s["supplementary_not_for_benchmark_acceptance"]
    assert sup["uncovered"]["misses"] == ["Kings Park (absent)"]
    sess = {r["session"]: r for r in metrics_log.sessions([p])}
    assert sess["retest"]["hits"] == 54 and sess["retest"]["terms"] == 58
    assert sess["retest"]["keyterm_list"] == ["football-v2"]
    assert sess["run2"]["keyterm_list"] == ["benchmark-v1"] and len(sess["run2"]["misses"]) == 7


def test_sessions_honour_the_run_label(tmp_path):
    p = tmp_path / "metrics-20261203.jsonl"
    rows = _rows("run2", None, 51) + [
        {**r, "run": "t4retest"} for r in _rows("retest", "football-v2", 54, t0=1000)
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    only = metrics_log.sessions([p], run="t4retest")
    assert [r["session"] for r in only] == ["retest"]


def test_spend_stop_shuts_down_term_test_without_tts():
    """The retest's $0.25 limit is enforced through LUCY_SPIKE_STOP_USD and the 30 s
    guard; in term mode there is no TTS, so the goodbye must not block shutdown."""
    import inspect

    src = inspect.getsource(agent.entrypoint)
    i = src.index("ledger.headroom() <= 0")
    block = src[i : src.index("ctx.shutdown(reason=reason)", i)]
    assert 'if mode == "lucy"' in block and "contextlib.suppress(Exception)" in block
