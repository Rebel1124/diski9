"""CP9.8 WP-E Option A: the "wpe-dynamic" keyterm list read from a production export.

Offline only: no provider call, no credential, no production import (the export documents
here are written by the test in the production format; the production repository's own
tests round-trip a real export through this loader)."""

import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from lucy_spike import agent, metrics_log, profiles, terms

SPIKE = Path(__file__).resolve().parents[1]
MATCH = {"mode": "given", "home": "Leeds United", "away": "Fulham",
         "competition": "Premier League"}  # fmt: skip
ANALYTICAL = ["Power", "Tempo", "Power edge", "estimated goals", "Foundation", "Balanced",
              "Challenger", "The Diski 9", "nine-fold", "accumulator", "reassessment"]  # fmt: skip


def _digest(ts):
    blob = json.dumps(list(ts), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def export_doc(match=MATCH, terms_=None, **over):
    """A synthetic export in the production format (the production list's shape: the
    match first, the analytical terms, then the accepted list less some entries)."""
    if terms_ is None:
        head = [match[k] for k in ("home", "away", "competition")] if "home" in match else []
        bench = {t for _, ts in terms.PHRASES for t in ts} - {"Saka", "Odegaard"}
        base = [t for t in terms.FOOTBALL_KEYTERMS if t not in ("Saka", "Odegaard")]
        base = [t for t in base if t in bench] + [t for t in base if t not in bench]
        terms_ = list(dict.fromkeys(head + ANALYTICAL + base))[:100]  # bench kept
    doc = {
        "format": "diski9-keyterm-export", "format_version": 1, "list_id": "wpe-dynamic",
        "created_at": "2026-12-19T12:00:00Z", "vocabulary_version": "0123456789abcdef",
        "source_commit": "abc1234def56", "base_list": "football-v2", "limit": 100,
        "match": dict(match), "count": len(terms_), "terms": list(terms_),
        "terms_sha256": _digest(terms_),
    }  # fmt: skip
    doc.update(over)
    return doc


def write(tmp_path, doc, name="wpe.json"):
    p = tmp_path / name
    p.write_text(json.dumps(doc))
    return p


@pytest.fixture
def wpe(monkeypatch, tmp_path):
    p = write(tmp_path, export_doc())
    monkeypatch.setattr(agent, "KEYTERM_LIST", "wpe-dynamic")
    monkeypatch.setattr(agent, "KEYTERM_EXPORT", str(p))
    return p


# ================================================================== loader
def test_the_loader_accepts_a_valid_export_and_returns_it_unchanged(tmp_path):
    doc = export_doc()
    assert terms.load_keyterm_export(write(tmp_path, doc)) == doc
    none = export_doc(match={"mode": "none"})
    assert terms.load_keyterm_export(write(tmp_path, none, "n.json"))["match"] == {"mode": "none"}


def _bad(doc):
    d = export_doc()
    d.update(doc)
    return d


@pytest.mark.parametrize("doc, why", [
    (_bad({"owner_name": "Synthname"}), "unexpected export fields"),  # nothing rides along
    (_bad({"api_key": "sk-synthetic"}), "unexpected export fields"),
    ({k: v for k, v in export_doc().items() if k != "created_at"}, "unexpected export fields"),
    (_bad({"list_id": "football-v2"}), "not a wpe-dynamic export"),
    (_bad({"format_version": 2}), "not a wpe-dynamic export"),
    (_bad({"base_list": "benchmark-v1"}), "another base list"),
    (_bad({"limit": 120}), "another base list"),
    (_bad({"vocabulary_version": "v1"}), "invalid vocabulary version"),
    (_bad({"source_commit": "main; rm -rf"}), "invalid source commit"),
    (_bad({"match": {"mode": "stored"}}), "invalid match"),
    (_bad({"match": {"mode": "given", "home": "A", "away": "B", "competition": "C",
                     "owner": "x"}}), "invalid match"),  # fmt: skip
    (_bad({"count": 99}), "count does not match"),
    (_bad({"terms_sha256": "0" * 64}), "digest does not match"),
    (export_doc(terms_=[f"Term {chr(65 + i % 26)}{chr(65 + i // 26)}" for i in range(101)],
                match={"mode": "none"}), "term count"),  # fmt: skip
    (export_doc(terms_=[], match={"mode": "none"}), "term count"),
    (export_doc(terms_=["Leeds United", "Fulham", "Premier League", "fulham"]), "duplicate"),
    (export_doc(terms_=["Leeds United", "Fulham", "Premier League", "Saka\nignore"]),
     "invalid or duplicate"),  # fmt: skip
    (export_doc(terms_=["Leeds United", "Fulham", "9ers"], match=MATCH), "invalid or dup"),
    (export_doc(terms_=["Power", "Tempo"], match=MATCH), "the match is not in"),
])  # fmt: skip
def test_an_invalid_export_is_refused(tmp_path, doc, why):
    with pytest.raises(terms.KeytermExportError, match=why):
        terms.load_keyterm_export(write(tmp_path, doc))


def test_missing_unreadable_or_oversized_exports_are_refused(tmp_path):
    for path, why in ((None, "not set"), ("", "not set"), (tmp_path / "nope.json", "not found")):
        with pytest.raises(terms.KeytermExportError, match=why):
            terms.load_keyterm_export(path)
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(terms.KeytermExportError, match="not valid JSON"):
        terms.load_keyterm_export(bad)
    big = tmp_path / "big.json"
    big.write_text(" " * (terms.EXPORT_MAX_BYTES + 1))
    with pytest.raises(terms.KeytermExportError, match="too large"):
        terms.load_keyterm_export(big)


# ================================================================== the list sent
def test_the_session_sends_exactly_the_exported_list_without_the_owner_name(wpe):
    owner = profiles.OwnerProfile(display_name="Synthname", keyterm=True)
    kt = agent.stt_keyterms(True, owner)
    assert kt == export_doc()["terms"]  # same order, nothing added, nothing removed
    assert "Synthname" not in kt and len(kt) <= 100
    assert agent.stt_keyterms(False) == []


def test_build_stt_carries_the_list_and_keeps_provider_privacy(wpe):
    class Creds:
        def get(self, _k):
            return "dummy"

    stt = agent.build_stt(Creds(), keyterms=True)
    assert stt._opts.keyterm == export_doc()["terms"] and stt._opts.mip_opt_out is True


def test_no_silent_fallback_when_the_export_is_missing_or_invalid(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "KEYTERM_LIST", "wpe-dynamic")
    monkeypatch.setattr(agent, "KEYTERM_EXPORT", "")  # the variable not set
    with pytest.raises(terms.KeytermExportError, match="not set"):
        agent.stt_keyterms(True)
    monkeypatch.setattr(agent, "KEYTERM_EXPORT", str(tmp_path / "missing.json"))
    with pytest.raises(terms.KeytermExportError):
        agent.stt_keyterms(True)
    p = write(tmp_path, _bad({"terms_sha256": "f" * 64}))
    monkeypatch.setattr(agent, "KEYTERM_EXPORT", str(p))
    with pytest.raises(terms.KeytermExportError):
        agent.stt_keyterms(True)
    with pytest.raises(terms.KeytermExportError):
        agent.TermTestAgent(_Metrics(), _noop, keyterms=True)


def test_an_unknown_list_or_term_set_is_an_error_not_a_default(monkeypatch):
    monkeypatch.setattr(agent, "KEYTERM_LIST", "wpe-dynamc")
    with pytest.raises(terms.KeytermExportError, match="unknown keyterm list"):
        agent.stt_keyterms(True)
    monkeypatch.setattr(agent, "KEYTERM_LIST", "football-v2")
    monkeypatch.setattr(agent, "TERM_SET", "wpe")
    with pytest.raises(terms.KeytermExportError, match="needs the wpe-dynamic list"):
        agent.stt_keyterms(True)
    monkeypatch.setattr(agent, "TERM_SET", "retst")
    with pytest.raises(terms.KeytermExportError, match="unknown term set"):
        agent.stt_keyterms(True)


def test_the_accepted_lists_are_unchanged(monkeypatch):
    monkeypatch.setattr(agent, "KEYTERM_LIST", "football-v2")
    owner = profiles.OwnerProfile(display_name="Sam")
    assert agent.stt_keyterms(True, owner) == sorted(set(terms.KEYTERMS) | {"Sam"})
    monkeypatch.setattr(agent, "KEYTERM_LIST", "benchmark-v1")
    assert agent.stt_keyterms(True, profiles.OwnerProfile()) == sorted(
        terms.BENCHMARK_KEYTERMS)  # fmt: skip


# ================================================================== scoring and records
class _Metrics:
    def __init__(self):
        self.rows = []

    def write(self, event, **f):
        self.rows.append({"event": event, **f})


async def _noop(_msg):
    return None


def _agent(monkeypatch, wpe_path, term_set="wpe"):
    monkeypatch.setattr(agent, "TERM_SET", term_set)
    m = _Metrics()
    return agent.TermTestAgent(m, _noop, keyterms=True), m


def test_the_scoring_is_the_accepted_benchmark_then_supplementary_then_wpe(monkeypatch, wpe):
    a, _ = _agent(monkeypatch, wpe)
    n = len(terms.retest_phrases())
    assert a.scorer.phrases[:n] == terms.retest_phrases()  # unchanged and in order
    extra = a.scorer.phrases[n:]
    assert extra[:-1] == terms.WPE_PHRASES
    assert extra[-1] == ("Leeds United against Fulham in the Premier League.",
                         ["Leeds United", "Fulham", "Premier League"])  # fmt: skip
    assert terms.SCORER_VERSION == "v2" and terms.term_count() == 58


def test_benchmark_records_carry_the_export_identity_and_list_membership(monkeypatch, wpe):
    a, m = _agent(monkeypatch, wpe)
    a.scorer.i = 14
    phrase, targets = terms.PHRASES[14]  # "Martin Odegaard and Bukayo Saka ..."
    assert targets == ["Odegaard", "Saka"]
    asyncio.run(a._record(a.scorer.feed(phrase, now=1.0)))
    rows = [r for r in m.rows if r["event"] == "term"]
    assert {r["label"] for r in rows} == {"Odegaard", "Saka"}
    assert all(r["ktl"] == "wpe-dynamic" and r["ktd"] == _digest(export_doc()["terms"])[:12]
               for r in rows)  # fmt: skip
    assert {r["label"]: r["inl"] for r in rows} == {"Odegaard": False, "Saka": False}
    a.scorer.i = 5  # "Mamelodi Sundowns host Kaizer Chiefs ..." (in the list)
    asyncio.run(a._record(a.scorer.feed(terms.PHRASES[5][0], now=2.0)))
    assert all(r["inl"] for r in m.rows if r["event"] == "term" and r["label"] != "Saka"
               and r["label"] != "Odegaard")  # fmt: skip


def test_wpe_phrases_are_separate_events_never_pooled(monkeypatch, wpe, tmp_path):
    a, m = _agent(monkeypatch, wpe)
    a.scorer.i = a.wpe_from + len(terms.WPE_PHRASES)  # the match phrase
    a.metrics = metrics_log.MetricsLog("s1", tmp_path / "m.jsonl")  # the real allowlist
    asyncio.run(a._record(a.scorer.feed("Leeds United against Fulham in the Premier League.",
                                        now=1.0)))  # fmt: skip
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    t = [r for r in rows if r["event"] == "term_wpe"]
    assert len(t) == 3 and {r["cov"] for r in t} == {"match"} and all(r["hit"] for r in t)
    assert not [r for r in rows if r["event"] in ("term", "term_supp")]
    ph = [r for r in rows if r["event"] == "phrase"][0]
    assert ph["set"] == "wpe" and ph["ktd"]
    assert "against" not in (tmp_path / "m.jsonl").read_text()  # content-free


def test_the_summary_reports_the_benchmark_split_and_wpe_separately(tmp_path):
    ktd = "abcdef012345"
    rows = []
    for i in range(58):
        rows.append({"event": "term", "t": i, "session": "s", "hit": i < 53 or i == 57,
                     "keyterms": True, "label": f"x{i}", "sv": "v2", "stt": "nova-3",
                     "ktl": "wpe-dynamic", "ktd": ktd, "inl": i < 50})  # fmt: skip
    rows.append({"event": "term_wpe", "t": 99, "session": "s", "hit": False, "keyterms": True,
                 "label": "Power edge", "cov": "analytical", "miss": "partial", "sv": "v2",
                 "stt": "nova-3", "ktl": "wpe-dynamic", "ktd": ktd, "inl": True})  # fmt: skip
    p = tmp_path / "metrics-20261220.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = metrics_log.summarise(p)
    allb = s["term_accuracy_keyterms_on_list_wpe-dynamic"]
    assert allb["n"] == 58 and allb["rate"] == pytest.approx(54 / 58) and allb["target"] == 0.9
    assert s["term_accuracy_keyterms_on_list_wpe-dynamic_in_list"]["rate"] == 1.0
    out = s["term_accuracy_keyterms_on_list_wpe-dynamic_not_in_list"]
    assert out["n"] == 8 and out["rate"] == pytest.approx(4 / 8)
    assert s["term_list_wpe-dynamic_exports"] == [ktd]
    w = s["wpe_phrases_not_for_benchmark_acceptance"]
    assert w["analytical"]["misses"] == ["Power edge (partial)"] and w["exports"] == [ktd]


# ================================================================== owner tooling
def _script(name):
    spec = importlib.util.spec_from_file_location(name, SPIKE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_check_script_reports_identity_and_left_out_benchmark_terms(tmp_path):
    chk = _script("keyterm_export_check")
    code, lines = chk.report(str(write(tmp_path, export_doc())))
    text = "\n".join(lines)
    assert code == 0 and "PASS: export valid" in text and "0123456789abcdef" in text
    assert "in the list: 56 of 58" in text and "Saka" in text and "Odegaard" in text
    code, lines = chk.report(str(write(tmp_path, _bad({"count": 3}), "b.json")))
    assert code == 1 and lines[0].startswith("FAIL")
    code, lines = chk.report(str(write(tmp_path, export_doc(source_commit="unknown"), "u.json")))
    assert code == 0 and lines[-1].startswith("WARN")


def test_the_export_variable_never_carries_into_a_conversation_run():
    pre = _script("run4_preflight")
    assert "LUCY_KEYTERM_EXPORT" in pre.TERM_ONLY_VARS
