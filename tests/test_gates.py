"""Tests for the gates.

The gates are the product, so the thing worth testing is that each one fails
for the reason it claims to and passes only when it should. A gate that never
fires is decoration; a gate that always fires is an opinion.
"""

from __future__ import annotations

from datetime import date

import pytest

from whocounts import codesets, fitness, icd
from whocounts.fitness import Verdict


# --------------------------------------------------------------------- G1
def test_g1_fails_at_the_floor():
    """Synthea's case: a chronic code recorded once and never restated."""
    g = fitness.gate_recurrence(n_condition_positive=15, n_with_reasserted_code=0)
    assert g.verdict is Verdict.FAIL
    assert "below floor" in g.measured


def test_g1_fails_at_the_ceiling():
    """The modern RIF case: the exporter stamps the code on nearly every claim.

    This is the regression that matters most. A one-sided check passed 99.6%
    and would have missed the most important finding in the project.
    """
    g = fitness.gate_recurrence(n_condition_positive=3239,
                                n_with_reasserted_code=3225)
    assert g.verdict is Verdict.FAIL
    assert "saturated" in g.measured


def test_g1_passes_inside_the_band():
    g = fitness.gate_recurrence(n_condition_positive=47709,
                                n_with_reasserted_code=13192)
    assert g.verdict is Verdict.PASS


# --------------------------------------------------------------------- G2
def test_g2_needs_error_in_both_directions():
    assert fitness.gate_misclassification(0, 5).verdict is Verdict.FAIL
    assert fitness.gate_misclassification(5, 0).verdict is Verdict.FAIL
    assert fitness.gate_misclassification(2738, 29329).verdict is Verdict.PASS


def test_g2_absent_reference_is_a_distinct_failure():
    """No reference is not 'zero disagreement' — sensitivity is undefined."""
    g = fitness.gate_no_reference("MBSF Base segment only")
    assert g.verdict is Verdict.FAIL
    assert "no reference standard" in g.measured


# --------------------------------------------------------------------- G3/G4
def test_g3_unknown_is_not_a_pass():
    """Silence from the publisher must not be read as reassurance."""
    g = fitness.gate_covariation(None, "")
    assert g.verdict is Verdict.UNKNOWN
    assert g.blocks_validity


def test_g4_circular_reference_fails():
    assert fitness.gate_independence(False, "CCW flag is a claims algorithm"
                                     ).verdict is Verdict.FAIL
    assert fitness.gate_independence(True, "chart review").verdict is Verdict.PASS


# --------------------------------------------------------------------- G5
def test_g5_unpinned_pattern_fails():
    g = fitness.gate_code_vintage(None, date(2026, 1, 1), date(2026, 6, 30),
                                  pattern_based=True)
    assert g.verdict is Verdict.FAIL
    assert "unpinned" in g.measured


def test_g5_passes_when_vintage_matches_period():
    g = fitness.gate_code_vintage(2026, date(2025, 10, 1), date(2026, 7, 28))
    assert g.verdict is Verdict.PASS


def test_g5_flags_a_window_straddling_october():
    """Any window over a year crosses a revision; one vintage cannot cover it."""
    g = fitness.gate_code_vintage(2026, date(2024, 1, 1), date(2025, 12, 31))
    assert g.verdict is Verdict.FAIL
    assert "revisions" in g.measured


def test_g5_stale_pin_fails():
    g = fitness.gate_code_vintage(2025, date(2025, 10, 1), date(2026, 3, 1))
    assert g.verdict is Verdict.FAIL


# --------------------------------------------------- report-level behaviour
def test_any_failure_suppresses_validity():
    r = fitness.FitnessReport("x", [
        fitness.gate_recurrence(100, 40),
        fitness.gate_misclassification(5, 5),
        fitness.gate_covariation(True, ""),
        fitness.gate_independence(True, ""),
        fitness.gate_code_vintage(2026, date(2025, 10, 1), date(2026, 1, 1)),
    ])
    assert r.can_report_validity
    r.gates.append(fitness.gate_no_reference("gone"))
    assert not r.can_report_validity


# ------------------------------------------------------------ code vintages
def test_e11a_exists_in_fy2026_and_not_fy2025():
    """The concrete drift this project is built on. Skips without the pins."""
    a, b = icd.resolve(2025), icd.resolve(2026)
    if a is None or b is None:
        pytest.skip("code sets not downloaded — run scripts/fetch_data.py")
    assert "E11A" in b.codes
    assert "E11A" not in a.codes


def test_prefix_pattern_silently_absorbs_the_new_code():
    """`E11%` gained a code without anyone editing the definition."""
    drift = icd.prefix_drift(("E11",), 2025, 2026)
    if drift is None:
        pytest.skip("code sets not downloaded")
    assert "E11A" in drift.added
    assert codesets.DIABETES_ICD10_T2_ONLY.matches("E11A")


def test_release_effective_window():
    rel = icd.resolve(2026)
    if rel is None:
        pytest.skip("code sets not downloaded")
    assert rel.effective_from == date(2025, 10, 1)
    assert rel.effective_to == date(2026, 9, 30)
    assert rel.covers(date(2026, 8, 1))
    assert not rel.covers(date(2025, 9, 30))
