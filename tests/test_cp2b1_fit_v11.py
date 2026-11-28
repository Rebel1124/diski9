"""CP2B.1 market-implied fit version 1.1: convergence recovered from an abnormal
L-BFGS-B line-search stop at a proven strict minimum (owner-approved 28 Nov 2026,
register P8-CPU-FIX, record §15.24).

* the 131-snapshot CP1 reconciliation under an AVX-512 and a non-AVX-512 OpenBLAS
  kernel, each in its own process with the kernel set before SciPy loads and the
  active kernel verified;
* recovery only for the documented case; every other unsuccessful fit stays rejected;
* methodology version, fingerprint, cache and input identity, stamps and the ML-01
  Your View safeguard for earlier-methodology contexts.
"""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from diski9.research import market_implied_xg as proto
from diski9.screener import market_fit as mf

from .test_phase8_cp2b1 import CP1_STATUSES_V11, CROSS_CPU_TOL, _cp1_rows, _tup

ROOT = Path(__file__).resolve().parents[1]

_CHILD = r"""
import ctypes, glob, json, os, sys
sys.path.insert(0, os.getcwd())
import scipy
libs = os.path.join(os.path.dirname(os.path.dirname(scipy.__file__)), "scipy.libs")
found = glob.glob(os.path.join(libs, "libscipy_openblas*.so*"))
kernel = None
if found:
    get = ctypes.CDLL(found[0]).scipy_openblas_get_corename
    get.restype = ctypes.c_char_p
    kernel = get().decode()
from tests import test_phase8_cp2b1 as t
statuses, wl, wp, wr = t._reconcile_cp1()
print(json.dumps({"kernel": kernel, "statuses": [[list(k), v] for k, v in statuses.items()],
                  "worst": [wl, wp, wr]}))
"""


def _features() -> dict:
    try:
        from numpy._core._multiarray_umath import __cpu_features__ as f

        return dict(f)
    except Exception:  # noqa: BLE001
        return {}


@pytest.fixture(autouse=True)
def _fresh_cache():
    mf.clear()
    yield
    mf.clear()


@pytest.mark.parametrize(("kernel", "needs"), [("SkylakeX", "AVX512F"), ("Haswell", "AVX2")])
def test_cp1_reconciliation_under_both_kernel_families(kernel, needs):
    """Separate process, ``OPENBLAS_CORETYPE`` set before SciPy loads, the active kernel
    read back from SciPy's OpenBLAS: identical revised counts and the cross-CPU
    tolerance on every kernel family."""
    if not _features().get(needs):
        pytest.skip(f"this CPU cannot run the {kernel} kernel (no {needs})")
    env = dict(os.environ, OPENBLAS_CORETYPE=kernel)
    out = subprocess.run([sys.executable, "-c", _CHILD], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=600, check=True)  # fmt: skip
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["kernel"] == kernel  # the kernel actually in use
    statuses = {tuple(k): v for k, v in got["statuses"]}
    assert statuses == {tuple(k): v for k, v in CP1_STATUSES_V11.items()}
    assert max(got["worst"]) <= CROSS_CPU_TOL


# ------------------------------------------------------------------ recovery rule
def _cp1_inputs(i: int) -> proto.MarketInputs:
    r = _cp1_rows()[i]
    return proto.MarketInputs(_tup(r, "1x2", 3), _tup(r, "btts", 2), _tup(r, "ou25", 2))


def test_snapshot_55_is_recovered_as_a_proven_minimum():
    """The CP1 fit rejected under 1.0 on the success flag alone: an abnormal line-search
    stop on every kernel, gradient far below 1e-6, positive-definite Hessian."""
    res = proto.fit(_cp1_inputs(55))
    assert res.converged is False  # the prototype itself is unchanged
    grad, (e_min, e_max) = mf.stationarity(res.market, res.lambda_home, res.lambda_away)
    assert grad <= 1e-7 and 0.3 < e_min <= e_max < 1.5
    assert mf.recovered_convergence(res)
    f = mf.fit_inputs(mf.FROZEN, "cp1-55", _cp1_inputs(55))
    assert (f.status, f.reason) == ("approximate", None)
    assert f.max_abs_residual == pytest.approx(0.0212, abs=5e-4)


def _recoverable():
    res = proto.fit(_cp1_inputs(55))
    best = mf._replay_best(res.market)
    return res, best


@pytest.mark.parametrize(
    "case",
    ["iteration_limit", "other_stop", "success_elsewhere", "not_reproduced", "gradient",
     "not_positive_definite", "non_finite", "boundary", "no_market"],
)  # fmt: skip
def test_unsuccessful_fits_stay_rejected(monkeypatch, case):
    res, best = _recoverable()
    fake = SimpleNamespace(success=False, status=2, message=best.message, x=best.x.copy(),
                           fun=best.fun)  # fmt: skip
    if case == "iteration_limit":
        fake.status, fake.message = 1, "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT"
    elif case == "other_stop":
        fake.message = "ERROR: something else"
    elif case == "success_elsewhere":
        fake.success, fake.status = True, 0
    elif case == "not_reproduced":
        fake.x = fake.x + 1e-9
    monkeypatch.setattr(mf, "_replay_best", lambda market: fake)
    if case == "gradient":
        monkeypatch.setattr(mf, "stationarity", lambda m, h, a: (2e-6, (0.5, 0.8)))
    elif case == "not_positive_definite":
        monkeypatch.setattr(mf, "stationarity", lambda m, h, a: (1e-9, (-0.1, 0.8)))
    elif case == "non_finite":
        monkeypatch.setattr(mf, "stationarity", lambda m, h, a: (float("nan"), (0.5, 0.8)))
    elif case == "boundary":
        res = dataclasses.replace(res, lambda_home=proto.LAMBDA_BOUNDS[0] + 1e-6)
    elif case == "no_market":
        res = dataclasses.replace(res, market=None)
    assert mf.recovered_convergence(res) is False
    if case not in ("boundary", "no_market"):
        monkeypatch.setattr(proto, "fit", lambda inputs: res)
        f = mf.fit_inputs(mf.FROZEN, f"neg-{case}", _cp1_inputs(55))
        assert (f.status, f.reason) == ("rejected", "not_converged")


