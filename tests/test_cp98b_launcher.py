"""CP9.8 Stage B: the owner launcher's ``--voice`` option (prepared for Gate L1, which is
not authorised). Pure helpers only: nothing is started, read from the owner's files or
sent anywhere."""

from __future__ import annotations

from decimal import Decimal

from diski9.lucy import live_session as L

BASE = {"PATH": "/usr/bin", "DEEPGRAM_API_KEY": "shell-dg", "CARTESIA_API_KEY": "shell-ca",
        "LUCY_VOICE_ENABLED": "1", "LUCY_VOICE_ID": "shell-voice"}  # fmt: skip


def env(voice=None):
    return L.child_env(BASE, creds={"OPENAI_API_KEY": "k"}, auth={}, appdb_url="u",
                       store_url="s", secret="x" * 40, ceiling=Decimal("3"),
                       voice_creds=voice)  # fmt: skip


def test_voice_keys_are_never_inherited_and_pass_only_with_voice():
    e = env()
    for k in ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "LUCY_VOICE_ENABLED", "LUCY_VOICE_ID"):
        assert k not in e  # the owner's shell never leaks Talk into a session
    v = env({"DEEPGRAM_API_KEY": "file-dg", "CARTESIA_API_KEY": "file-ca",
             "LUCY_VOICE_ID": "file-voice"})  # fmt: skip
    assert v["LUCY_VOICE_ENABLED"] == "1" and v["DEEPGRAM_API_KEY"] == "file-dg"
    assert v["LUCY_MONTHLY_BUDGET_USD"] == "3"  # the same session ceiling covers voice


def test_voice_credentials_report_names_only():
    creds, problems = L.voice_credentials({"DEEPGRAM_API_KEY": "secret-value"})
    assert creds == {"DEEPGRAM_API_KEY": "secret-value"}
    assert problems == ["CARTESIA_API_KEY is missing", "LUCY_VOICE_ID is missing"]
    assert "secret-value" not in " ".join(problems)


def test_a_voice_preflight_fails_closed_without_approved_prices(monkeypatch):
    from diski9.research_providers import voice_pricing as vp

    assert L.voice_prices_ok() is True  # P9-CP98-PRICES (16 Dec 2026), within 45 days
    monkeypatch.setattr(vp, "APPROVED", None)
    assert L.voice_prices_ok() is False


def test_the_reconcile_summary_includes_voice_and_flags_unsettled_reservations():
    def row(op, kind, vid, cap="0"):
        return {"operation": op, "units": {"kind": kind, "lookup_id": vid},
                "cap_relevant_usd": cap}  # fmt: skip

    rows = [row("stt", "reservation", "v1"), row("stt", "settlement", "v1", "0.0121"),
            row("tts", "reservation", "v2")]  # fmt: skip
    s = L.summarise(rows)
    assert s["voice_reserved"] == 2 and s["unsettled_voice"] == ["v2"]
    assert s["voice_charged_usd"] == "0.012100" and s["charged_usd"] == "0.012100"


def test_a_probe_cap_can_only_lower_the_session_cap():
    import pytest

    # K6: any explicit allowance up to the US$10.00 maximum; never above it
    assert L.probe_cap("1.00") == Decimal("1.00") and L.probe_cap("2.5") == Decimal("2.50")
    assert L.probe_cap("6.00") == Decimal("6.00") and L.probe_cap("10") == Decimal("10.00")
    for bad in ("0", "-1", "10.01", "10.001", "20", "nan", "lots"):
        with pytest.raises(ValueError):
            L.probe_cap(bad)
    assert L.session_ceiling(Decimal("12.80"), L.probe_cap("1.00")) == Decimal("13.80")
    # never above the authority (US$35, P9-CP98-AUTH-25-35; US$30 from K6)
    assert L.session_ceiling(Decimal("34.50"), L.probe_cap("1.00")) == Decimal("35")


def test_the_cap_option_reaches_the_checks_only_when_given(monkeypatch):
    got = []
    monkeypatch.setattr(L, "checks", lambda *a, **k: got.append(k) and None)
    assert L.main(["preflight"]) == 1 and L.main(["preflight", "--cap", "1.00"]) == 1
    assert got == [{}, {"cap": Decimal("1.00")}]
