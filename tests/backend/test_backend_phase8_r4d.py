"""Phase 8 R4-D on real PostgreSQL (record §15.37): the Credit Recovery Probability
tracker in the portfolio sidebar shows the Portfolio Analyser's own P(100+ credits back)
for the selected basis (Market by default, Diski 9, Your View); a neutral state until the
portfolio is complete and valid, and when the Diski 9 estimate is unavailable; it follows
a rolling round's latest edition. Reconciled exactly with the Analyser and with an
independent enumeration of every outcome."""

from __future__ import annotations

import dataclasses
import itertools
import math
import re
from decimal import Decimal

import pytest
from rolling_helpers import bump, keys_excluding, publish_rolling
from svc_helpers import principal
from test_backend_phase8_r4c import _edition, _keys, _service

from diski9.app.challenge import components as c
from diski9.app.challenge import pages, rolling_ui
from diski9.challenge import analysis as pa
from diski9.challenge.structured import Precision, _payout


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _tracker(service, snap, keys, source, personal=None) -> str:
    return str(pages.tracker_view(service, snap, keys, False, {"source": source}, personal, {}))


def _gauge(text: str) -> tuple[str | None, str | None]:
    """(displayed value, ring fill) of the recovery gauge in a rendered tracker."""
    i = text.index("ch-recovery") if "ch-recovery" in text else None
    assert i is not None, "tracker without the recovery gauge"
    value = re.search(r"children='([^']*)', className='ch-rec-value'", text)
    fill = re.search(r"style=\{'--p': '([0-9.]+%)'\}", text)
    return (value.group(1) if value else None), (fill.group(1) if fill else None)


def _analyser(service, snap, keys, source, personal=None) -> str:
    return str(pages.analysis_panel(service, snap, keys, {"source": source}, personal))


def _brute_force(port, prob) -> float:
    """P(gross >= 100) by enumerating all 2^9 prediction outcomes, independently of the
    engine's bucket states: each bucket pays when all its legs are correct, the
    nine-fold when all nine are; the same stakes, odds and payout rounding."""
    cfg = port.config
    legs = [(j, o) for j, b in enumerate(port.buckets) for o in b]
    total = 0.0
    for wins in itertools.product((0, 1), repeat=len(legs)):
        p = math.prod(prob(o) if w else 1 - prob(o) for (_, o), w in zip(legs, wins, strict=True))
        gross = Decimal(0)
        for j, b in enumerate(port.buckets):
            if all(w for (k, _), w in zip(legs, wins, strict=True) if k == j):
                odds = math.prod((o.reference_odds for o in b), start=Decimal(1))
                gross += _payout(cfg.stakes[j], odds, Precision.SETTLEMENT)
        if all(wins):
            odds9 = math.prod((o.reference_odds for _, o in legs), start=Decimal(1))
            gross += _payout(cfg.nine_fold_credits, odds9, Precision.SETTLEMENT)
        if gross >= cfg.recovery_target:
            total += p
    return total


def test_tracker_reconciles_exactly_with_the_analyser(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4901)
    service = _service(engine, view.id)
    keys = _keys(keys_excluding(snap))
    port = service.portfolio(snap, keys)
    assert port is not None and port.config.recovery_target == Decimal("100.00")
    # Your View: one adjusted match (its probabilities moved), the rest fall back
    first = port.selections[0]
    personal = {o.key: min(0.95, o.market_probability + 0.1) for o in snap.outcomes
                if o.fixture_id == first.fixture_id}  # fmt: skip
    seen = {}
    for source, pers in (("market", None), ("model", None), ("personal", personal)):
        value, fill = _gauge(_tracker(service, snap, keys, source, pers))
        implied = pages.implied_for(snap, port.selections) if source == "personal" else None
        prob = pa.probability_for(source, pers, implied)
        ev = pa.evaluate_with(port, prob)  # the Analyser's calculation
        assert value == c.pct(ev.p_recover, 1), (source, value)
        assert fill == f"{ev.p_recover * 100:.2f}%", (source, fill)
        # the Analyser shows the same figure for the same basis
        assert c.pct(ev.p_recover, 1) in _analyser(service, snap, keys, source, pers)
        # and an independent enumeration of every outcome agrees to machine precision
        assert ev.p_recover == pytest.approx(_brute_force(port, prob), abs=1e-12)
        seen[source] = ev.p_recover
    assert seen["market"] != seen["personal"]  # the basis changes the figure
    # Market is the default basis
    assert _gauge(str(pages.tracker_view(service, snap, keys, False, None, None, {})))[0] == \
        c.pct(seen["market"], 1)  # fmt: skip


