"""Constructed numerical cases for each branch of the rule set (no patient data)."""
import numpy as np
import pytest

from sc_itwp import Cfg, classify, classify_detail
from sc_itwp.limb import modal_level

NORM = {"DorsiPlanFlex": np.column_stack((np.zeros(101), np.ones(101))),
        "DorsiPlanFlexMoment": np.column_stack((np.zeros(101), np.ones(101)))}
SLS = (10, 50)


def test_first_rocker_branch():
    angle, moment = np.zeros(101), np.zeros(101)
    moment[5] = -0.05
    assert classify(angle, moment, NORM, 60, SLS) == "1"
    angle[:30] = -3
    assert classify(angle, moment, NORM, 60, SLS) == "2a"


def test_first_rocker_needs_heel_contact_and_loading_moment():
    angle, moment = np.zeros(101), np.zeros(101)
    moment[5] = -0.05
    angle[0] = -13.0
    assert classify_detail(angle, moment, NORM, 60, SLS)["first_rocker"]
    angle[0] = -13.01
    assert not classify_detail(angle, moment, NORM, 60, SLS)["first_rocker"]
    angle[0], moment[5] = 0.0, -0.04
    assert not classify_detail(angle, moment, NORM, 60, SLS)["first_rocker"]
    moment[5], moment[11] = 0.0, -0.5           # outside 0-10%: does not count
    assert not classify_detail(angle, moment, NORM, 60, SLS)["first_rocker"]


def test_no_first_rocker_branch():
    angle, moment = np.zeros(101), np.zeros(101)
    assert classify(angle, moment, NORM, 60, SLS) == "2b"
    angle[:30] = -3
    assert classify(angle, moment, NORM, 60, SLS) == "3"


@pytest.mark.parametrize("early,late,expected", [(0.5, 1.0, "4a"), (1.0, 0.5, "4b"), (1.0, 1.0, "4b")])
def test_double_bump_peak_order(early, late, expected):
    angle, moment = np.full(101, -20.0), np.zeros(101)
    moment[15], moment[40] = early, late
    assert classify(angle, moment, NORM, 60, SLS) == expected


def test_single_early_peak_with_pf_bias_is_4b():
    angle, moment = np.full(101, -20.0), np.zeros(101)
    moment[15] = 0.8
    assert classify(angle, moment, NORM, 60, SLS) == "4b"
    assert classify(angle, moment, NORM, 60, SLS, Cfg(dbl_single_early_is_4b=False)) == "3"


def test_pf_bias_needs_plantarflexed_stance_and_swing():
    angle, moment = np.full(101, -20.0), np.zeros(101)
    moment[15], moment[40] = 0.5, 1.0
    angle[60:] = 1.0                              # mean swing not below zero
    d = classify_detail(angle, moment, NORM, 60, SLS)
    assert not d["pf_bias"] and d["level"] == "3"


def test_swing_gate_is_strict():
    angle, moment = np.zeros(101), np.zeros(101)
    moment[5] = -0.05
    angle[60:] = -15
    assert classify(angle, moment, NORM, 60, SLS) == "1"
    angle[60:] = -15.01
    assert classify(angle, moment, NORM, 60, SLS) == "2a"


def test_inverted_second_rocker_uses_single_limb_support():
    angle, moment = np.zeros(101), np.zeros(101)
    moment[5] = -0.05
    angle[10:51] = np.linspace(0, -0.9, 41)       # slope -0.0225 deg/% : not inverted
    assert not classify_detail(angle, moment, NORM, 60, SLS)["sub_c"]
    angle[10:51] = np.linspace(0, -0.9, 41) * 6   # slope -0.135 deg/%: inverted
    d = classify_detail(angle, moment, NORM, 60, SLS)
    assert d["sub_c"] and d["level"] == "2a"
    assert not classify_detail(angle, moment, NORM, 60, None)["sub_c"]


def test_invalid_window_raises():
    with pytest.raises(ValueError, match="Unsupported Sub-C window"):
        classify(np.zeros(101), np.zeros(101), NORM, 60, SLS, Cfg(subc_window="invalid"))


def test_modal_level_ties_go_to_more_severe():
    assert modal_level(["3", "3", "4b"]) == ("3", False)
    assert modal_level(["2b", "3"]) == ("3", True)
    assert modal_level(["1", "2a", "", "x"]) == ("2a", True)
    assert modal_level([]) == (None, False)
