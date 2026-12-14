"""CP9.7 Stage 4B (owner, 14 Dec 2026): the development-only two-league exception,
offline. The PostgreSQL publication path is covered in
``tests/backend/test_backend_cp97_stage4b_two_leagues.py``."""

from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

import diski9.backend.db as backend_db
from diski9 import cli
from diski9.backend.services import rounds as svc
from diski9.challenge.config import A3_432_V1, DEFAULT_CONFIG
from tests.test_challenge_a3 import A3_FP


def _report(leagues=2, fixtures=True, feasible=True, league_ok=False):
    return SimpleNamespace(
        eligible_leagues=leagues,
        checks={
            "min_eligible_fixtures": fixtures,
            "min_eligible_leagues": league_ok,
            "portfolio_feasible": feasible,
        },  # fmt: skip
    )


DEV = SimpleNamespace(is_development=True)
REAL = SimpleNamespace(is_development=False)


def test_off_unless_requested():
    assert svc._two_league_exception(DEV, "development", _report(), A3_432_V1, False) == (
        False,
        None,
    )


def test_applies_only_to_a_development_round_with_development_data():
    assert svc._two_league_exception(DEV, "development", _report(), A3_432_V1, True) == (
        True,
        None,
    )
    for r, src in ((REAL, "football-db"), (REAL, "development"), (DEV, "football-db")):
        ok, refusal = svc._two_league_exception(r, src, _report(), A3_432_V1, True)
        assert not ok and "only for development rounds" in refusal


def test_refused_in_production(monkeypatch):
    real = backend_db.BackendDatabaseSettings

    class Prod:
        def __init__(self, *a, **k):
            self._s = real(*a, **k)

        def __getattr__(self, name):
            return "production" if name == "environment" else getattr(self._s, name)

    monkeypatch.setattr(backend_db, "BackendDatabaseSettings", Prod)
    ok, refusal = svc._two_league_exception(DEV, "development", _report(), A3_432_V1, True)
    assert not ok and "production" in refusal


@pytest.mark.parametrize(
    "report",
    [_report(leagues=1), _report(fixtures=False), _report(feasible=False)],
    ids=["one-league", "too-few-fixtures", "infeasible"],
)
def test_only_the_league_check_is_waived_and_only_down_to_two(report):
    assert svc._two_league_exception(DEV, "development", report, A3_432_V1, True) == (False, None)


def test_not_recorded_when_the_ordinary_rule_is_met():
    rep = _report(leagues=3, league_ok=True)
    assert svc._two_league_exception(DEV, "development", rep, A3_432_V1, True) == (False, None)


def test_rules_and_fingerprint_unchanged():
    assert DEFAULT_CONFIG is A3_432_V1
    assert A3_432_V1.opening.min_eligible_leagues == 3
    assert A3_432_V1.opening.min_eligible_fixtures == 15
    assert A3_432_V1.fingerprint() == A3_FP
    assert svc.DEVELOPMENT_MIN_LEAGUES == 2
    assert "not met" in svc.DEVELOPMENT_TWO_LEAGUE_EXCEPTION


def test_publication_defaults_to_off_everywhere():
    assert inspect.signature(svc.publish_round).parameters[
        "development_two_leagues"
    ].default is False  # fmt: skip
    src = inspect.getsource(svc)
    # only publish_round passes the request on; readiness and editions never do
    assert src.count("development_two_leagues=development_two_leagues") == 1


def test_cli_option_is_explicit_and_only_on_dev_open():
    parser = cli.build_parser()
    args = parser.parse_args(["round", "dev-open", "--mirror-upcoming", "--fixtures", "0"])
    assert args.allow_two_leagues is False and args.existing_draft is False
    args = parser.parse_args(["round", "dev-open", "--allow-two-leagues", "--existing-draft",
                              "--code", "dev-x"])  # fmt: skip
    assert args.allow_two_leagues is True and args.existing_draft is True
    src = inspect.getsource(cli)
    assert src.count("development_two_leagues=") == 1  # passed by dev-open only
    assert "development_two_leagues=args.allow_two_leagues" in src