def test_neutral_until_complete_and_valid(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4902)
    service = _service(engine, view.id)
    keys = _keys(keys_excluding(snap))
    for partial in ([], keys[:1], keys[:8]):
        text = _tracker(service, snap, partial, "market")
        value, fill = _gauge(text)
        assert value == "—" and fill is None and "is-pending" in text, len(partial)
        assert "0.0%" not in text.split("ch-recovery", 1)[1].split("ch-trk-msg", 1)[0]
        assert c.RECOVERY_PENDING in text
    # nine picks that do not form a valid 4/3/2 portfolio (five Foundation): still neutral
    cfg = snap.config
    found, chal = cfg.bucket_codes[0], cfg.bucket_codes[2]

    def bucket(k):
        return cfg.classify(snap.outcome(_key(k)).market_probability)

    used = {_key(k)[0] for k in keys}
    extra = next(o for o in snap.outcomes if o.fixture_id not in used
                 and cfg.classify(o.market_probability) == found)  # fmt: skip
    drop = next(k for k in keys if bucket(k) == chal)
    invalid = [k for k in keys if k != drop] + [
        f"{extra.fixture_id}|{extra.market}|{extra.outcome}"
    ]
    assert len(invalid) == 9 and service.portfolio(snap, invalid) is None
    value, fill = _gauge(_tracker(service, snap, invalid, "market"))
    assert value == "—" and fill is None


def _key(k: str) -> tuple:
    fid, market, outcome = k.split("|")
    return int(fid), market, outcome


def test_unavailable_diski9_estimate_follows_the_analyser(engine, op):
    def no_model(snap):  # one fixture without an independent Diski 9 prediction
        gone = snap.fixtures[0].fixture_id
        return dataclasses.replace(snap, outcomes=tuple(
            dataclasses.replace(o, model_probability=None) if o.fixture_id == gone else o
            for o in snap.outcomes))  # fmt: skip

    view, snap, _ = publish_rolling(engine, op, seed=4903, transform=no_model)
    service = _service(engine, view.id)
    keys = _keys(keys_excluding(snap))
    port = service.portfolio(snap, keys)
    assert port is not None
    if pa.missing_models(port.selections) == 0:
        pytest.skip("the chosen portfolio avoided the fixture without a model")
    text = _tracker(service, snap, keys, "model")
    value, fill = _gauge(text)
    assert value == "—" and fill is None and "Diski 9 estimate unavailable" in text
    analyser = _analyser(service, snap, keys, "model")
    assert "ch-unavail" in analyser and "Choose Market or Your View" in analyser
    # Market and Your View still give the figure
    assert _gauge(_tracker(service, snap, keys, "market"))[0] != "—"
    assert _gauge(_tracker(service, snap, keys, "personal", {}))[0] != "—"


def test_tracker_follows_the_latest_rolling_edition(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4904)
    service = _service(engine, view.id)
    keys = _keys(keys_excluding(snap))
    before = _gauge(_tracker(service, snap, keys, "market"))[0]
    o = snap.outcome(_key(keys[0]))
    cfg = snap.config
    p2 = bump(o.market_probability, 0.01)
    assert cfg.classify(p2) == cfg.classify(o.market_probability)
    _edition(engine, view, snap, changes={o.key: p2})
    service.backend.refresh()
    latest = rolling_ui.context(service).snap
    after = _gauge(_tracker(service, latest, keys, "market"))[0]
    port = service.portfolio(latest, keys)
    assert after == c.pct(pa.evaluate_with(port, pa.market_probability).p_recover, 1)
    assert after != before or latest.outcome(o.key).reference_odds != o.reference_odds
    assert after in _analyser(service, latest, keys, "market")
