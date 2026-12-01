"""Phase 8 CP6.2 browser journey support: a disposable database seeded through the real
settlement, finalisation and championship services with clearly synthetic results, real
onboarded accounts (mock identity provider) with real application sessions, and the real
Dash app. Used by ``test_backend_cp6_celebration_browser.py`` (and for screenshots).

Scenario accounts all enter the same portfolios in three development rounds (two-round
championships): R1 a winning default portfolio, R2 the X portfolio, R3 the Y portfolio
(the Phase 7 badge portfolios), so each has three rounds of championship points (shared
first place), all six badge types (Semi-Pro) and milestones in two championships.
Partial acknowledgements through the accepted service then leave exactly one kind of
celebration pending for some of them."""

from __future__ import annotations

import uuid
from pathlib import Path

from auth_helpers import FakeProvider, make_settings
from champ_helpers import (
    WIN,
    build,
    finalise,
    isolated_engine,
    lose,
    operator,
    prepare,
    set_required,
    winner,
)
from pg_helpers import make_user
from svc_helpers import principal

from diski9.backend.auth.accounts import complete_onboarding, ensure_app_user
from diski9.backend.auth.provider import ProviderIdentity
from diski9.backend.db import transaction
from diski9.backend.services import celebrations as ce

HOME4 = tuple((i, "1X2", "HOME") for i in range(4))
X = HOME4 + tuple((i, "OU25", "OVER_2_5") for i in (4, 5, 6)) + ((7, "1X2", "DRAW"),
                                                               (8, "1X2", "DRAW"))  # fmt: skip
Y = HOME4 + tuple((i, "BTTS", "BTTS_YES") for i in (4, 5, 6)) + ((7, "1X2", "AWAY"),
                                                                (8, "1X2", "AWAY"))  # fmt: skip
STREAM = "development"
WINNERS = (
    "all",
    "pb",
    "badges",
    "level",
    "ms",
    "journey",
    "fallback",
    "switch",
    "pbuild",
    "pbuild2",
)
#: what each scenario leaves pending (everything else acknowledged through the service)
KEEP = {"pb": {"rounds", "badges"}, "badges": {"badges"}, "level": {"level"},
        "ms": {"milestones"}}  # fmt: skip


def res_x(i):
    return (3, 0) if i < 4 else (2, 1) if i < 7 else (1, 1) if i < 9 else (1, 0)


def res_y(i):
    return (2, 0) if i < 4 else (1, 1) if i < 7 else (0, 1) if i < 9 else (1, 0)


def account(engine, provider, settings, name: str) -> uuid.UUID:
    """An onboarded account linked to a (mock) provider identity, as sign-up creates it."""
    email = f"cp6-{name}-{uuid.uuid4().hex[:6]}@example.com"
    subject = provider.add_user(email, "Cp6-Synthetic-1")
    with transaction(engine) as conn:
        uid = ensure_app_user(conn, ProviderIdentity("supabase", subject, email, True))
        complete_onboarding(conn, uid, username=f"Cp6{name[:6]}{uuid.uuid4().hex[:4]}",
                            terms_version=settings.app_terms_version, accepted_terms=True,
                            age_confirmed=True)  # fmt: skip
    return uid, email


def session_cookie(runtime, provider, uid, email) -> str:
    """A real application session (as sign-in creates it); the value of the cookie."""
    with transaction(runtime.engine) as conn:
        return runtime.sessions.start(conn, uid, provider._issue(email))


def keep_only(engine, secret: bytes, uid, keep: set[str]) -> None:
    """Acknowledge everything except ``keep`` through the accepted service (a genuine
    signed presentation of the acknowledged part)."""
    p = principal(engine, user_id=uid)
    c = ce.pending(engine, p, secret=secret, stream=STREAM, include_development=True)
    a = c.acknowledgement
    part = ce.Acked(
        frozenset() if "rounds" in keep else a.points_rounds,
        {} if "badges" in keep else a.badges,
        ce.ac.Level.BEGINNER if "level" in keep else a.level,
        {} if "milestones" in keep else a.milestones,
    )
    ce.acknowledge(engine, p, ce.sign_token(secret, uid, STREAM, part), secret=secret,
                   stream=STREAM, include_development=True)  # fmt: skip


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
    uids = {n: account(eng, provider, settings, n) for n in (*WINNERS, "none")}
    with transaction(eng) as conn:
        losers = [make_user(conn) for _ in range(2)]
    op = operator(eng)
    for spec, res, extra in ((WIN, winner, False), (X, res_x, True), (Y, res_y, True)):
        plan = [(uids[n][0], spec) for n in WINNERS] + [(u, lose(i)) for i, u in enumerate(losers)]
        made = build(eng, [plan], extra_outcomes=extra)
        prepare(eng, op, made, res)
        finalise(eng, op, made[0])
    secret = settings.secret()
    for name, keep in KEEP.items():
        keep_only(eng, secret, uids[name][0], keep)
    backend = Backend(eng, show_development=True)
    (set_backend or (lambda f: setattr(appmod, "competition_backend", f)))(lambda auth: backend)
    from datetime import UTC, datetime

    store = _football(tmp, datetime.now(UTC).replace(microsecond=0))
    app = create_app(ScreenerData(store, ttl_seconds=0), auth=runtime)
    cookies = {n: session_cookie(runtime, provider, *uids[n]) for n in uids}
    return {"engine": eng, "app": app, "cookies": cookies, "cookie_name": settings.session_cookie_name,
            "uids": {n: str(v[0]) for n, v in uids.items()}, "secret": secret,
            "backend": backend, "op": op}  # fmt: skip
