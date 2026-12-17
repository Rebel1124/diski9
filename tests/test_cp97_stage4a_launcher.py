"""CP9.7 Stage 4A: the evaluation-only Your View session switch in the live launcher.

Owner-approved Option 2: Stage 4B may apply Your View for real, only in ``diski9_phase9``
at ``app_0016``, only for a session started with ``--your-view-apply``. Offline checks of
the switch; the database checks run against PostgreSQL in
``tests/backend/test_backend_cp97_stage4a_launcher.py``.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from diski9.lucy import live_session as L

CAP = Decimal("2.00")  # K6: every preflight names its own allowance (--cap)

CREDS = {"OPENAI_API_KEY": "k", "LIVEKIT_URL": "wss://x", "LIVEKIT_API_KEY": "a",
         "LIVEKIT_API_SECRET": "s"}  # fmt: skip


def _env(base, **kw):
    return L.child_env(base, creds=CREDS, auth={"DISKI9_SUPABASE_AUTH_URL": "u"},
                       appdb_url="postgresql+psycopg://u@h/diski9_phase9",
                       store_url="sqlite:///f", secret="z" * 48, ceiling=Decimal("12.88"),
                       **kw)  # fmt: skip


def test_the_launcher_names_the_app_switch_exactly():
    from diski9.app.lucy_your_view import APPLY_FLAG

    assert L.YOUR_VIEW_APPLY_FLAG == APPLY_FLAG == "DISKI9_LUCY_YOUR_VIEW_APPLY"


def test_the_switch_is_never_inherited_and_is_set_only_when_the_session_asks():
    shell = {"PATH": "/bin", L.YOUR_VIEW_APPLY_FLAG: "1"}  # set in the owner's shell
    assert L.YOUR_VIEW_APPLY_FLAG not in _env(shell)
    assert L.YOUR_VIEW_APPLY_FLAG not in _env(shell, your_view_apply=False)
    on = _env({"PATH": "/bin"}, your_view_apply=True)
    assert on[L.YOUR_VIEW_APPLY_FLAG] == "1"
    # nothing else changes with it: same database, ceiling, limits and keys
    off = _env({"PATH": "/bin"})
    assert {k: v for k, v in on.items() if k != L.YOUR_VIEW_APPLY_FLAG} == off
    assert on["DISKI9_APP_DATABASE_URL"].endswith("/diski9_phase9")
    assert on["LUCY_MONTHLY_BUDGET_USD"] == "12.88" and on["LUCY_LIMITS_PROFILE"] == "dev"


def test_migration_rule():
    assert L.ACCEPTED_MIGRATIONS == ("app_0015", "app_0016")
    assert L.migration_ok("app_0015", False) and L.migration_ok("app_0016", False)
    assert not L.migration_ok("app_0015", True)  # applying needs the application tables
    assert L.migration_ok("app_0016", True)
    for bad in (None, "app_0014", "app_0017", ""):
        assert not L.migration_ok(bad, False) and not L.migration_ok(bad, True)


def test_the_main_checkouts_settings_must_not_turn_applying_on():
    assert not L.main_checkout_applies({})
    assert not L.main_checkout_applies({L.YOUR_VIEW_APPLY_FLAG: "0"})
    assert L.main_checkout_applies({L.YOUR_VIEW_APPLY_FLAG: "1"})
    assert L.main_checkout_applies({L.YOUR_VIEW_APPLY_FLAG: " 1 "})


def _files(tmp_path, monkeypatch, main_extra=""):
    for name, body in (("c.env", "\n".join(f"{k}={v}" for k, v in CREDS.items())),
                       ("a.env", "DISKI9_APP_DATABASE_URL=postgresql+psycopg://u@h/diski9_phase9"),
                       ("m.env", "DISKI9_SUPABASE_AUTH_URL=u\n" + main_extra)):  # fmt: skip
        f = tmp_path / name
        f.write_text(body)
        f.chmod(0o600)
    monkeypatch.setattr(L, "CREDENTIALS", tmp_path / "c.env")
    monkeypatch.setattr(L, "APPDB_ENV", tmp_path / "a.env")
    monkeypatch.setattr(L, "MAIN_ENV", tmp_path / "m.env")
    store = tmp_path / "football.sqlite"
    store.write_text("")
    monkeypatch.setattr(L, "STORE", store)
    import builtins

    real = builtins.__import__

    def fake_import(name, *a, **k):  # the live packages are not installed offline
        if name in ("openai", "livekit.agents", "livekit.api"):
            return None
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def _db(monkeypatch, current, ready=True):
    from diski9.backend.db import migrate

    seen = []
    monkeypatch.setattr(migrate, "current", lambda url: current)
    monkeypatch.setattr(L, "_owner_and_month", lambda url: ("owner-1", Decimal("9.88")))
    monkeypatch.setattr(L, "your_view_ready", lambda url: seen.append(url) or ready)
    # CP9.8 Gate L1 preparation: the launcher also reads the evaluation programme and the
    # budget month; neither is what these tests examine (tests/test_cp98l1_prep.py does)
    monkeypatch.setattr(
        L,
        "_programme",
        lambda url, owner: {
            "programme_spent": Decimal("0"),
            "open_usd": Decimal("0"),
            "running_research": 0,
        },
    )
    monkeypatch.setattr(L, "month_ok", lambda now: True)
    monkeypatch.setattr(L, "_foreign_now", lambda: [])
    return seen


def test_checks_for_an_ordinary_session_accept_either_migration_and_stay_preview_only(
    tmp_path, monkeypatch, capsys
):
    _files(tmp_path, monkeypatch)
    for current in ("app_0015", "app_0016"):
        seen = _db(monkeypatch, current)
        c = L.checks(cap=CAP)
        assert c is not None and c["your_view_apply"] is False, current
        assert seen == []  # the Your View check belongs to the applying session only
        assert "Your View applying: off (proposals preview only)" in capsys.readouterr().out
        assert c["ceiling"] == Decimal("11.88")  # month to date 9.88 + the explicit 2.00


def test_checks_for_an_applying_session_fail_closed(tmp_path, monkeypatch, capsys):
    _files(tmp_path, monkeypatch)
    _db(monkeypatch, "app_0015")
    assert L.checks(your_view_apply=True, cap=CAP) is None  # not yet migrated
    assert "needs app_0016" in capsys.readouterr().out
    _db(monkeypatch, "app_0016", ready=False)
    assert L.checks(your_view_apply=True, cap=CAP) is None  # wrong database or no tables
    _db(monkeypatch, "app_0016", ready=True)
    c = L.checks(your_view_apply=True, cap=CAP)
    assert c is not None and c["your_view_apply"] is True
    assert "ON for this session only, in diski9_phase9" in capsys.readouterr().out


def test_checks_refuse_when_the_main_checkout_turns_applying_on(tmp_path, monkeypatch, capsys):
    _files(tmp_path, monkeypatch, main_extra=f"{L.YOUR_VIEW_APPLY_FLAG}=1\n")
    _db(monkeypatch, "app_0016")
    assert L.checks(cap=CAP) is None and L.checks(your_view_apply=True, cap=CAP) is None
    out = capsys.readouterr().out
    assert "PROBLEM Your View applying is not turned on in the main checkout" in out


def test_the_option_reaches_the_checks_and_is_off_by_default(monkeypatch):
    got = []
    monkeypatch.setattr(L, "checks", lambda your_view_apply=False, development_rounds=False:
                        got.append(your_view_apply))  # fmt: skip
    assert L.main(["preflight"]) == 1 and L.main(["start"]) == 1
    assert L.main(["preflight", "--your-view-apply"]) == 1
    assert L.main(["start", "--your-view-apply", "--port", "8052"]) == 1
    assert got == [False, False, True, True]


def test_the_switch_is_written_to_no_file_and_the_record_holds_only_a_boolean():
    src = Path(L.__file__).read_text()
    start = src[src.index("def cmd_start") : src.index("def cmd_reconcile")]
    assert '"your_view_apply": c["your_view_apply"]' in start  # a boolean in the record
    assert "YOUR_VIEW_APPLY_FLAG" not in start  # the switch is only in child_env
    assert src.count("env[YOUR_VIEW_APPLY_FLAG] = ") == 1
    record = json.dumps({"your_view_apply": True})
    assert L.YOUR_VIEW_APPLY_FLAG not in record


def test_unchanged_safeguards():
    from diski9.match_research.budget import APPLICATION_CEILING_USD

    # maximum session allowance US$10.00 (US$3.00 before K6); ceiling US$35
    # (P9-CP98-AUTH-25-35; US$30 from K6, US$20 before)
    assert L.EVAL_DATABASE == "diski9_phase9" and Decimal("10.00") == L.SESSION_CAP_USD
    assert Decimal("35") == APPLICATION_CEILING_USD and L.SESSION_LIMITS_PROFILE == "dev"
    assert "DISKI9_" in L.STRIP and tuple(CREDS) == L.LIVE_KEYS
