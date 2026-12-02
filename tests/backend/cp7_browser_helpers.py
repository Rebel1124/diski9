"""Phase 8 CP7.2 browser journey support: a disposable database seeded through the real
services with clearly synthetic development data (synthetic results, "Synthetic"
usernames), the twenty computer opponents entering through the CP7.1 runner, real
onboarded accounts (mock identity provider) with real application sessions, and the
real Dash app. Used by ``test_backend_cp7_portfolio_browser.py`` (and for the CP7.2
visual review screenshots).

Rounds (development stream, two-round championships):

* R1 and R2: humans and opponents, closed, settled with a synthetic scenario,
  finalised and published (the championship completes after R2);
* R3: humans and opponents entered, the entry deadline passed, **not** locked or
  settled: the unranked "Confirmed portfolios" state.

Accounts: ``thandi`` (shares, public), ``sipho`` (does not share), ``lerato`` (shares,
anonymous), ``viewer`` (no entry). Celebrations are acknowledged so they never cover
the leaderboard."""

from __future__ import annotations

import contextlib
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from auth_helpers import FakeProvider, make_settings
from champ_helpers import isolated_engine, operator, set_required
from cp6_browser_helpers import keep_only, session_cookie
from rolling_helpers import keys_excluding
from svc_helpers import principal, wait_until

from diski9.backend import dev_championship as dc
from diski9.backend.auth import accounts as acct
from diski9.backend.auth.provider import ProviderIdentity
from diski9.backend.db import transaction
from diski9.backend.devdata import dev_snapshot
from diski9.backend.services import computer_opponents as co
from diski9.backend.services import drafts
from diski9.backend.services import entries as es
from diski9.backend.services import results as rs
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as st
from diski9.backend.settlement_scenarios import apply_scenario

PEOPLE = {
    "thandi": ("Thandi Synthetic", True, "public"),
    "sipho": ("Sipho Synthetic", False, "public"),
    "lerato": ("Lerato Synthetic", True, "anonymous"),
    "viewer": ("Viewer Synthetic", False, "public"),
}
ENTRANTS = ("thandi", "sipho", "lerato")


def account(engine, provider, settings, key: str):
    name, sharing, mode = PEOPLE[key]
    email = f"cp72-{key}-{uuid.uuid4().hex[:6]}@example.com"
    subject = provider.add_user(email, "Cp72-Synthetic-1")
    with transaction(engine) as conn:
        uid = acct.ensure_app_user(conn, ProviderIdentity("supabase", subject, email, True))
        acct.complete_onboarding(conn, uid, username=name,
                                 terms_version=settings.app_terms_version, accepted_terms=True,
                                 age_confirmed=True)  # fmt: skip
        if sharing:
            acct.set_portfolio_sharing(conn, uid, True)
        if mode == "anonymous":
            acct.set_privacy(conn, uid, "anonymous")
    return uid, email


def open_round(engine, op, code: str, seed: int, deadline_seconds: int = 30):
    now, sched, config, first = dc.opening_parameters(engine, deadline_seconds)
    snap = dev_snapshot(code, now, first, seed=seed, fixtures=40, spacing=timedelta(minutes=1),
                        config=config)  # fmt: skip
    v = svc.create_round(engine, op, code=code, window_start=snap.window[0],
                         window_end=snap.window[1], development=True,
                         schedule_code=dc.DEV_SCHEDULE, expected_schedule_id=sched.id)  # fmt: skip
    return svc.publish_round(engine, op, v.id, snap, source="development"), snap


def enter_everyone(engine, view, snap, uids):
    fixtures = sorted({o.fixture_id for o in snap.outcomes})
    for i, key in enumerate(ENTRANTS):  # three different synthetic human portfolios
        p = principal(engine, user_id=uids[key][0])
        keys = keys_excluding(snap, exclude=frozenset(fixtures[: 3 * i]))
        d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
        es.confirm_entry(engine, p, view.id, draft_version=d.version, expected_entry_version=0,
                         idempotency_key=f"cp72-{key}-{view.code}")  # fmt: skip
    mp = pytest.MonkeyPatch()  # the computer window rules are CP7.1's (tested there)
    mp.setattr(co, "window_reason", lambda r, now: None if r.status == "open" else r.status)
    try:
        rep = co.enter_round(engine, view.id)
    finally:
        mp.undo()
    assert rep.count("confirmed") == 20, rep.summary


def settle_and_publish(engine, op, view, scenario: str) -> None:
    wait_until(engine, view.deadline_at)
    svc.lock_round(engine, svc.SYSTEM, view.id)
    rs.set_result_mode(engine, op, view.id, "synthetic")
    apply_scenario(engine, op, view.id, scenario, horizon=timedelta(seconds=2))
    with transaction(engine) as conn:
        from sqlalchemy import text

        cutoff = conn.execute(text("SELECT settle_cutoff_at FROM app.rounds WHERE id = :r"),
                              {"r": view.id}).scalar_one()  # fmt: skip
    st.settle_round(engine, op, view.id, as_of=cutoff + timedelta(seconds=1))
    dc._finalise(engine, SimpleNamespace(get=lambda *a: operator(engine)), view.id)


def seed(pg_url: str, db: str, port: int, tmp: Path, *, set_backend=None) -> dict:
    from test_backend_phase8_cp3a5 import _football

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.app.challenge.persist import Backend
    from diski9.backend.auth.web import AuthRuntime

    eng, _ = isolated_engine(pg_url, db)
    set_required(eng, 2)
    settings = make_settings(app_site_url=f"http://127.0.0.1:{port}")
    provider = FakeProvider()
    runtime = AuthRuntime.create(eng, settings, provider)
    uids = {k: account(eng, provider, settings, k) for k in PEOPLE}
    co.ensure_opponents(eng)
    op = operator(eng)
    codes = {}
    for n, (seed_, scenario) in enumerate(((7301, "one-bucket-wins"), (7302, "all-correct")), 1):
        v, snap = open_round(eng, op, f"dev-cp72-r{n}", seed_)
        enter_everyone(eng, v, snap, uids)
        settle_and_publish(eng, op, v, scenario)
        codes[f"r{n}"] = v.code
    v3, snap3 = open_round(eng, op, "dev-cp72-r3", 7303)
    enter_everyone(eng, v3, snap3, uids)
    wait_until(eng, v3.deadline_at)  # closed to entries; deliberately not locked or settled
    codes["r3"] = v3.code
    secret = settings.secret()
    for key in ENTRANTS:  # acknowledge achievements so no celebration covers the boards
        with contextlib.suppress(Exception):  # nothing to acknowledge
            keep_only(eng, secret, uids[key][0], set())
    backend = Backend(eng, show_development=True)
    (set_backend or (lambda f: setattr(appmod, "competition_backend", f)))(lambda auth: backend)
    from datetime import UTC, datetime

    store = _football(tmp, datetime.now(UTC).replace(microsecond=0))
    app = create_app(ScreenerData(store, ttl_seconds=0), auth=runtime)
    cookies = {k: session_cookie(runtime, provider, *uids[k]) for k in uids}
    return {"engine": eng, "app": app, "cookies": cookies, "codes": codes,
            "cookie_name": settings.session_cookie_name, "secret": secret,
            "names": {k: v[0] for k, v in PEOPLE.items()}}  # fmt: skip
