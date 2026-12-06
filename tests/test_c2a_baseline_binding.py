"""CP9.5-C2a: binding the run to the exact reviewed forecast record (offline).

Owner decision 6 Dec 2026 (P9-CP95C2A-BASELINE-RECORD): Lucy's single investigation is
bound to the exact Goal Model forecast record reviewed in preflight, not merely to a
forecast with the same rounded estimated goals. Each test works on its own copy of the
synthetic football store and changes it the way the cache does (supersede and insert),
or tampers with it directly. No real client, credential, network or provider call.
"""

from __future__ import annotations

import json
import shutil
import sqlite3

import pytest

from diski9.football_tools import FootballStore
from diski9.research_eval import c2a
from diski9.screener.engine import inputs_hash as content_hash

from . import football_tools_store as S
from .test_c2a_runner import LEDGER, ROLE_OK, _untouched, expected_from, make, pf, script

ACTIVE = ("SELECT * FROM screener_results WHERE fixture_id = ? AND basis = 'overall' "
          "AND superseded_at IS NULL")  # fmt: skip


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    path = tmp_path_factory.mktemp("bind") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def copy(pristine, tmp_path):
    path = tmp_path / "copy.sqlite"
    shutil.copy(pristine, path)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)
    yield st, path
    st.dispose()


def _active(con):
    con.row_factory = sqlite3.Row
    return dict(con.execute(ACTIVE, (S.FIX_A,)).fetchone())


def new_record(path, edit=None):
    """Supersede the active record and insert a new one, exactly as ``cache.refresh``
    does for a changed result (same timestamps, so only the record differs)."""
    con = sqlite3.connect(path)
    old = _active(con)
    pl = json.loads(old["payload"])
    if edit:
        edit(pl)
    pl["inputs_hash"] = content_hash(pl)
    con.execute("UPDATE screener_results SET superseded_at = ? WHERE id = ?",
                (old["calculated_at"], old["id"]))  # fmt: skip
    new = {**old, "superseded_at": None, "inputs_hash": pl["inputs_hash"],
           "payload": json.dumps(pl)}  # fmt: skip
    new.pop("id")
    con.execute(f"INSERT INTO screener_results ({', '.join(new)}) VALUES "
                f"({', '.join('?' * len(new))})", tuple(new.values()))  # fmt: skip
    con.commit()
    con.close()


def tamper(path, edit, rehash=True, **columns):
    """Change the active record in place (never done by the application)."""
    con = sqlite3.connect(path)
    old = _active(con)
    pl = json.loads(old["payload"])
    edit(pl)
    sets = {"payload": json.dumps(pl), **columns}
    if rehash:
        pl["inputs_hash"] = content_hash(pl)
        sets.update(payload=json.dumps(pl), inputs_hash=pl["inputs_hash"])
    con.execute(f"UPDATE screener_results SET {', '.join(f'{k} = ?' for k in sets)} "
                "WHERE id = ?", (*sets.values(), old["id"]))  # fmt: skip
    con.commit()
    con.close()


def good(p):
    fx = p.facts["fixture"]
    return f"{fx['home_team']} v {fx['away_team']}"


def go(st, d, tmp_path, p, **kw):
    kw.setdefault("expected", expected_from(p))
    kw.setdefault("probe_ledger", lambda: LEDGER)
    kw.setdefault("probe_role", lambda: ROLE_OK)
    return c2a.run_one(runtime=d.runtime, owner=d.owner, fixture_id=S.FIX_A, confirm=good(p),
                       preflight_result=p, out_dir=tmp_path, **kw)  # fmt: skip


def same_goals_different_precision(pl):
    g = pl["goal_model"]["estimated_goals"]
    assert round(g["home"], 2) == round(g["home"] + 0.003, 2)  # still rounds the same
    g["home"] += 0.003


# ======================================================== the record and fingerprint
def test_record_metadata_is_verified_and_human_readable(copy):
    st, _ = copy
    rec = c2a.forecast_record(st, S.FIX_A)
    assert rec["ok"], rec
    m = rec["record"]
    assert set(m) == {"contract", "fixture_id", "record_id", "basis", "engine_version",
                      "content_hash", "as_of", "data_cutoff", "calculated_at",
                      "goal_model_version", "params_hash", "estimated_goals"}  # fmt: skip
    assert m["contract"] == "c2a.baseline-binding/1" and m["fixture_id"] == S.FIX_A
    assert m["goal_model_version"] == "1.1" and len(m["params_hash"]) == 16
    assert c2a.CONTENT_HASH_RE.match(m["content_hash"])
    # stored precision (not the two-place display value)
    assert len(m["estimated_goals"]["home"]) > 6 and float(m["estimated_goals"]["home"]) > 0


