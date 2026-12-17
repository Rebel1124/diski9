"""CP9.6-F: the owner-side live-session launcher (offline; nothing is started or called)."""

from __future__ import annotations

from decimal import Decimal

from diski9.lucy import live_session as L


def test_env_file_parsing(tmp_path):
    f = tmp_path / "x.env"
    f.write_text("# c\nexport A='1'\nB=\"two\"\nC=3\n\nBAD\n")
    assert L.read_env_file(f) == {"A": "1", "B": "two", "C": "3"}


def test_only_the_four_live_keys_are_taken():
    values = {"OPENAI_API_KEY": "k", "LIVEKIT_URL": "wss://x", "LIVEKIT_API_KEY": "a",
              "LIVEKIT_API_SECRET": "s", "DEEPGRAM_API_KEY": "d", "CARTESIA_API_KEY": "c"}  # fmt: skip
    creds, problems = L.live_credentials(values)
    assert set(creds) == set(L.LIVE_KEYS) and problems == []
    _, problems = L.live_credentials({**values, "LIVEKIT_URL": "http://x", "OPENAI_API_KEY": ""})
    assert "OPENAI_API_KEY is missing" in problems and any("wss://" in p for p in problems)
    assert all(p != "k" and p != "s" for p in problems)  # names only, never values


def test_sign_in_settings_are_allowlisted():
    main = {"DISKI9_SUPABASE_AUTH_URL": "u", "DISKI9_APP_SECRET_KEY": "s",
            "DISKI9_APP_DATABASE_URL": "postgres://main", "DISKI9_API_FOOTBALL_KEY": "f",
            "OPENAI_API_KEY": "o"}  # fmt: skip
    assert L.auth_settings(main) == {"DISKI9_SUPABASE_AUTH_URL": "u",
                                     "DISKI9_APP_SECRET_KEY": "s"}  # fmt: skip


def test_session_ceiling_is_month_to_date_plus_cap_never_above_the_authority():
    # K6: the allowance is explicit (no default), exact to the ledger's precision (never
    # rounded up) and never above the US$35 authority (P9-CP98-AUTH-25-35; US$30 from K6)
    cap = Decimal("3.00")
    assert L.session_ceiling(Decimal("1.234"), cap) == Decimal("4.234")
    assert L.session_ceiling(Decimal("1.2345678"), cap) == Decimal("4.234567")  # down
    assert L.session_ceiling(Decimal("0"), cap) == Decimal("3.00")
    assert L.session_ceiling(Decimal("33.50"), cap) == Decimal("35")
    from diski9.match_research.budget import require_authorised_ceiling

    assert require_authorised_ceiling(str(L.session_ceiling(Decimal("34.99"), cap))) <= 35


def test_child_environment_strips_voice_and_football_keys():
    base = {"PATH": "/bin", "HOME": "/h", "DEEPGRAM_API_KEY": "d", "CARTESIA_API_KEY": "c",
            "DISKI9_API_FOOTBALL_KEY": "f", "OPENAI_ORG_ID": "o", "PGPASSWORD": "p",
            "DISKI9_APP_DATABASE_URL": "postgres://main/diski9", "LUCY_TRANSPORT": "local"}  # fmt: skip
    env = L.child_env(base, creds={"OPENAI_API_KEY": "k", "LIVEKIT_URL": "wss://x",
                                   "LIVEKIT_API_KEY": "a", "LIVEKIT_API_SECRET": "s"},
                      auth={"DISKI9_SUPABASE_AUTH_URL": "u"},
                      appdb_url="postgres://h/diski9_phase9", store_url="sqlite:///f",
                      secret="z" * 48, ceiling=Decimal("3.00"))  # fmt: skip
    for k in ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "DISKI9_API_FOOTBALL_KEY",
              "OPENAI_ORG_ID", "PGPASSWORD"):  # fmt: skip
        assert k not in env, k
    assert env["DISKI9_APP_DATABASE_URL"].endswith("/diski9_phase9")
    assert env["LUCY_ENABLED"] == "1" and env["LUCY_TRANSPORT"] == "livekit"
    assert env["LUCY_MONTHLY_BUDGET_USD"] == "3.00" and env["DISKI9_JOBS_ENABLED"] == "0"
    assert env["PATH"] == "/bin"


def test_reconciliation_summary():
    rows = [
        {"operation": "lookup", "units": {"kind": "reservation", "lookup_id": "a"},
         "cap_relevant_usd": 0},
        {"operation": "lookup", "units": {"kind": "settlement", "lookup_id": "a",
                                          "exceeded_reservation": False},
         "cap_relevant_usd": Decimal("0.02")},
        {"operation": "lookup", "units": {"kind": "reservation", "lookup_id": "b"},
         "cap_relevant_usd": 0},
        {"operation": "research", "units": {"kind": "settlement",
                                            "exceeded_reservation": True},
         "cap_relevant_usd": Decimal("0.30")},
    ]  # fmt: skip
    s = L.summarise(rows)
    assert s["lookups_reserved"] == 2 and s["lookups_settled"] == 1
    assert s["unsettled_lookups"] == ["b"] and s["overruns"] == 1
    assert s["research_settlements"] == 1 and s["charged_usd"] == "0.320000"


def test_preflight_refuses_without_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(L, "CREDENTIALS", tmp_path / "none.env")
    monkeypatch.setattr(L, "APPDB_ENV", tmp_path / "none2.env")
    monkeypatch.setattr(L, "MAIN_ENV", tmp_path / "none3.env")
    assert L.main(["preflight"]) == 1
    assert "PROBLEM" in capsys.readouterr().out
