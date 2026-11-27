# C5/C2 — AMENDMENT-10: the native grid respects declared session structure.
"""Declared structure is not missing data; undeclared holes still block.

`NativeHistory.coverage()` refused any window containing a within-session
5-minute discontinuity, and `PooledStream` derived the estimator's segment
array and the 500-session counter from the same `new_sess`. Together those two
facts capped the Hawkes reference series at 21-22 fits: every window reaching
back past 2024-05-18 contained a declared Saturday disaster-recovery session or
a market-wide halt and was rejected whole.

AMENDMENT-10 separates three things that were conflated:

* a session the calendar declares irregular is not one of FR10's 500 regular
  sessions (Part A);
* a declared window open beyond the first is a session open, so the excitation
  resets there -- FR10's own words, applied to a re-open (Part B1);
* the estimator's segments are not the session count, so declaring a re-open
  cannot inflate the declared horizon (Part C).

Everything is opt-in behind `session_structure`, and these tests pin that the
default is unchanged as firmly as they pin the new behaviour.
"""
from datetime import datetime, time, timedelta

import numpy as np
import pytest

from seraph.market_calendar.sessions import (INTRADAY_HALTS, SessionCalendar,
                                             SPECIAL_SESSIONS)
from seraph.pillars.hawkes.basket_stream import PooledStream
from seraph.pillars.hawkes.runtime import _undeclared_gaps


def ist(stamp):
    return datetime.fromisoformat(f"{stamp}+05:30")


# --------------------------------------------------- Part C: the two arrays

def test_without_declared_opens_the_segment_array_is_the_session_array():
    """The default must be byte-identical, not merely equivalent."""
    bars = [ist("2026-10-20T09:20:00"), ist("2026-10-20T09:25:00"),
            ist("2026-10-21T09:20:00")]
    stream = PooledStream.build([("AAA", bars, [1.0, 2.0, 3.0])],
                                requested=["AAA"], min_symbol_bars=1)
    assert stream.new_segment is stream.new_sess
    assert stream.n_sessions == 2


def test_a_declared_reopen_adds_a_segment_but_not_a_session():
    """Part B1 and Part C in one assertion: the horizon cannot inflate."""
    bars = [ist("2020-03-13T09:20:00"), ist("2020-03-13T09:25:00"),
            ist("2020-03-13T10:20:00"), ist("2020-03-13T10:25:00")]
    closes = [1.0, 2.0, 3.0, 4.0]

    plain = PooledStream.build([("AAA", bars, closes)], requested=["AAA"],
                               min_symbol_bars=1)
    declared = PooledStream.build([("AAA", bars, closes)], requested=["AAA"],
                                  min_symbol_bars=1,
                                  segment_opens={bars[0].date(): (time(10, 20),)})

    assert plain.n_sessions == declared.n_sessions == 1, "one date, one session"
    assert int(plain.new_segment.sum()) == 1
    assert int(declared.new_segment.sum()) == 2, "the re-open is a segment"
    assert np.array_equal(plain.new_sess, declared.new_sess), (
        "the session counter must not move")


def test_the_window_manifest_counts_sessions_not_segments():
    bars = [ist("2020-03-13T09:20:00"), ist("2020-03-13T09:25:00"),
            ist("2020-03-13T10:20:00"), ist("2020-03-13T10:25:00")]
    stream = PooledStream.build([("AAA", bars, [1.0, 2.0, 3.0, 4.0])],
                                requested=["AAA"], min_symbol_bars=1,
                                segment_opens={bars[0].date(): (time(10, 20),)})
    inputs, manifest = stream.window(
        0, 3, segments=[(0, 3, ("AAA",))], policy="fixed_at_fit_cutoff",
        declared=("AAA",), basket_id="x", basket_basis="point_in_time",
        rebalance_date="2020-01-01")

    assert manifest.n_sessions == 1, "FR10's horizon counts sessions"
    assert int(np.asarray(inputs["session_starts"]).sum()) == 2, (
        "the estimator receives the segments")


# ------------------------------------------ Part B1: declared vs undeclared

def test_a_declared_reopen_is_not_a_gap():
    times = [ist("2020-03-13T09:20:00"), ist("2020-03-13T09:25:00"),
             ist("2020-03-13T10:20:00")]
    assert _undeclared_gaps(times) == 1, "undeclared, it is a gap"
    assert _undeclared_gaps(times, {times[0].date(): (time(10, 20),)}) == 0


def test_an_undeclared_hole_still_blocks():
    """The protection must survive: an unexplained discontinuity is a gap."""
    times = [ist("2022-03-07T09:20:00"), ist("2022-03-07T09:25:00"),
             ist("2022-03-07T09:35:00")]
    # a declaration for a DIFFERENT time does not excuse this hole
    assert _undeclared_gaps(times, {times[0].date(): (time(11, 30),)}) == 1


def test_an_overnight_boundary_is_never_a_gap():
    times = [ist("2026-10-20T15:30:00"), ist("2026-10-21T09:20:00")]
    assert _undeclared_gaps(times) == 0


# ----------------------------------------------- the registry declarations

def test_every_declared_halt_has_more_than_one_window():
    assert INTRADAY_HALTS, "the halts registry must not be empty"
    for halt in INTRADAY_HALTS:
        assert len(halt.windows) > 1, f"{halt.date} is declared as halted"
        assert halt.kind == "halted"
        assert halt.evidence, f"{halt.date} needs stated evidence"


def test_halt_days_are_not_special_sessions():
    """Their hours are the regular hours, so the decision clock must not move."""
    calendar = SessionCalendar()
    for halt in INTRADAY_HALTS:
        assert not calendar.is_special(halt.date), (
            f"{halt.date} must not change close_timestamp")
        assert calendar.close_timestamp(halt.date).endswith("15:30:00+05:30")


def test_the_declared_irregular_sessions_do_not_touch_the_replay_range():
    """Provenance: no registered decision or fit can move.

    The replay stream spans 2025-10-14..2026-10-23. Every session declared by
    AMENDMENT-10 predates it, which is why registering them cannot alter a
    stored artefact.
    """
    declared = {s.date for s in SPECIAL_SESSIONS} | {h.date for h in INTRADAY_HALTS}
    inside = {d for d in declared if "2025-10-14" <= d <= "2026-10-23"}
    assert inside == {"2025-10-21"}, (
        "only the pre-existing 2025-10-21 Muhurat entry falls in the replay "
        f"range; found {sorted(inside)}")


def test_muhurat_windows_are_evening_or_afternoon_not_regular():
    calendar = SessionCalendar()
    for session in SPECIAL_SESSIONS:
        if session.kind != "muhurat":
            continue
        assert len(session.windows) == 1
        opened = session.windows[0][0]
        assert opened > "12:00:00", (
            f"{session.date} is declared muhurat but opens at {opened}")
        assert calendar.is_special(session.date)