def test_preflight_exposes_fingerprint_and_provenance(copy):
    st, _ = copy
    p = pf(st, make(st))
    assert p.ready, [c.name for c in p.checks if not c.ok]
    fx = p.facts["fixture"]
    assert c2a.BASELINE_FP_RE.match(fx["baseline_fingerprint"])
    assert fx["forecast_record"]["params_hash"] == fx["model_params_hash"]
    assert fx["baseline_binding_problem"] is None
    assert fx["baseline_fingerprint"] == c2a.baseline_fingerprint(fx["forecast_record"],
                                                                  fx["stamp"])  # fmt: skip
    assert p.facts["values_for_run"]["--expected-baseline-fingerprint"] == fx[
        "baseline_fingerprint"]  # fmt: skip


def test_fingerprint_is_deterministic(copy):
    st, _ = copy
    a = c2a.fixture_facts(st, S.FIX_A, S.NOW)["baseline_fingerprint"]
    b = c2a.fixture_facts(st, S.FIX_A, S.NOW)["baseline_fingerprint"]
    assert a == b and a is not None


@pytest.mark.parametrize(("key", "value"), [
    ("record_id", 999), ("content_hash", "f" * 64), ("params_hash", "0123456789abcdef"),
    ("goal_model_version", "1.2"), ("data_cutoff", "2026-11-14T12:00:00+00:00"),
    ("as_of", "2026-11-14T12:00:00+00:00"), ("calculated_at", "2026-11-16T12:00:00+00:00"),
    ("estimated_goals", {"home": "1.3214897902956594", "away": "0.9419240085647249"}),
    ("engine_version", "3.0.0"), ("basis", "venue"), ("fixture_id", 7002),
    ("contract", "c2a.baseline-binding/2"),
])  # fmt: skip
def test_every_material_field_changes_the_fingerprint(copy, key, value):
    st, _ = copy
    fx = c2a.fixture_facts(st, S.FIX_A, S.NOW)
    m = dict(fx["forecast_record"])
    assert m[key] != value
    assert c2a.baseline_fingerprint(dict(m, **{key: value}), fx["stamp"]) != fx[
        "baseline_fingerprint"]  # fmt: skip
    assert c2a.baseline_fingerprint(m, fx["stamp"] + "|m2026-11-02") != fx[
        "baseline_fingerprint"]  # fmt: skip


def test_re_verification_of_identical_content_keeps_the_fingerprint(copy):
    """A cache refresh that confirms identical content only moves ``verified_at``: it is
    the same forecast, so the fingerprint is unchanged."""
    st, path = copy
    before = c2a.fixture_facts(st, S.FIX_A, S.NOW)["baseline_fingerprint"]
    con = sqlite3.connect(path)
    con.execute("UPDATE screener_results SET verified_at = calculated_at WHERE fixture_id = ? "
                "AND superseded_at IS NULL", (S.FIX_A,))  # fmt: skip
    con.commit()
    con.close()
    assert c2a.fixture_facts(st, S.FIX_A, S.NOW)["baseline_fingerprint"] == before


# ============================================================ refusals before a run
@pytest.mark.parametrize(("change", "label"), [
    (lambda path: new_record(path), "a different record with identical content and goals"),
    (lambda path: new_record(path, same_goals_different_precision),
     "different stored-precision goals that round the same"),
    (lambda path: tamper(path, same_goals_different_precision),
     "content changed in place with a recomputed hash"),
])  # fmt: skip
def test_a_different_forecast_with_the_same_rounded_goals_is_refused(copy, tmp_path, change, label):
    st, path = copy
    d = make(st)
    reviewed = pf(st, d)
    change(path)
    in_run = pf(st, d)
    assert in_run.ready  # a valid forecast, numerically the same, but not the reviewed one
    assert in_run.facts["fixture"]["stamp"] == reviewed.facts["fixture"]["stamp"]
    assert (in_run.facts["fixture"]["baseline_fingerprint"]
            != reviewed.facts["fixture"]["baseline_fingerprint"]), label  # fmt: skip
    with pytest.raises(c2a.C2aRefused, match="baseline differs from the reviewed"):
        go(st, d, tmp_path, in_run, expected=expected_from(reviewed))
    _untouched(d, tmp_path)


