"""Statistical helpers for analyzing an A/B test.

Every function takes plain numbers or arrays so it can be tested on its own
and reused on any experiment, not only the Cookie Cats data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass
class ProportionTest:
    rate_a: float
    rate_b: float
    abs_diff: float  # rate_b - rate_a
    rel_diff: float  # (rate_b - rate_a) / rate_a
    ci_low: float  # CI for abs_diff
    ci_high: float
    z: float
    p_value: float


def srm_check(n_a: int, n_b: int, expected_share_a: float = 0.5) -> tuple[float, float]:
    """Sample ratio mismatch check with a chi-square goodness-of-fit test.

    Returns (chi2, p_value). A very small p-value means the traffic split
    differs from the design, so assignment or logging may be broken.
    """
    total = n_a + n_b
    expected = [total * expected_share_a, total * (1 - expected_share_a)]
    chi2, p = stats.chisquare([n_a, n_b], f_exp=expected)
    return float(chi2), float(p)


def two_proportion_test(
    success_a: int, n_a: int, success_b: int, n_b: int, alpha: float = 0.05
) -> ProportionTest:
    """Two-sided z-test for a difference in conversion rates.

    The test statistic uses the pooled rate under the null hypothesis, and the
    confidence interval uses the unpooled standard error.
    """
    p_a, p_b = success_a / n_a, success_b / n_b
    diff = p_b - p_a
    pooled = (success_a + success_b) / (n_a + n_b)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = diff / se_pooled
    p_value = 2 * stats.norm.sf(abs(z))
    se = np.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    return ProportionTest(
        rate_a=p_a,
        rate_b=p_b,
        abs_diff=diff,
        rel_diff=diff / p_a,
        ci_low=diff - z_crit * se,
        ci_high=diff + z_crit * se,
        z=float(z),
        p_value=float(p_value),
    )


def required_sample_size(
    baseline: float, mde_abs: float, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Users needed per group to detect an absolute lift of `mde_abs`."""
    p1, p2 = baseline, baseline + mde_abs
    z_a = stats.norm.ppf(1 - alpha / 2)
    z_b = stats.norm.ppf(power)
    p_bar = (p1 + p2) / 2
    num = (
        z_a * np.sqrt(2 * p_bar * (1 - p_bar))
        + z_b * np.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    ) ** 2
    return int(np.ceil(num / mde_abs**2))


def minimum_detectable_effect(
    baseline: float, n_per_group: int, alpha: float = 0.05, power: float = 0.8
) -> float:
    """Smallest absolute lift the test could reliably detect at this sample size."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * np.sqrt(2 * baseline * (1 - baseline) / n_per_group))


def bootstrap_diff(
    a: np.ndarray,
    b: np.ndarray,
    stat=np.mean,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 7,
) -> tuple[float, float, float, np.ndarray]:
    """Bootstrap CI for stat(b) - stat(a).

    Returns (point_estimate, ci_low, ci_high, bootstrap_samples).
    """
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a), np.asarray(b)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        sa = a[rng.integers(0, len(a), len(a))]
        sb = b[rng.integers(0, len(b), len(b))]
        diffs[i] = stat(sb) - stat(sa)
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return float(stat(b) - stat(a)), float(lo), float(hi), diffs


def prob_b_beats_a(
    success_a: int,
    n_a: int,
    success_b: int,
    n_b: int,
    draws: int = 200_000,
    seed: int = 7,
) -> float:
    """Bayesian probability that B's true rate exceeds A's, with Beta(1, 1) priors."""
    rng = np.random.default_rng(seed)
    pa = rng.beta(1 + success_a, 1 + n_a - success_a, draws)
    pb = rng.beta(1 + success_b, 1 + n_b - success_b, draws)
    return float((pb > pa).mean())


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, returned in the original order."""
    p = np.asarray(p_values, dtype=float)
    m = len(p)
    order = np.argsort(p)
    adjusted = np.empty(m)
    running_max = 0.0
    for rank, idx in enumerate(order):
        value = min(1.0, (m - rank) * p[idx])
        running_max = max(running_max, value)
        adjusted[idx] = running_max
    return adjusted.tolist()