def test_recovery_with_genuine_evidence_but_other_safeguards_still_apply(monkeypatch):
    """A recovered fit is still subject to identifiability, boundary and residual bands."""
    res = proto.fit(_cp1_inputs(55))
    for change, reason in ((dict(identified=False), "not_identified"),
                           (dict(status="poor_fit", max_abs_residual=0.05), "poor_fit")):  # fmt: skip
        bad = dataclasses.replace(res, **change)
        monkeypatch.setattr(proto, "fit", lambda inputs, bad=bad: bad)
        mf.clear()
        f = mf.fit_inputs(mf.FROZEN, "guard", _cp1_inputs(55))
        assert (f.status, f.reason) == ("rejected", reason)


def test_recovery_never_raises(monkeypatch):
    res = proto.fit(_cp1_inputs(55))

    def boom(market):
        raise FloatingPointError("bad evidence")

    monkeypatch.setattr(mf, "_replay_best", boom)
    assert mf.recovered_convergence(res) is False


# ------------------------------------------------------------------ versioning
def test_version_fingerprint_cache_and_stamp_identity(monkeypatch):
    inputs = _cp1_inputs(10)
    v11_fp, v11_id = mf.methodology_fingerprint(), mf.input_id(mf.FROZEN, 1, inputs)
    f = mf.fit_inputs(mf.FROZEN, 1, inputs)
    assert f.stamp_version.startswith("mi1.1:") and f.stamp().startswith("mi1.1:")
    for name, value in (("FIT_VERSION", "1.0"), ("GRADIENT_TOL", 1e-5), ("HESSIAN_STEP", 1e-3),
                        ("HESSIAN_MIN_EIGENVALUE", 1e-4), ("RECOVERY_RULE", "none")):  # fmt: skip
        with monkeypatch.context() as m:
            m.setattr(mf, name, value)
            assert mf.methodology_fingerprint() != v11_fp, name
            assert mf.input_id(mf.FROZEN, 1, inputs) != v11_id, name
    # a 1.0 result can never be served from the 1.1 cache (different identity)
    with monkeypatch.context() as m:
        m.setattr(mf, "FIT_VERSION", "1.0")
        old = mf.fit_inputs(mf.FROZEN, 1, inputs)
    assert old.input_id != f.input_id and mf.fit_inputs(mf.FROZEN, 1, inputs).input_id == v11_id


def test_earlier_methodology_your_view_context(monkeypatch):
    """A Your View saved against a 1.0 market-implied starting point.

    * Research (Phase 8 R3, P8-YV): the participant's absolute estimate is preserved
      (the 1.0 deltas are never re-applied to the 1.1 baseline) and the notice says so.
    * A frozen round key (historical rounds keep their identity rule, ML-01): never
      applied, and the notice names the methodology change."""
    from diski9.app import lab

    r = {"fixture": {"id": 77}, "_starting_point": mf.payload(
        mf.fit_inputs(mf.LIVE, 77, _cp1_inputs(10)))}  # fmt: skip
    now = lab.model_context(r)
    assert now.startswith("mi1.1:")
    state = lab.normalise_state({"manual": {"home": 0.3, "away": -0.1}})
    old = "mi1.0:" + now.split(":", 1)[1]  # the same baseline, saved under 1.0
    store = lab.store_adjustment({}, 77, r, state, old)
    kept = lab.stored_adjustment(store, 77, r)
    base = lab.baseline_rounded(r)
    assert lab.breakdown(base, kept) == lab.breakdown(base, state)  # absolute estimate kept
    assert "is kept at" in lab.adjustment_notice(store, 77, r)
    key = "r:dev-hist:77"
    frozen = lab.store_adjustment({}, key, r, state, old)
    assert lab.stored_adjustment(frozen, key, r) is None
    assert "methodology version has changed" in lab.adjustment_notice(frozen, key, r)


@pytest.mark.parametrize("bad_axis", [0, 1])
def test_non_finite_gradient_component_is_never_masked(monkeypatch, bad_axis):
    """The real ``stationarity`` calculation: a NaN in either gradient component (the
    Hessian finite) makes the gradient NaN, and recovery is refused. ``max`` alone
    would hide a NaN in the second component."""
    res, best = _recoverable()
    lh, la = res.lambda_home, res.lambda_away
    real = proto._objective
    h = mf.GRADIENT_STEP

    def objective(lams, market):  # NaN only at the gradient probes along one axis
        x = (float(lams[0]), float(lams[1]))
        if abs(abs(x[bad_axis] - (lh, la)[bad_axis]) - h) < h / 10:
            return float("nan")
        return real(lams, market)

    monkeypatch.setattr(proto, "_objective", objective)
    grad, (e_min, e_max) = mf.stationarity(res.market, lh, la)
    assert grad != grad  # NaN
    assert e_min == e_min and e_min > 0  # the Hessian itself stayed finite and PD
    fake = SimpleNamespace(success=False, status=2, message=best.message, x=best.x.copy(),
                           fun=best.fun)  # fmt: skip
    monkeypatch.setattr(mf, "_replay_best", lambda market: fake)
    assert mf.recovered_convergence(res) is False
    # control: the same real calculation with a finite objective recovers
    monkeypatch.setattr(proto, "_objective", real)
    assert mf.recovered_convergence(res) is True