def test_a_forecast_change_after_the_in_run_preflight_is_refused(copy, tmp_path):
    st, path = copy
    d = make(st)
    p = pf(st, d)  # reviewed and in-run preflight agree
    new_record(path)  # a recalculation lands before the investigation starts
    with pytest.raises(c2a.C2aRefused, match="no longer matches the reviewed preflight"):
        go(st, d, tmp_path, p)
    _untouched(d, tmp_path)


def test_a_different_parameter_hash_with_identical_goals_is_refused(copy, tmp_path):
    st, path = copy
    d = make(st)
    reviewed = pf(st, d)

    def other_params(pl):
        pl["goal_model"]["params_hash"] = "0123456789abcdef"

    new_record(path, other_params)
    # the record itself is refused (provenance must be the current Goal Model parameters),
    # and the research context no longer offers a State A baseline at all
    assert "provenance" in c2a.forecast_record(st, S.FIX_A)["reason"]
    in_run = pf(st, d)
    assert not in_run.ready
    assert in_run.facts["fixture"].get("baseline_fingerprint") is None
    with pytest.raises(c2a.C2aRefused, match="preflight not ready"):
        c2a.run_one(runtime=d.runtime, owner=d.owner, fixture_id=S.FIX_A,
                    confirm=good(reviewed), preflight_result=in_run, out_dir=tmp_path,
                    expected=expected_from(reviewed), probe_ledger=lambda: LEDGER,
                    probe_role=lambda: ROLE_OK)  # fmt: skip
    _untouched(d, tmp_path)


@pytest.mark.parametrize(("edit", "rehash", "columns", "why"), [
    (same_goals_different_precision, False, {}, "does not match its content hash"),
    (lambda pl: pl.update(inputs_hash="0" * 64), False, {}, "does not match its content hash"),
    (lambda pl: pl["fixture"].update(id=S.FIX_B), True, {}, "belongs to another fixture"),
    (lambda pl: pl.update(cutoff="2026-11-14T12:00:00+00:00"), True, {}, "times are"),
    (lambda pl: pl.pop("as_of"), True, {}, "times are missing"),
    (lambda pl: pl["goal_model"]["model"].pop("goal_model_version"), True, {},
     "provenance"),
    (lambda pl: pl["goal_model"]["estimated_goals"].update(home="1.32"), True, {},
     "estimated goals are missing or malformed"),
    (lambda pl: pl["goal_model"]["estimated_goals"].update(home=float("nan")), True, {},
     "estimated goals"),
    (lambda pl: None, False, {"inputs_hash": "XYZ"}, "content hash is missing or malformed"),
])  # fmt: skip
def test_changed_content_or_inconsistent_provenance_is_refused(copy, edit, rehash, columns, why):
    st, path = copy
    tamper(path, edit, rehash=rehash, **columns)
    rec = c2a.forecast_record(st, S.FIX_A)
    fx = c2a.fixture_facts(st, S.FIX_A, S.NOW)
    assert not rec["ok"] and why in rec["reason"]
    assert fx.get("baseline_fingerprint") is None
    p = pf(st, make(st))
    assert not p.ready
    assert p.facts["values_for_run"]["--expected-baseline-fingerprint"] is None


def test_a_baseline_not_derived_from_the_record_is_refused(copy, monkeypatch):
    st, _ = copy
    real = c2a.forecast_record

    def drifted(store, fid):
        rec = real(store, fid)
        rec["probabilities"] = dict(rec["probabilities"], home=0.5)
        return rec

    monkeypatch.setattr(c2a, "forecast_record", drifted)
    fx = c2a.fixture_facts(st, S.FIX_A, S.NOW)
    assert fx["baseline_fingerprint"] is None
    assert "does not derive from the forecast record" in fx["baseline_binding_problem"]


def test_missing_record_or_unreadable_store_fails_closed(copy, monkeypatch):
    st, _ = copy
    monkeypatch.setattr(c2a, "forecast_record",
                        lambda s, f: {"ok": False, "reason": "there is no single active "
                                      "forecast record for the fixture"})  # fmt: skip
    p = pf(st, make(st))
    assert not p.ready and "fixture: baseline bound to one verified forecast record " \
        "(fingerprint)" in {c.name for c in p.checks if not c.ok}  # fmt: skip

    class Broken:
        def read(self):
            raise RuntimeError("store unavailable")

    monkeypatch.undo()
    assert c2a.forecast_record(Broken(), S.FIX_A)["reason"].endswith("(RuntimeError)")


