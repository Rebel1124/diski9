"""CP9.7 Stage 4B, Option B (owner-approved): session-scoped development-round visibility.

One switch (``DISKI9_SHOW_DEVELOPMENT_ROUNDS``) governs both the Weekly Challenge pages and
Lucy's portfolio tools; off by default, set only by the launcher for a session started
with ``--development-rounds``, never inherited, refused in production. Development rounds
carry synthetic market prices: the portfolio view and Lucy's instructions say so.
PostgreSQL: ``tests/backend/test_backend_cp97_stage4b_dev_rounds.py``.
"""

from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.backend import dev_visibility as dv
from diski9.lucy import assistant
from diski9.lucy import live_session as L
from diski9.owner_tools import portfolio as pf
from diski9.research_eval import portfolio_what_if as h

CREDS = {"OPENAI_API_KEY": "k", "LIVEKIT_URL": "wss://x", "LIVEKIT_API_KEY": "a",
         "LIVEKIT_API_SECRET": "s"}  # fmt: skip
SRC = Path(dv.__file__).resolve().parents[1]


def _env(base, **kw):
    return L.child_env(base, creds=CREDS, auth={}, appdb_url="postgresql+psycopg://u@h/diski9_phase9",
                       store_url="sqlite:///f", secret="z" * 48, ceiling=Decimal("13.52"),
                       **kw)  # fmt: skip


# ----------------------------------------------------------------- the switch
def test_one_switch_name_everywhere():
    assert dv.FLAG == L.DEV_ROUNDS_FLAG == "DISKI9_SHOW_DEVELOPMENT_ROUNDS"


def test_visibility_is_off_by_default_and_on_only_for_exactly_one(monkeypatch):
    monkeypatch.delenv("DISKI9_APP_ENVIRONMENT", raising=False)
    assert dv.development_rounds_visible({}) is False
    for v in ("0", "true", "yes", " 1", ""):
        assert dv.development_rounds_visible({dv.FLAG: v}) is False, v
    assert dv.development_rounds_visible({dv.FLAG: "1"}) is True


def test_visibility_is_refused_in_production(monkeypatch):
    monkeypatch.setenv("DISKI9_APP_ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="refused in production"):
        dv.development_rounds_visible({dv.FLAG: "1"})
    assert dv.development_rounds_visible({}) is False  # off is always allowed


def test_the_pages_and_lucys_tools_read_the_same_switch():
    """No second mechanism: the app backend and the live worker both call the helper, and
    nothing else reads the variable."""
    app = (SRC / "app" / "app.py").read_text()
    prod = (SRC / "lucy" / "production.py").read_text()
    assert "development_rounds_visible(os.environ)" in app
    assert "show_dev = development_rounds_visible()" in prod
    assert "include_development=show_dev" in prod
    readers = [p for p in SRC.rglob("*.py")
               if f'get("{dv.FLAG}")' in p.read_text() or f'["{dv.FLAG}"]' in p.read_text()]  # fmt: skip
    assert readers == [], readers


def test_launcher_switch_is_session_scoped_and_never_inherited():
    shell = {"PATH": "/bin", dv.FLAG: "1"}
    assert dv.FLAG not in _env(shell)
    on = _env({"PATH": "/bin"}, development_rounds=True)
    assert on[dv.FLAG] == "1"
    assert {k: v for k, v in on.items() if k != dv.FLAG} == _env({"PATH": "/bin"})
    both = _env({"PATH": "/bin"}, development_rounds=True, your_view_apply=True)
    assert both[dv.FLAG] == "1" and both[L.YOUR_VIEW_APPLY_FLAG] == "1"


def test_launcher_option_reaches_the_checks_and_is_off_by_default(monkeypatch):
    got = []
    monkeypatch.setattr(L, "checks", lambda your_view_apply=False, development_rounds=False:
                        got.append((your_view_apply, development_rounds)))  # fmt: skip
    assert L.main(["preflight"]) == 1 and L.main(["start"]) == 1
    assert L.main(["preflight", "--development-rounds"]) == 1
    assert L.main(["start", "--your-view-apply", "--development-rounds"]) == 1
    assert got == [(False, False), (False, False), (False, True), (True, True)]


def test_session_record_and_reconcile_carry_the_switch():
    src = Path(L.__file__).read_text()
    start = src[src.index("def cmd_start") : src.index("def cmd_reconcile")]
    assert '"development_rounds": c["development_rounds"]' in start
    assert "DEV_ROUNDS_FLAG" not in start  # the switch itself is only in child_env
    rec = src[src.index("def cmd_reconcile") : src.index("def _your_view_since")]
    assert '"development_rounds": bool(m.get("development_rounds"))' in rec


def test_main_checkout_must_not_turn_development_rounds_on():
    src = Path(L.__file__).read_text()
    assert "development rounds are not turned on in the main checkout's settings" in src


# ----------------------------------------------------------------- synthetic prices
def _data(development):
    d = copy.deepcopy(h.offline_state(state_b=False)["data"])
    if development is not None:
        d["round"]["development"] = development
    return d


def test_development_round_view_says_prices_are_synthetic():
    for part in pf.PARTS:
        dev = pf.model_view(_data(True), part)
        assert dev["round"]["market_prices"] == pf.SYNTHETIC_PRICES, part
        assert "synthetic" in dev["round"]["market_prices"]


def test_real_round_views_are_unchanged():
    for dev in (False, None):
        for part in pf.PARTS:
            assert "market_prices" not in pf.model_view(_data(dev), part)["round"]
    # the figures themselves are identical with and without the label
    a, b = pf.model_view(_data(True)), pf.model_view(_data(False))
    a["round"].pop("market_prices")
    assert a == b


def test_lucy_is_told_to_name_synthetic_prices_and_never_sell_them():
    rule = assistant.DEVELOPMENT_ROUND_RULE
    assert rule in assistant.LUCY.instructions
    for phrase in ("synthetic", "distinct from the model", "never present a synthetic value "
                   "as a real market opportunity"):  # fmt: skip
        assert phrase in rule


def test_builder_labels_a_development_round():
    src = (SRC / "app" / "challenge" / "pages.py").read_text()
    assert '"Development · synthetic odds, evaluation only · "' in src
    assert '" · synthetic odds, evaluation only"' in src
