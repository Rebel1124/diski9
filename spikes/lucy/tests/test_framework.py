import pytest

from lucy_spike import framework as f

BASE = {"home": 1.52, "away": 1.08}


def zeros():
    return {k: {"home": 0.0, "away": 0.0} for k in f.RESEARCH_KEYS}


def test_five_categories_ten_values_no_section_d():
    assert f.RESEARCH_KEYS == ("context", "squad", "fitness", "tactics", "conditions")
    assert "manual" not in f.RESEARCH_KEYS
    assert f.LIMITS["context"] == 1.0 and all(f.LIMITS[k] == 2.0 for k in f.RESEARCH_KEYS[1:])


def test_valid_proposal_breakdown():
    a = zeros()
    a["squad"]["home"] = -0.15
    a["context"]["away"] = 0.05
    bd = f.validate_adjustments(a, BASE)
    assert bd["home"] == {"base": 1.52, "adjustment": -0.15, "final": 1.37}
    assert bd["away"]["final"] == 1.13 and bd["unadjusted"] is False


@pytest.mark.parametrize(
    "key,side,val,msg",
    [
        ("context", "home", 1.05, "exceeds"),
        ("squad", "away", -2.05, "exceeds"),
        ("tactics", "home", 0.07, "multiple of 0.05"),
        ("fitness", "away", "0.1", "not a number"),
    ],
)
def test_invalid_values_refused(key, side, val, msg):
    a = zeros()
    a[key][side] = val
    with pytest.raises(f.ProposalError, match=msg):
        f.validate_adjustments(a, BASE)


def test_section_d_refused_and_exact_keys():
    a = zeros()
    a["manual"] = {"home": 0.0, "away": 0.0}
    with pytest.raises(f.ProposalError, match="Section D"):
        f.validate_adjustments(a, BASE)
    b = zeros()
    del b["conditions"]
    with pytest.raises(f.ProposalError, match="expected exactly"):
        f.validate_adjustments(b, BASE)


def test_final_goals_outside_range_refused():
    a = zeros()
    for k in f.RESEARCH_KEYS:
        a[k]["away"] = -f.LIMITS[k]
    with pytest.raises(f.ProposalError, match="outside"):
        f.validate_adjustments(a, BASE)


def test_offsetting_adjustments_count_as_unadjusted():  # P9-D4-R1
    a = zeros()
    a["squad"]["home"], a["tactics"]["home"] = 0.30, -0.30
    assert f.validate_adjustments(a, BASE)["unadjusted"] is True


def test_methodology_generated_from_constants():
    t = f.methodology_text()
    for _, label, factors in f.CATEGORIES:
        assert label in t and all(x in t for x in factors)
    assert "Match Context" in t and "0.05" in t and "Section D" in t