def test_a_wrong_expected_fingerprint_is_refused(copy, tmp_path):
    st, _ = copy
    d = make(st)
    p = pf(st, d)
    with pytest.raises(c2a.C2aRefused, match="baseline differs from the reviewed"):
        go(st, d, tmp_path, p, expected=expected_from(p, baseline_fingerprint="bfp1:" + "0" * 64))
    _untouched(d, tmp_path)


# ============================================================== the pre-send guard
def test_a_record_change_just_before_sending_is_refused_without_a_request(copy, tmp_path):
    """The record changes after the point-2 check but before the request: the guard
    re-reads it and refuses; the provider is never called."""
    st, path = copy
    d = make(st)
    p = pf(st, d)
    script(d)
    inner = d.runtime.provider
    original = inner.check_input

    def change_then_check(request):  # runs inside ``investigate`` after point 2
        new_record(path)
        return original(request)

    inner.check_input = change_then_check
    rep = go(st, d, tmp_path, p)
    assert d.client.responses.calls == []  # no provider request
    assert rep["outcome"]["run_status"] == "failed"  # a sealed terminal record, no numbers
    assert rep["bindings"]["baseline_fingerprint"]["after_run"] != p.facts["fixture"][
        "baseline_fingerprint"]  # fmt: skip
    # accounting: the reservation is released unsent (nothing charged), the refusal is a
    # sealed terminal record, and the single-run lock is consumed (no retry)
    assert rep["cost"]["charge_basis"] == "not_sent" and rep["cost"]["cap_relevant_usd"] == (
        "0.000000")  # fmt: skip
    assert (tmp_path / c2a.RUN_LOCK).exists()
    with pytest.raises(c2a.C2aRefused):  # the changed record (or the lock) refuses again
        go(st, d, tmp_path, p)
    assert d.client.responses.calls == []


@pytest.mark.parametrize("mutate", [
    lambda ri: ri["baseline"]["probabilities"].update(home=0.4539),
    lambda ri: ri["baseline"].update(information_cutoff="2026-11-14T12:00:00+00:00"),
    lambda ri: ri["baseline"].pop("probabilities"),
    lambda ri: ri["baseline"]["estimated_goals"].update(home="1.320"),
])  # fmt: skip
def test_the_guard_checks_the_baseline_actually_sent(copy, tmp_path, monkeypatch, mutate):
    """The request is built from a baseline that differs from the reviewed record (at
    stored precision, cutoff or form) while every earlier check passed."""
    import diski9.research_service.investigate as inv

    st, _ = copy
    d = make(st)
    p = pf(st, d)
    script(d)
    real = inv.prepare_research

    def altered(store, fid):
        res, ctx = real(store, fid)
        ri = res.data["research_input"]
        mutate(ri)
        return res, ctx

    monkeypatch.setattr(inv, "prepare_research", altered)
    rep = go(st, d, tmp_path, p)
    assert d.client.responses.calls == []
    assert rep["outcome"]["run_status"] == "failed"


def test_the_guard_checks_the_request_input_fingerprint(copy, tmp_path, monkeypatch):
    import diski9.research_service.investigate as inv

    st, _ = copy
    d = make(st)
    p = pf(st, d)
    script(d)
    import types

    # only the request builder's fingerprint is wrong; the guard recomputes its own
    monkeypatch.setattr(inv, "projection", types.SimpleNamespace(
        fingerprint=lambda ri: "0" * 64))  # fmt: skip
    rep = go(st, d, tmp_path, p)
    assert d.client.responses.calls == [] and rep["outcome"]["run_status"] == "failed"


def test_the_exact_approved_forecast_passes_every_point(copy, tmp_path):
    st, _ = copy
    d = make(st)
    p = pf(st, d)
    script(d)
    rep = go(st, d, tmp_path, p)
    assert len(d.client.responses.calls) == 1  # exactly one request
    b = rep["bindings"]["baseline_fingerprint"]
    want = p.facts["fixture"]["baseline_fingerprint"]
    assert (b["expected"], b["in_run_preflight"], b["before_investigation"],
            b["after_run"]) == (want,) * 4  # fmt: skip
    assert b["forecast_record"] == p.facts["fixture"]["forecast_record"]
    assert b["sealed_params_hash_matches"]
    assert rep["outcome"]["run_status"] == "succeeded"


def test_guard_without_the_store_fails_closed(copy):
    st, _ = copy
    p = pf(st, make(st))
    g = c2a._PreSendGuard(object(), expected_from(p), p.facts["fixture"])
    with pytest.raises(c2a.C2aRefused, match="cannot be re-verified"):
        g._check_record(None, {}, {})
