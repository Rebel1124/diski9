"""CP9.6-B/C local preview (development only; read-only; no provider or API-Football access).

Runs the real Diski 9 Dash app (guest mode) against a football store opened READ-ONLY,
with the application clock pinned to the store's data date, so Match Lab shows that
week's fixtures with their Power & Tempo card and Training Ground shows topics 8-10.

    .venv/bin/python tools/cp96_preview.py --store PATH/TO/store.sqlite
    # then open http://127.0.0.1:8096/  (Match Lab: /lab?fixture=<id>&ctx=research)

``--lucy-demo`` (CP9.6-D) adds the owner-only Lucy workspace with scripted demo replies:
offline, no AI, no provider call, with a demonstration owner signed in.
``--now`` overrides the pinned clock (ISO time). ``--list`` prints the fixtures that have
Engine 3.1.0 Goal Model estimates (State A) with their Match Lab links and exits.
The store file is never written (SQLite read-only URI).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diski9.app.app import create_app  # noqa: E402
from diski9.app.data import ScreenerData  # noqa: E402
from diski9.screener.engine import ENGINE_VERSION  # noqa: E402


def read_only_engine(path: Path):
    return create_engine(f"sqlite:///file:{path.resolve()}?mode=ro&uri=true")


def pinned_now(engine) -> datetime:
    """Just after the newest cached cutoff, so the week's fixtures are upcoming."""
    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT max(cutoff) FROM screener_results WHERE engine_version = :v"),
            {"v": ENGINE_VERSION},
        ).scalar()
    if not raw:
        raise SystemExit(f"No Engine {ENGINE_VERSION} estimates in this store.")
    t = datetime.fromisoformat(str(raw))
    return (t if t.tzinfo else t.replace(tzinfo=UTC)) + timedelta(minutes=1)


def state_a_fixtures(engine) -> list[tuple[int, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT fixture_id, payload FROM screener_results WHERE engine_version = :v "
                "AND basis = 'overall' AND superseded_at IS NULL ORDER BY fixture_id"
            ),
            {"v": ENGINE_VERSION},
        ).all()
    out = []
    for fid, payload in rows:
        p = json.loads(payload)
        if (p.get("goal_model") or {}).get("available"):
            f = p["fixture"]
            out.append((fid, f"{f['competition']}: {f['home']} v {f['away']} ({f['kickoff']})"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", required=True, type=Path)
    ap.add_argument("--port", type=int, default=8096)
    ap.add_argument("--now", help="pin the clock to this ISO time instead")
    ap.add_argument("--list", action="store_true")
    ap.add_argument(
        "--lucy-demo",
        action="store_true",
        help="enable the Lucy workspace with scripted demo replies (offline, no AI, "
        "no provider call; a demonstration owner is signed in)",
    )
    args = ap.parse_args()
    engine = read_only_engine(args.store)
    now = datetime.fromisoformat(args.now) if args.now else pinned_now(engine)
    if args.list:
        for fid, label in state_a_fixtures(engine):
            print(f"/lab?fixture={fid}&ctx=research  {label}")
        return
    data = ScreenerData(engine, ttl_seconds=3600, clock=lambda: now)
    lucy = None
    if args.lucy_demo:  # CP9.6-D: offline demonstration only (refused in production)
        from diski9.football_tools import FootballStore
        from diski9.lucy.demo import build_demo_service

        store = FootballStore(f"sqlite:///{args.store.resolve()}", clock=lambda: now)
        from diski9.lucy.demo import ticking

        lucy = build_demo_service(store, clock=ticking(lambda: now), delay_s=0.8, research_delay_s=3.0)
        print("Lucy demo: scripted replies, offline, no AI and no provider calls.")
    app = create_app(data, lucy=lucy)
    print(f"Clock pinned to {now.isoformat()} · http://127.0.0.1:{args.port}/")
    app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()
