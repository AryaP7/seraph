# C5 — the 5-minute lattice, its genuine discontinuities, and the reset mechanism.
"""What blocks a historical Hawkes window, and what an interior gap means.

A deep dated walk over the re-seeded corpus produced **zero** fits in fifty
minutes. The cause is not member coverage but `grid_gaps`:

    grid_gaps = sum(a.date() == b.date() and b - a != 5min
                    for a, b in zip(times, times[1:]))
    if coverage['incomplete_members'] or coverage['grid_gaps']:
        return dict(fitted=False, reason='Incomplete common native-bar coverage')

One interior hole anywhere in a ~37,000-bin window rejects the whole window,
and a probe found a candidate (2026-03-31) with **zero** incomplete members
refused on `grid_gaps = 1` alone.

Refusing is scientifically right — FR10 fits a discrete-time process on a
5-minute lattice, so fitting across a hole would treat non-adjacent bins as
adjacent. These tests pin the three facts a remedy depends on, none of which
require the remedy to be implemented:

1. the reset mechanism FR10 already specifies exists and works on an arbitrary
   marked boundary, not only at a date change;
2. marking a boundary does **not** disturb the provenance hashes, so the
   change would be auditable and stored manifests stay verifiable;
3. the session counter and the estimator's segment array are currently the
   **same array**, which is the hazard any implementation must avoid — marking
   gap boundaries there would silently inflate the declared 500-session
   horizon.

They are written as characterisation tests: they describe today's behaviour so
a future change to it is visible rather than silent.
"""
import numpy as np
import pytest

from seraph.pillars.hawkes.basket_stream import event_hash_of
from seraph.pillars.hawkes.engine import excitation_path


# ---------------------------------------------------- 1. the reset mechanism

def test_excitation_resets_wherever_a_boundary_is_marked():
    """FR10: "the intensity reset to the time-of-day baseline at each session
    open". The mechanism keys on the mask, not on the calendar date, so a
    post-halt re-open can be marked without touching the estimator."""
    counts = np.array([5.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    profile = np.ones(1)
    slots = np.zeros(6, dtype=int)
    mu, alpha, phi = 1.0, 0.5, 0.8

    none = excitation_path(counts, np.zeros(6, dtype=bool), mu, alpha, phi,
                           profile, slots)
    # a boundary at index 3 must erase the excitation accumulated before it
    marked = np.zeros(6, dtype=bool)
    marked[3] = True
    reset = excitation_path(counts, marked, mu, alpha, phi, profile, slots)

    assert none[1] > mu, "the burst must excite the next bin at all"
    assert none[3] > mu, "without a boundary the excitation survives to bin 3"
    assert reset[3] == pytest.approx(mu), "with a boundary it is back to baseline"
    # bins before the boundary are untouched
    assert reset[:3] == pytest.approx(none[:3])


def test_a_marked_boundary_lowers_intensity_it_does_not_raise_it():
    """The reset is to `mu*ToD(t)`, never to the unconditional mean, so it
    cannot manufacture an opening spike (AMENDMENT-03 section 4)."""
    counts = np.r_[np.full(10, 3.0), np.zeros(10)]
    profile = np.ones(1)
    slots = np.zeros(20, dtype=int)
    marked = np.zeros(20, dtype=bool)
    marked[10] = True

    without = excitation_path(counts, np.zeros(20, dtype=bool), 1.0, 0.5, 0.8,
                              profile, slots)
    with_boundary = excitation_path(counts, marked, 1.0, 0.5, 0.8, profile, slots)

    assert np.all(with_boundary <= without + 1e-12)
    assert with_boundary[10] == pytest.approx(1.0)


# ------------------------------------------- 2. provenance is not disturbed

def test_the_event_hash_ignores_session_segmentation():
    """`event_hash_of` hashes the count vectors only. So re-segmenting a window
    cannot invalidate a stored manifest: the inputs are the same inputs."""
    rng = np.random.default_rng(0)
    neg = rng.integers(0, 4, size=400)
    pos = rng.integers(0, 4, size=400)
    active = np.full(400, 95)

    before = event_hash_of(neg, pos, active)
    # segmentation is not an argument to the hash at all
    assert event_hash_of(neg, pos, active) == before
    # whereas DROPPING bars does change it, which is why exclusion and
    # boundary treatment are not interchangeable for audit purposes
    assert event_hash_of(neg[:-75], pos[:-75], active[:-75]) != before


# -------------------------------- 3. the counter/segment conflation hazard

def test_session_count_and_segment_starts_are_currently_one_array():
    """The hazard. `PooledStream` derives both from `new_sess`:

        self.new_sess = np.r_[True, self.day[1:] != self.day[:-1]]
        ...
        n_sessions = int(self.new_sess[lo:hi + 1].sum())

    so marking a gap boundary in `new_sess` would add a "session" and inflate
    the FR10 500-session horizon. Any implementation must keep a separate
    segment array. This test fails the day that separation lands, which is the
    intended signal to update it.
    """
    import inspect

    from seraph.pillars.hawkes import basket_stream

    src = inspect.getsource(basket_stream)
    assert "self.new_sess = (np.r_[True, self.day[1:] != self.day[:-1]]" in src, (
        "new_sess is no longer derived from date changes alone; re-check "
        "whether n_sessions still counts sessions")
    assert "n_sessions=int(self.new_sess[lo:hi + 1].sum())" in src, (
        "n_sessions is no longer derived from new_sess — if a separate segment "
        "array now feeds the estimator, this characterisation test should be "
        "replaced by an assertion that n_sessions == window_sessions")


# ----------------------------------------- the gap definition itself, pinned

def _grid_gaps(times):
    from datetime import timedelta
    return sum(a.date() == b.date() and b - a != timedelta(minutes=5)
               for a, b in zip(times, times[1:]))


def test_only_within_session_holes_count_as_grid_gaps():
    """An overnight boundary is not a gap; a hole inside one session is."""
    from datetime import datetime, timedelta

    def ist(s):
        return datetime.fromisoformat(f"{s}+05:30")

    overnight = [ist("2026-10-20T15:25:00"), ist("2026-10-20T15:30:00"),
                 ist("2026-10-21T09:20:00"), ist("2026-10-21T09:25:00")]
    assert _grid_gaps(overnight) == 0, "a date change must not count"

    interior = [ist("2026-10-20T09:20:00"), ist("2026-10-20T09:25:00"),
                ist("2026-10-20T09:35:00")]          # 09:30 missing
    assert _grid_gaps(interior) == 1

    halt = [ist("2020-03-13T09:20:00"), ist("2020-03-13T10:20:00")]
    assert _grid_gaps(halt) == 1, (
        "the 2020-03-13 circuit-breaker hour is one interior discontinuity")
