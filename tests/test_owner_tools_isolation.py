"""CP9.4-C isolation and pure-comparison tests for ``diski9.owner_tools`` (no database).

* Import isolation: no API-Football client, ingestion, jobs, Dash/app, CLI or provider
  package; ``httpx`` only through the existing Supabase Auth backend dependency
  (``diski9.backend.auth.provider``), never imported by the owner tools themselves.
* ``football_tools`` keeps its backend-free boundary (it never imports owner tools).
* Source rules: read-only transactions only, no write statements or write helpers, no
  arbitrary SQL, no personality wording in model-facing text.
* The comparison is pure, keeps manual adjustments apart, reports baseline differences
  separately, never applies anything, and its decomposition sums exactly.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.backend.services import your_view as yv
from diski9.owner_tools import compare as C
from diski9.owner_tools.tools import owner_for_compare, view_dict

SRC = Path(__file__).resolve().parents[1] / "src" / "diski9"
PACKAGE = SRC / "owner_tools"
FORBIDDEN = (
    "requests",
    "dash",
    "flask",
    "openai",
    "livekit",
    "diski9.api_football.client",
    "diski9.api_football.errors",
    "diski9.api_football.ratelimit",
    "diski9.ingestion",
    "diski9.jobs",
    "diski9.app",
    "diski9.odds.collect",
    "diski9.odds.monitor",
    "diski9.odds.coverage",
    "diski9.workflow",
    "diski9.cli",
)


def _run(code: str) -> str:
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True, timeout=180)  # fmt: skip
    return out.stdout


def test_import_loads_no_provider_client_ingestion_or_app():
    code = (
        "import builtins, sys\n"
        "importers = set()\n"
        "real = builtins.__import__\n"
        "def hook(name, globals=None, locals=None, fromlist=(), level=0):\n"
        "    if name == 'httpx' or name.startswith('httpx.'):\n"
        "        who = (globals or {}).get('__name__', '?')\n"
        "        if not who.startswith('httpx'):\n"
        "            importers.add(who)\n"
        "    return real(name, globals, locals, fromlist, level)\n"
        "builtins.__import__ = hook\n"
        "import diski9.owner_tools\n"
        f"bad = sorted(m for m in sys.modules if m.startswith({FORBIDDEN!r}))\n"
        "print('BAD', bad)\n"
        "print('HTTPX', sorted(importers))\n"
    )
    out = _run(code)
    assert "BAD []" in out, out
    importers = eval(out.split("HTTPX", 1)[1].strip())  # a printed list literal
    assert importers == ["diski9.backend.auth.provider"], importers


def test_football_tools_stay_backend_free():
    out = _run("import sys, diski9.football_tools, diski9.football_tools.analytics\n"
               "print(sorted(m for m in sys.modules if m.startswith(('diski9.backend', "
               "'diski9.owner_tools', 'httpx'))))")  # fmt: skip
    assert out.strip() == "[]", out


def test_source_is_read_only_and_bounded():
    banned = ("transaction(", "begin()", "exec_driver_sql", "sa.text", "api_football",
              "ApiFootballClient", "api-sports", "save_your_view", "save_draft", "confirm_entry",
              "withdraw_entry", "reveal_market", "market_comparison", "publish_edition",
              "with_for_update", "FOR UPDATE")  # fmt: skip
    allowed_sqlalchemy = {"Connection", "Engine", "and_", "select"}
    for path in PACKAGE.glob("*.py"):
        source = path.read_text()
        tree = ast.parse(source)
        code_only = ast.unparse(_strip_docstrings(tree))
        for word in banned:
            assert word not in code_only, f"{path.name}: {word}"
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "sqlalchemy":
                names = {a.name for a in node.names}
                assert names <= allowed_sqlalchemy, (path.name, names - allowed_sqlalchemy)
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(FORBIDDEN), (path.name, node.module)
                assert "insert" not in node.module and node.module != "sqlalchemy.dialects"
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"insert", "update", "delete", "execute"}
                    and path.name != "adapters.py"):  # fmt: skip
                # only the adapters execute statements, and only select() ones
                assert node.func.attr == "update" and _is_dict_update(node), (path.name, node)


def _strip_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):  # fmt: skip
                node.body = node.body[1:] or [ast.Pass()]
    return tree


def _is_dict_update(node) -> bool:
    return isinstance(node.func.value, ast.Name) and node.func.value.id in ("values", "baseline")


def test_adapters_execute_only_selects():
    tree = ast.parse((PACKAGE / "adapters.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "execute":  # fmt: skip
            arg = node.args[0]
            root = arg
            while isinstance(root, ast.Call) and isinstance(root.func, ast.Attribute):
                root = root.func.value
            assert isinstance(root, ast.Call) and getattr(root.func, "id", None) == "select", \
                ast.unparse(arg)[:80]  # fmt: skip


def test_model_facing_text_is_personality_neutral():
    for path in PACKAGE.glob("*.py"):
        tree = _strip_docstrings(ast.parse(path.read_text()))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                low = node.value.lower()
                assert "jenkins" not in low and "lucy" not in low.replace("lucy.research", ""), \
                    (path.name, node.value)  # fmt: skip


# ------------------------------------------------------------------ pure comparison
def _owner(base=(1.40, 1.05), squad=-0.10, manual=0.05, ctx=0.0):
    st = yv.zero_state()
    st["cats"]["squad"]["home"], st["manual"]["home"], st["context"]["home"] = squad, manual, ctx
    stamp = yv.parse_stamp(f"1.1|7001|{base[0]:.2f}|{base[1]:.2f}")
    view = yv.YourView(7001, yv.ACTIVE, st, 3, None, f"1.1|7001|{base[0]:.2f}|{base[1]:.2f}",
                       "round", 11, yv.saved_goals(stamp, st), None, "round")  # fmt: skip
    return view


def _research(start=(Decimal("1.32"), Decimal("0.94")), squad=Decimal("-0.15"), state="A",
              stamp=None):  # fmt: skip
    """State A (default): identity unverified, no stamp (none is sealed). State B: the
    recorded fit stamp."""
    values = {"context": {"home": Decimal(0), "away": Decimal(0)},
              **{k: {"home": Decimal(0), "away": Decimal(0)} for k in yv.CATEGORY_KEYS}}  # fmt: skip
    values["squad"]["home"] = squad
    return {
        "state": state,
        "identity": "recorded" if state == "B" else "unverified",
        "stamp": stamp if state == "B" else None,
        "starting": {"home": start[0], "away": start[1]},
        "adjusted": {"home": start[0] + squad, "away": start[1]},
        "adjustments": C.research_adjustments(values),
    }


def test_owner_example_state_a():
    """The plan's worked example: edition 1.40/1.05, owner squad -0.10 (+ manual 0.05),
    research baseline 1.32/0.94 with squad -0.15."""
    owner = owner_for_compare(_owner())
    out = C.compare(research=_research(), owner=owner,
                    edition={"stamp": "1.1|7001|1.40|1.05", "starting": {"home": 1.40, "away": 1.05}})  # fmt: skip
    h, a = out["sides"]["home"], out["sides"]["away"]
    assert h["frozen_edition_start"] == Decimal("1.40") and h["owner_saved_goals"] == Decimal(
        "1.35"
    )
    assert h["research_adjusted"] == Decimal("1.17")
    assert h["baseline_drift"] == Decimal("-0.08") and a["baseline_drift"] == Decimal("-0.11")
    assert h["owner_baseline_vs_edition"] == Decimal("0.00")
    assert h["total_difference"] == Decimal("-0.18")
    assert h["decomposition"] == {
        "baseline_drift": Decimal("-0.08"),
        "edition_vs_owner_saved_baseline": Decimal("0.00"),
        "comparable_adjustments": Decimal("-0.05"),
        "owner_manual_adjustment": Decimal("-0.05"),
        "rounding_and_limits": Decimal("0.00"),
    }
    assert sum(a["decomposition"].values()) == a["total_difference"] == Decimal("-0.11")
    cat = out["categories"]["home"]
    assert cat["squad"] == {"owner": Decimal("-0.10"), "research": Decimal("-0.15"),
                            "difference": Decimal("-0.05")}  # fmt: skip
    assert cat["manual"] == {"owner": Decimal("0.05"), "research": None, "comparable": False}
    assert set(cat) == {*C.COMPARABLE, "manual"}
    assert out["baseline_matches_edition"] is None  # unverified, never a verified mismatch
    assert out["baseline_match_status"] == "unverified_numerically_different"
    assert out["starting_goals_equal"] is False and C.UNVERIFIED_NOTE in out["notes"]
    assert out["owner_baseline_matches_edition"] is True
    assert out["application_supported"] is False and out["reviewable"] is True
    assert C.APPLICATION_NOTE in out["notes"] and C.MANUAL_NOTE in out["notes"]
    assert C.OWNER_BASELINE_NOTE not in out["notes"] and out["market_anchored"] is False


def test_owner_baseline_differing_from_the_edition_is_reported_separately():
    owner = owner_for_compare(_owner(base=(1.30, 1.05)))
    out = C.compare(research=_research(), owner=owner,
                    edition={"stamp": "1.1|7001|1.40|1.05", "starting": {"home": 1.40, "away": 1.05}})  # fmt: skip
    h = out["sides"]["home"]
    assert h["owner_baseline_vs_edition"] == Decimal("-0.10")
    assert h["decomposition"]["edition_vs_owner_saved_baseline"] == Decimal("0.10")
    assert sum(h["decomposition"].values()) == h["total_difference"]
    assert C.OWNER_BASELINE_NOTE in out["notes"] and out["owner_baseline_matches_edition"] is False


def test_state_a_numerical_equality_is_never_a_verified_match():
    """Equal rounded starting goals (even with a same-looking edition stamp) leave State A
    identity unverified: no positive compatibility, no application."""
    out = C.compare(research=_research(start=(Decimal("1.40"), Decimal("1.05"))),
                    owner=None, edition={"stamp": "1.1|7001|1.40|1.05",
                                         "starting": {"home": 1.40, "away": 1.05}})  # fmt: skip
    assert out["baseline_matches_edition"] is None and out["application_supported"] is False
    assert out["baseline_match_status"] == "unverified_numerically_equal"
    assert out["starting_goals_equal"] is True
    assert out["sides"]["home"]["baseline_drift"] == Decimal("0.00")
    assert out["categories"] is None and out["sides"]["home"]["total_difference"] is None
    assert out["sides"]["home"]["decomposition"] is None and out["reviewable"] is True


def test_clipping_and_rounding_go_to_the_residual():
    owner = owner_for_compare(_owner(base=(9.90, 1.05), manual=0.40))  # clipped at 10.00
    out = C.compare(research=_research(start=(Decimal("9.80"), Decimal("1.05")),
                                       ), owner=owner, edition=None)  # fmt: skip
    h = out["sides"]["home"]
    assert h["owner_saved_goals"] == Decimal("10.00")
    assert h["decomposition"]["rounding_and_limits"] == Decimal("0.20")
    assert sum(h["decomposition"].values()) == h["total_difference"]
    assert set(h["decomposition"]) == {"baseline_difference", "comparable_adjustments",
                                       "owner_manual_adjustment", "rounding_and_limits"}  # fmt: skip


def test_market_implied_baselines_are_labelled_market_anchored():
    out = C.compare(research=_research(state="B", stamp="mi1.1:abc|7002|1.60|1.10"), owner=None,
                    edition={"stamp": "mi1.1:def|7002|1.55|1.10",
                             "starting": {"home": 1.55, "away": 1.10}})  # fmt: skip
    assert out["market_anchored"] is True and C.MARKET_ANCHORED_NOTE in out["notes"]
    assert out["baseline_matches_edition"] is False  # two recorded identities: verified
    assert out["baseline_match_status"] == "verified_mismatch"
    assert out["starting_goals_equal"] is False and C.UNVERIFIED_NOTE not in out["notes"]
    same = C.compare(research=_research(state="B", stamp="mi1.1:abc|7002|1.60|1.10"), owner=None,
                     edition={"stamp": "mi1.1:abc|7002|1.60|1.10",
                              "starting": {"home": 1.60, "away": 1.10}})  # fmt: skip
    assert same["baseline_matches_edition"] is True
    assert same["baseline_match_status"] == "verified_match"
    assert same["application_supported"] is False


ED = {"stamp": "1.1|7001|1.40|1.05", "starting": {"home": 1.40, "away": 1.05}}


@pytest.mark.parametrize(
    ("research", "edition", "expected"),
    [
        # missing edition baseline or stamp: identity unknown, no numerical claim
        (_research(), None, (None, "unknown", None)),
        (_research(), {"stamp": None, "starting": None}, (None, "unknown", None)),
        (_research(), {"stamp": "1.1|7001|1.40|1.05", "starting": None}, (None, "unknown", None)),
        (_research(state="B", stamp="mi1.1:a|7|1.0|1.0"), {"stamp": None, "starting": None},
         (None, "unknown", None)),
        # missing research starting goals: unknown, never "equal"
        ({**_research(), "starting": None}, ED, (None, "unknown", None)),
        # State A: unverified, equality and inequality distinguishable
        (_research(start=(Decimal("1.40"), Decimal("1.05"))), ED,
         (None, "unverified_numerically_equal", True)),
        (_research(), ED, (None, "unverified_numerically_different", False)),
        # a State A input that carries a stamp is still unverified (identity, not stamp)
        ({**_research(start=(Decimal("1.40"), Decimal("1.05"))), "stamp": ED["stamp"]}, ED,
         (None, "unverified_numerically_equal", True)),
    ],
)  # fmt: skip
def test_baseline_match_contract(research, edition, expected):
    assert C.baseline_match(research, edition) == expected
    match, status, _ = expected
    assert status in C.MATCH_STATUSES
    assert match is None or status.startswith("verified_")


def test_nullable_compatibility_is_never_presented_as_a_mismatch():
    out = C.compare(research=_research(), owner=None, edition=ED)
    assert out["baseline_matches_edition"] is None
    assert out["baseline_match_status"] != "verified_mismatch"
    assert out["application_supported"] is False and out["reviewable"] is True


def test_numerical_review_is_unchanged_by_the_identity_contract():
    """The same numbers whatever the identity: the side-by-side does not depend on it."""
    owner = owner_for_compare(_owner())
    a = C.compare(research=_research(), owner=owner, edition=ED)
    b = C.compare(research={**_research(), "identity": "recorded", "stamp": "x"}, owner=owner,
                  edition=ED)  # fmt: skip
    assert a["sides"] == b["sides"] and a["categories"] == b["categories"]


@pytest.mark.parametrize("status", [yv.INCOMPATIBLE, yv.NONE])
def test_unusable_views_never_enter_a_comparison(status):
    v = _owner()
    blank = yv.YourView(v.fixture_id, status, None, v.version, None, v.stored_context, "round",
                        11, None, "1.1|7001|1.50|1.05", "round")  # fmt: skip
    assert owner_for_compare(blank) is None
    d = view_dict(blank)
    assert d["adjustments"] is None and d["saved_goals"] is None and d["status"] == status


def test_preserved_view_stays_on_its_own_baseline():
    v = _owner()
    kept = yv.YourView(v.fixture_id, yv.PRESERVED, v.state, v.version, None, v.stored_context,
                       "round", 11, v.saved_goals, "1.1|7001|1.60|1.00", "round")  # fmt: skip
    o = owner_for_compare(kept)
    assert o["baseline"] == {"home": 1.40, "away": 1.05} and o["saved_goals"]["home"] == 1.35
    d = view_dict(kept)
    assert d["baseline_matches_current"] is False
    assert d["saved_goals"] == {"home": 1.35, "away": 1.05, "derived": True, "persisted": False}


# ------------------------------------------------------------------ CP9.5-A configuration
P11 = "d85a3cea30e6bc9d"


def _recorded_a(start=(Decimal("1.40"), Decimal("1.05")), params=P11):
    return {**_research(start=start), "identity": "recorded",
            "stamp": f"1.1|7001|{start[0]}|{start[1]}", "model_params_hash": params}  # fmt: skip


def test_recorded_stamp_match_without_edition_parameters_is_not_full_identity():
    out = C.compare(research=_recorded_a(), owner=None, edition=ED)  # editions record no hash
    assert out["baseline_matches_edition"] is True and out["identity_scope"] == "recorded_stamp"
    assert out["model_configuration_match"] is None
    assert out["model_configuration_status"] == "edition_parameters_not_recorded"
    assert C.CONFIGURATION_NOTE in out["notes"] and out["application_supported"] is False


def test_same_version_different_parameters_is_a_verified_mismatch():
    out = C.compare(research=_recorded_a(params="0123456789abcdef"), owner=None,
                    edition={**ED, "params_hash": P11})  # fmt: skip
    assert out["baseline_matches_edition"] is False  # equal stamps, different parameters
    assert out["baseline_match_status"] == "verified_mismatch"
    assert out["model_configuration_match"] is False
    assert out["model_configuration_status"] == "verified_different_parameters"
    assert out["starting_goals_equal"] is True


def test_same_version_same_parameters_is_full_configuration_identity():
    out = C.compare(research=_recorded_a(), owner=None, edition={**ED, "params_hash": P11})
    assert out["baseline_matches_edition"] is True
    assert out["model_configuration_match"] is True
    assert out["model_configuration_status"] == "verified_same_parameters"
    assert C.CONFIGURATION_NOTE not in out["notes"] and out["application_supported"] is False


def test_recorded_stamp_different_goals_is_a_verified_mismatch():
    out = C.compare(research=_recorded_a(start=(Decimal("1.32"), Decimal("0.94"))), owner=None,
                    edition=ED)  # fmt: skip
    assert out["baseline_matches_edition"] is False
    assert out["baseline_match_status"] == "verified_mismatch"
    assert out["starting_goals_equal"] is False


@pytest.mark.parametrize(
    ("research", "edition", "status"),
    [
        (_research(), ED, "research_parameters_not_recorded"),  # legacy State A run
        (_research(state="B", stamp="mi1.1:a|7|1.0|1.0"), ED, "not_applicable"),
        (_recorded_a(), None, "unknown"),
        (_recorded_a(), {"stamp": None, "starting": None}, "unknown"),
    ],
)  # fmt: skip
def test_configuration_status_without_two_recorded_hashes(research, edition, status):
    match, got = C.model_configuration(research, edition)
    assert match is None and got == status and got in C.CONFIGURATION_STATUSES


def test_legacy_state_a_stays_unverified_with_the_new_fields():
    out = C.compare(research=_research(start=(Decimal("1.40"), Decimal("1.05"))), owner=None,
                    edition=ED)  # fmt: skip
    assert out["baseline_matches_edition"] is None and out["identity_scope"] is None
    assert out["baseline_match_status"] == "unverified_numerically_equal"
    assert out["model_configuration_status"] == "research_parameters_not_recorded"


# ------------------------------------------------- application-level ownership (CP9.5-F2 refinement)
def test_research_summary_refuses_another_owners_run_even_if_the_repository_returns_it(monkeypatch):
    """Defence in depth beside PostgreSQL row-level security: with a controlled repository
    double that *does* return a run belonging to someone else (as if RLS were absent or
    misconfigured), the owner tool still refuses it. The same run owned by the principal
    is summarised (positive control), so the refusal comes from the ownership check."""
    import dataclasses
    import uuid

    import sqlalchemy as sa

    from diski9.backend.auth.permissions import Principal
    from diski9.football_tools.analytics import ExecutionContext
    from diski9.match_research.lifecycle import InMemoryRepository
    from diski9.owner_tools import tools as T
    from diski9.research_eval import structured_examples as X

    from .test_phase9_cp95f1 import _sealed

    raw, ctx, _ = X.case("A")
    svc, run = _sealed(raw, ctx)
    store: InMemoryRepository = svc.repo
    me = Principal(user_id=uuid.uuid4(), onboarded=True, features=frozenset({"lucy.research"}))
    seen = []

    class RepositoryDouble:  # returns any run asked for: no row-level filtering at all
        def __init__(self, engine, *, user_id, db_role):
            seen.append(user_id)

        def get(self, run_id):
            return store.get(run_id)

    monkeypatch.setattr(T, "PostgresResearchRepository", RepositoryDouble)
    tools = T.OwnerTools(sa.create_engine("sqlite://"), me,
                         context=ExecutionContext("conversation"))  # fmt: skip

    store._rows[run.id] = dataclasses.replace(store._rows[run.id], user_id=str(uuid.uuid4()))
    other = tools.research_summary(run.id)
    assert (other.status, other.reason, other.data) == ("not_found", "run_not_found", None)

    store._rows[run.id] = dataclasses.replace(store._rows[run.id], user_id=str(me.user_id))
    mine = tools.research_summary(run.id)
    assert mine.status == "ok" and mine.data["run_id"] == run.id
    assert seen and all(u == me.user_id for u in seen)  # the trusted principal, never a caller id

    # a record that no longer matches its seal is refused, never summarised
    store._rows[run.id].record["proposal"]["summary"] = "tampered"
    bad = tools.research_summary(run.id)
    assert (bad.status, bad.reason, bad.data) == ("refused", "not_verified", None)
