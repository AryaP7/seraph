# C9/FR28 — DEC-1 research implementation: the rank's own sampling variance.
"""The reference distribution is an estimate, and today that is not costed.

`standardise` maps an estimator variance through the density by the delta
method, `f_hat**2 * raw_variance`. That is uncertainty in the VALUE. The rank is
`F_hat(x) = (1/n) sum 1{X_s <= x}` computed from a finite, serially dependent
window, so `F_hat` is itself an estimate and carries its own variance:

    Var(rank) ~= f_hat**2 * Var(value)  +  sigma2_LR / n
                 \\__ present, None today __/  \\__ absent __/

For Hawkes and RMT `raw_variance` is None on every vintage, so the rank is
currently assimilated as though the reference distribution were known exactly.

`rank_sampling_variance` supplies the missing term. It is approved for RESEARCH
ONLY: nothing in the pipeline calls it, and `test_the_production_path_is_not_
wired_to_this_yet` pins that, so the day it is wired in is a deliberate change
with a failing test to acknowledge.

Why not `p(1-p)/n`: consecutive Hawkes fits share 495 of 500 input sessions,
and RMT's own statistic has lag-1 autocorrelation 0.9818. Measured, the
independence form understates the rank standard error by ~5.4x on the archived
Hawkes series and ~4.8x on RMT.
"""
import math
from pathlib import Path

import numpy as np
import pytest

from seraph.orchestration.standardize import (indicator_bandwidth,
                                              rank_sampling_variance)


# ----------------------------------------------- it generalises, not replaces

def test_independent_data_reproduces_the_binomial_form():
    """With no serial dependence the estimator must collapse to p(1-p)/n."""
    rng = np.random.default_rng(7)
    window = rng.normal(size=4000)
    median = float(np.median(window))

    got = rank_sampling_variance(median, window=window)

    assert got["p"] == pytest.approx(0.5, abs=0.02)
    # within sampling noise of the independence value, and certainly not
    # inflated by a large factor
    assert got["inflation"] == pytest.approx(1.0, abs=0.35), got
    assert got["n_effective"] > 0.4 * got["n"]


def test_a_persistent_series_inflates_the_variance_and_cuts_n_effective():
    """An AR(1) with phi=0.98 is the regime both live pillars are actually in."""
    rng = np.random.default_rng(11)
    n, phi = 3000, 0.98
    x = np.empty(n)
    x[0] = rng.normal()
    for i in range(1, n):
        x[i] = phi * x[i - 1] + rng.normal()
    median = float(np.median(x))

    got = rank_sampling_variance(median, window=x)

    assert got["inflation"] > 3.0, got
    assert got["n_effective"] < 0.1 * n, got
    assert got["variance"] > got["iid_variance"]


# --------------------------------------------------------- bandwidth choice

def test_the_bandwidth_is_taken_from_the_data_not_from_n():
    """The Newey-West rule of thumb gives 5 at n=473 against a true lag ~47."""
    rng = np.random.default_rng(3)
    independent = (rng.normal(size=2000) <= 0).astype(float)
    assert indicator_bandwidth(independent) <= 5

    # a slowly switching indicator must choose a much longer bandwidth
    slow = np.repeat([0.0, 1.0], 500)
    slow = np.tile(slow, 2)
    assert indicator_bandwidth(slow) > 50


def test_a_supplied_bandwidth_is_honoured_and_bounded():
    rng = np.random.default_rng(5)
    window = rng.normal(size=200)
    median = float(np.median(window))

    assert rank_sampling_variance(median, window=window, bandwidth=7)["bandwidth"] == 7
    # it cannot exceed n-1
    assert rank_sampling_variance(
        median, window=window, bandwidth=10_000)["bandwidth"] == 199


# ----------------------------------------------------- degenerate inputs

def test_an_empty_window_returns_no_variance_rather_than_zero():
    got = rank_sampling_variance(0.5, window=[])
    assert got["variance"] is None
    assert got["n"] == 0
    assert "no reference distribution" in got["note"]


def test_a_rank_at_the_boundary_is_flagged_not_fabricated():
    """A constant indicator has no autocovariance to estimate; say so."""
    window = np.linspace(0.0, 1.0, 100)

    above = rank_sampling_variance(99.0, window=window)
    assert above["p"] == 1.0
    assert above["variance"] == pytest.approx(0.0, abs=1e-12)
    assert "boundary" in above["note"]

    below = rank_sampling_variance(-99.0, window=window)
    assert below["p"] == 0.0
    assert "boundary" in below["note"]


def test_non_finite_window_entries_are_dropped():
    window = [1.0, 2.0, float("nan"), 3.0, float("inf"), 4.0]
    got = rank_sampling_variance(2.5, window=window)
    assert got["n"] == 4


# ------------------------------------------------- the production guard rail

def test_the_production_path_is_not_wired_to_this_yet():
    """DEC-1 is approved for research only; production uncertainty is unchanged.

    This fails the day the function is called from the pipeline, which is the
    point: wiring it in should be a deliberate act, not a drift.
    """
    root = Path(__file__).resolve().parents[1]
    hits = []
    for path in sorted(root.glob("seraph/**/*.py")) + sorted(root.glob("scripts/*.py")):
        if path.name == "standardize.py":
            continue
        if "rank_sampling_variance" in path.read_text(encoding="utf-8"):
            hits.append(str(path.relative_to(root)))
    assert hits == [], f"rank_sampling_variance is now called from {hits}"
