"""CP9.8 WP-E Option A: the production keyterm export for the spike's microphone test.

Offline: no provider call, no API-Football call, synthetic fixtures only. The round trip
loads the spike's validator by path (tests only; production never imports the spike)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from diski9.lucy import keyterm_export as X
from diski9.lucy import keyterms as K
from diski9.lucy import voice_worker as VW

MATCH = NS(home="Leeds United", away="Fulham", competition="Premier League")
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
SPIKE = Path(__file__).resolve().parents[1] / "spikes" / "lucy"


def spike_terms():
    sys.path.insert(0, str(SPIKE))
    try:
        from lucy_spike import terms
    finally:
        sys.path.pop(0)
    return terms


def stored(tmp_path):
    from diski9.football_tools import FootballStore

    from . import demo_store as D

    path = tmp_path / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW), D


# ================================================================== production export
def test_the_export_is_exactly_the_production_list_and_nothing_else():
    doc = X.build(MATCH, mode="given", commit="abc1234def56", now=NOW)
    assert set(doc) == X.FIELDS
    assert doc["terms"] == K.keyterms_for(MATCH) and doc["count"] == len(doc["terms"]) <= 100
    assert doc["terms"][:3] == ["Leeds United", "Fulham", "Premier League"]
    assert doc["list_id"] == "wpe-dynamic" and doc["base_list"] == "football-v2"
    assert doc["terms_sha256"] == X.terms_digest(doc["terms"])
    assert doc["match"] == {"mode": "given", "home": "Leeds United", "away": "Fulham",
                            "competition": "Premier League"}  # fmt: skip
    assert doc["created_at"] == "2026-12-19T12:00:00Z"
    none = X.build(None, commit="unknown", now=NOW)
    assert none["terms"] == K.keyterms_for(None) and none["match"] == {"mode": "none"}


def test_no_profile_value_or_credential_can_reach_the_export(monkeypatch, tmp_path):
    """Synthetic profile and synthetic credential values in the environment never appear:
    the builder reads neither, and the document's fields are a closed set."""
    secret = "sk-SYNTHETIC-not-a-key-0000"
    monkeypatch.setenv("DEEPGRAM_API_KEY", secret)
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    prof = tmp_path / "owner.json"
    prof.write_text(json.dumps({"favourite_teams": ["Synthetic Rovers"],
                                "preferred_name": "Synthname"}))  # fmt: skip
    monkeypatch.setenv("LUCY_OWNER_PROFILE", str(prof))
    text = json.dumps(X.build(MATCH, mode="given", commit="unknown", now=NOW))
    for s in (secret, "Synthetic Rovers", "Synthname", "API_KEY", "profile"):
        assert s not in text
    src = Path(X.__file__).read_text()
    assert "owner_profile" not in src and "environ" not in src and "api_football" not in src


def test_a_stored_fixture_is_resolved_exactly_as_talk_resolves_it(tmp_path):
    store, D = stored(tmp_path)
    doc = X.from_store(store, D.MAIN, commit="unknown", now=NOW)
    assert doc["terms"] == VW.match_keyterms(store, D.MAIN)  # Talk's own path
    assert doc["match"]["mode"] == "stored" and doc["match"]["fixture_id"] == D.MAIN


def test_an_unresolvable_fixture_fails_instead_of_falling_back(tmp_path):
    store, _ = stored(tmp_path)
    assert VW.match_keyterms(store, 987654321) == K.keyterms_for(None)  # Talk falls back
    for bad in (987654321, 0, -3, "x"):
        with pytest.raises(X.ExportError):
            X.from_store(store, bad, commit="unknown")


def test_unusable_match_names_fail_rather_than_export_a_list_without_the_match():
    for m in (NS(home="Leeds\nUnited", away="Fulham", competition="Premier League"),
              NS(home="Leeds United", away="x" * 60, competition="Premier League")):  # fmt: skip
        with pytest.raises(X.ExportError):
            X.build(m, mode="given", commit="unknown")


def test_the_vocabulary_version_identifies_the_builder_inputs(monkeypatch):
    v = X.vocabulary_version()
    assert len(v) == 16 and v == X.vocabulary_version()
    monkeypatch.setattr(K, "DISPLACEABLE", tuple(reversed(K.DISPLACEABLE)))
    assert X.vocabulary_version() != v


def test_an_existing_export_is_not_replaced_without_force(tmp_path):
    out = tmp_path / "x" / "wpe.json"
    doc = X.build(None, commit="unknown", now=NOW)
    X.write(doc, out)
    with pytest.raises(X.ExportError):
        X.write(doc, out)
    X.write(doc, out, force=True)
    assert json.loads(out.read_text()) == doc


def test_the_source_commit_is_recorded():
    c = X.source_commit()
    assert c == "unknown" or len(c.split("+")[0]) == 12


# ================================================================== spike import (round trip)
def test_the_spike_accepts_the_production_export_unchanged(tmp_path):
    T = spike_terms()
    out = tmp_path / "wpe.json"
    X.write(X.build(MATCH, mode="given", commit="abc1234def56", now=NOW), out)
    doc = T.load_keyterm_export(out)
    assert doc["terms"] == K.keyterms_for(MATCH)
    assert T.export_digest(doc["terms"]) == X.terms_digest(doc["terms"])
    assert T._EXPORT_FIELDS == X.FIELDS and T._MATCH_FIELDS == X.MATCH_FIELDS
    assert T._EXPORT_TERM.pattern == K._TERM.pattern
    assert (T.EXPORT_FORMAT, T.EXPORT_FORMAT_VERSION, T.EXPORT_LIST) == (
        X.FORMAT, X.FORMAT_VERSION, X.LIST_ID)  # fmt: skip


def test_the_spike_accepts_stored_and_no_match_exports(tmp_path):
    T = spike_terms()
    store, D = stored(tmp_path)
    for i, doc in enumerate((X.from_store(store, D.MAIN, commit="unknown", now=NOW),
                             X.build(None, commit="abc1234+modified", now=NOW))):  # fmt: skip
        out = tmp_path / f"e{i}.json"
        X.write(doc, out)
        assert T.load_keyterm_export(out)["terms"] == doc["terms"]
