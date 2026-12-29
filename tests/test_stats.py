import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from abtest import (  # noqa: E402
    bootstrap_diff,
    holm_adjust,
    minimum_detectable_effect,
    prob_b_beats_a,
    required_sample_size,
    srm_check,
    two_proportion_test,
)


def test_srm_balanced_split_passes():
    _, p = srm_check(5000, 5000)
    assert p == pytest.approx(1.0)


def test_srm_flags_large_imbalance():
    _, p = srm_check(5000, 5500)
    assert p < 0.001


def test_two_proportion_matches_textbook_chi_square():
    # A 2x2 chi-square without continuity correction equals z squared.
    r = two_proportion_test(200, 1000, 240, 1000)
    table = np.array([[200, 800], [240, 760]])
    chi2, p, _, _ = stats.chi2_contingency(table, correction=False)
    assert r.z**2 == pytest.approx(chi2, rel=1e-9)
    assert r.p_value == pytest.approx(p, rel=1e-9)
    assert r.abs_diff == pytest.approx(0.04)
    assert r.ci_low < r.abs_diff < r.ci_high


def test_no_difference_gives_high_p_value():
    r = two_proportion_test(300, 1000, 300, 1000)
    assert r.abs_diff == 0
    assert r.p_value == pytest.approx(1.0)


def test_sample_size_and_mde_are_consistent():
    n = required_sample_size(0.19, 0.01)
    mde = minimum_detectable_effect(0.19, n)
    assert mde == pytest.approx(0.01, rel=0.05)


def test_sample_size_shrinks_for_bigger_effects():
    assert required_sample_size(0.2, 0.05) < required_sample_size(0.2, 0.01)


def test_bootstrap_ci_contains_true_difference():
    rng = np.random.default_rng(0)
    a = rng.binomial(1, 0.20, 20_000)
    b = rng.binomial(1, 0.22, 20_000)
    est, lo, hi, samples = bootstrap_diff(a, b, n_boot=500)
    assert lo < 0.02 < hi
    assert lo < est < hi
    assert len(samples) == 500


def test_prob_b_beats_a_direction():
    assert prob_b_beats_a(100, 1000, 200, 1000) > 0.99
    assert prob_b_beats_a(200, 1000, 100, 1000) < 0.01


def test_holm_matches_hand_calculation():
    # p = [0.01, 0.04, 0.03] -> sorted 0.01*3, 0.03*2, max(0.04*1, 0.06)
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_holm_never_exceeds_one():
    assert max(holm_adjust([0.5, 0.6, 0.9])) <= 1.0
