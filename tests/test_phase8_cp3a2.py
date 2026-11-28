"""Phase 8 CP3A-2 items that remain after R4: the locked builder notice, model
wording, the frozen-snapshot notice, the latest-data line and the research Match Lab.

The Research only toggle, its default and the single-card home were replaced in R4
(record §15.29); the participation states, Home and the unified list are tested in
tests/test_phase8_r4ab.py."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from diski9.app.challenge import pages

from .test_app import EPL_FIX, data, populated  # noqa: F401  (fixtures)
from .test_challenge_ui import jtext
from .test_phase8_cp3a1 import _app, _named

NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)


def local(dt, fmt="%a %d %b, %H:%M"):
    return dt.strftime(fmt)


def test_locked_builder_notice_and_collapsed_how_to_play(data):  # noqa: F811
    from diski9.app.challenge.service import ChallengeService
    from diski9.challenge.config import DEFAULT_CONFIG
    from diski9.challenge.roundsheet import RoundAvailability, RoundStatus

    svc = ChallengeService(data)
    locked = RoundAvailability(RoundStatus.LOCKED, "Round locked", "old message", None)
    text = jtext(pages.unavailable(svc, None, "live", None, locked, data.local))
    assert pages.LOCKED_NOTICE in text and "Research only" not in pages.LOCKED_NOTICE
    assert "Try the demonstration round" not in text and '"m": "demo"' not in text
    assert "learn how the Challenge works with the demonstration" not in text
    assert "old message" not in text
    other = RoundAvailability(RoundStatus.INSUFFICIENT, "Not enough", "m", None)
    assert "Try the demonstration round" in jtext(
        pages.unavailable(svc, None, "live", None, other, data.local)
    )  # unchanged
    assert pages.how_to_play(True, DEFAULT_CONFIG).open is False


def test_model_version_wording_follows_the_model():
    from diski9.app import app as app_module
    from diski9.app import education
    from diski9.screener import goal_model as gm

    legend_src = Path(app_module.__file__).read_text()
    assert "come from Goal Model 1.0" not in legend_src
    assert "from Goal Model {gm.GOAL_MODEL_VERSION}" in legend_src
    assert "1.0" not in education.GLOSSARY["model_probability"]["long"]
    assert gm.GOAL_MODEL_VERSION == "1.1"


def test_snapshot_notice_carries_the_stored_time():
    snap = SimpleNamespace(is_demo=False, snapshot_at=NOW)
    rv = SimpleNamespace(snapshot_at=NOW - timedelta(minutes=5))
    text = jtext(pages.frozen_note(snap, rv, local))
    assert "frozen when this challenge was published" in text
    assert "Fri 27 Nov, 09:55 SAST" in text and "may differ" in text
    assert pages.frozen_note(SimpleNamespace(is_demo=True, snapshot_at=NOW), rv, local) is None
    assert pages.frozen_note(snap, None, local) is None  # prototype rounds are not published


def test_latest_data_line_above_the_research_list(data):  # noqa: F811
    context = _named(_app(data), "data_context")("/")
    text = jtext(context)
    assert "Latest available data" in text and "Model updated" in text
    assert "own collection times" in text and "live" not in text.lower()


def test_no_competitive_functionality_on_the_research_list(data):  # noqa: F811
    app = _app(data)
    research = {"fixture": EPL_FIX, "ctx": "research"}
    # CP3A-3: a research match in the Match Lab: analysis with latest data, no panel
    assert _named(app, "match_lab_panel")(research, None, {}, None, "/lab") is None
    assert _named(app, "screener_strip")(None, "/lab", research) is None
    body = _named(app, "update_detail")(research, "1X2", "/lab", [], None, {})[0]
    assert body is not None and "Weekly Challenge snapshot" not in jtext(body)
