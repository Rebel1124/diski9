"""CP9.7 Stage 4A (PostgreSQL): the launcher's fail-closed Your View checks and its
post-session verification, against real ``app_0016`` tables and a real application made
through the accepted Stage 2c+ path (the Stage 2c+ world). Disposable test database
only; nothing here touches ``diski9_phase9``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from test_backend_cp97_stage2c_plus import World

from diski9.backend.services import your_view as yv
from diski9.lucy import live_session as L


def _dbname(engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT current_database()")).scalar()


def test_your_view_ready_needs_the_named_database_and_both_tables(engine, pg_url, monkeypatch):
    assert L.your_view_ready(pg_url) is False  # the server names another database
    monkeypatch.setattr(L, "EVAL_DATABASE", _dbname(engine))
    assert L.your_view_ready(pg_url) is True
    assert L.your_view_ready(pg_url.replace(_dbname(engine), "no_such_database")) is False


def _applied(engine):
    w = World(engine)
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = -0.10
    yv.save_your_view(w.engine, w.p, w.ctx, st, expected_version=0)
    d = w.worker()
    assert w.apply(d, w.propose(d))["outcome"] == "applied"
    return w


def test_reconcile_reports_and_verifies_this_sessions_applications(engine):
    before = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    w = _applied(engine)
    with engine.connect() as conn:
        yvs = L._your_view_since(conn, w.uid, before)
        later = L._your_view_since(
            conn, w.uid, (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        )
    assert yvs["applications"] == 1 and yvs["not_persisted"] == []
    (row,) = yvs["rows"]
    assert row["source_kind"] == "research" and row["saved_version"] >= row["version_after"]
    assert yvs["proposals"] == {"consumed": 1}
    assert later["applications"] == 0 and later["proposals"] == {}


def _session(tmp_path, monkeypatch, pg_url, owner, started_at, apply):
    eval_dir = tmp_path / "eval"
    eval_dir.mkdir()
    (eval_dir / "session-20261214T000000Z.json").write_text(json.dumps(
        {"started_at": started_at, "owner": owner, "your_view_apply": apply}))  # fmt: skip
    env = tmp_path / "appdb.env"
    env.write_text(f"DISKI9_APP_DATABASE_URL={pg_url}\n")
    monkeypatch.setattr(L, "EVAL", eval_dir)
    monkeypatch.setattr(L, "APPDB_ENV", env)


def test_reconcile_command_end_to_end(engine, pg_url, tmp_path, monkeypatch, capsys):
    before = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    w = _applied(engine)
    _session(tmp_path, monkeypatch, pg_url, w.uid, before, apply=True)
    assert L.main(["reconcile"]) == 0
    out = capsys.readouterr().out
    report = json.loads(out[: out.rindex("}") + 1])
    assert report["your_view_apply"] is True and report["your_view"]["applications"] == 1
    assert out.rstrip().endswith("RECONCILED")


def test_reconcile_flags_an_application_in_a_session_that_did_not_turn_applying_on(
    engine, pg_url, tmp_path, monkeypatch, capsys
):
    """Fail closed: an application recorded during a session started without the switch
    can only mean the switch came from somewhere else; reconcile says so."""
    before = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    w = _applied(engine)
    _session(tmp_path, monkeypatch, pg_url, w.uid, before, apply=False)
    assert L.main(["reconcile"]) == 1
    out = capsys.readouterr().out
    # CP9.8 C6: the failed check is named, with its kind
    assert "CHECK FAILED (functional): your_view_consistent" in out
    assert "without this session's switch" in out


def test_an_application_not_reflected_in_the_saved_your_view_is_reported(engine):
    """Post-session verification: an application whose saved Your View is missing (here
    removed inside a rolled-back transaction) is listed as not persisted."""
    before = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    w = _applied(engine)
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            conn.execute(text("DELETE FROM app.your_view_adjustments WHERE user_id = :u"),
                         {"u": w.uid})  # fmt: skip
            yvs = L._your_view_since(conn, w.uid, before)
        finally:
            tx.rollback()
    assert yvs["applications"] == 1 and yvs["not_persisted"] == [yvs["rows"][0]["id"]]
