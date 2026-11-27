# C2/C8 — the Hawkes absence KIND is read from the store, never asserted.
"""`structural` means the score cannot exist. It did not mean that here.

`scripts/run_daily.py` declared `absence='structural'` for Hawkes on every
session, with the stated reason "No fresh Hawkes estimate is supplied by this
daily job". That is a fact about the job, not about whether a Hawkes score can
exist — and AGENTS.md §5 defines `structural` as "cannot exist for this
period". A structural absence clears the D2 mask bit unconditionally, before
D4 is consulted, so the pillar was dropped from the composite on nearly every
session while the native producer was registering real fits.

This is audit finding **A02** in a second code path. DR-01 §4, adopted and
implemented, already states it: "Guessing `structural` was audit finding A02:
it dropped a temporarily unavailable pillar out of the D2 mask, defeating the
`R → ∞` mechanism SPEC objective O6 relies on."

The declaration was correct under its original premise — the module docstring
recorded that `intraday_bars` was empty and the Kite backfill was pending — so
the fix is not to flip a constant but to decide the kind from the store:
structural when no fit exists at or before the session, transient when one
does. On a store with no native fit the previous behaviour is reproduced
exactly, which is what keeps the archived-era replays from moving.

Measured on the isolated store (22 fits, 253 replayed sessions): Hawkes masked
in 10 → 102 sessions. The publication gate is untouched — `MIN_WINDOW_OBS`
stays 252 and every session remains withheld.
"""
from datetime import datetime, timedelta

import pytest

from seraph.live.store import LiveStore
from seraph.shared_types import IST

from scripts.run_daily import latest_native_fit, persist

DAY = "2026-10-23"
CLOSE = "2026-10-23T15:30:00+05:30"


def _store(tmp_path):
    return LiveStore(tmp_path / "runtime.sqlite")


def _fit(store, input_end, *, origin="computed", value=0.2000894):
    """Register a Hawkes vintage the way the native producer would."""
    store.record_daily_vintage(
        producer="hawkes", input_end=input_end,
        emission_available_at=input_end, origin=origin, value=value,
        bundle_id=f"native-hawkes:{input_end}")


def _absence(store, input_end=CLOSE):
    """The declared absence this job wrote for `input_end` (not any other)."""
    rows = [r for r in store.vintage_history("hawkes", limit=200)
            if r["origin"] == "absent" and r["input_end"] == input_end]
    assert len(rows) == 1, f"expected one declared absence, got {len(rows)}"
    return rows[0]


# ----------------------------------------------------------- the two branches

def test_with_no_native_fit_the_absence_is_still_structural(tmp_path):
    """The previous behaviour, preserved where it was actually correct."""
    store = _store(tmp_path)
    persist(store, DAY, {}, hawkes_mode="absent")

    row = _absence(store)
    assert row["absence"] == "structural"
    assert row["absence_reason"] == "no_data_coverage"
    assert row["detail"]["latest_native_fit"] is None
    assert "no Hawkes score can exist" in row["detail"]["absence_kind_basis"]


def test_a_registered_fit_before_the_session_makes_it_transient(tmp_path):
    """The defect: a score that demonstrably exists was called impossible."""
    store = _store(tmp_path)
    _fit(store, "2026-10-22T15:15:00+05:30")

    persist(store, DAY, {}, hawkes_mode="absent")

    row = _absence(store)
    assert row["absence"] == "transient"
    assert row["absence_reason"] == "insufficient_history"
    assert row["detail"]["latest_native_fit"] == "2026-10-22T15:15:00+05:30"
    assert "not refreshed here" in row["detail"]["absence_kind_basis"]


# ------------------------------------------------- what does NOT count as one

def test_a_fit_after_the_session_does_not_count(tmp_path):
    """Point-in-time: a later fit cannot justify today's classification."""
    store = _store(tmp_path)
    _fit(store, "2026-10-26T15:15:00+05:30")       # after DAY's close

    persist(store, DAY, {}, hawkes_mode="absent")

    assert _absence(store)["absence"] == "structural"


def test_an_archived_observation_does_not_count_as_a_fit(tmp_path):
    """`origin='archived'` is a research snapshot, not a current estimate."""
    store = _store(tmp_path)
    _fit(store, "2026-08-20T15:30:00+05:30", origin="archived")

    persist(store, DAY, {}, hawkes_mode="absent")

    assert _absence(store)["absence"] == "structural"


def test_a_valueless_vintage_does_not_count_as_a_fit(tmp_path):
    store = _store(tmp_path)
    store.record_daily_vintage(
        producer="hawkes", input_end="2026-10-22T15:15:00+05:30",
        emission_available_at="2026-10-22T15:15:00+05:30", origin="absent",
        absence="transient", absence_reason="estimation_failed",
        bundle_id="hawkes:absence:earlier")

    persist(store, DAY, {}, hawkes_mode="absent")

    assert _absence(store)["absence"] == "structural"


# ------------------------------------------------------------ the helper itself

def test_latest_native_fit_picks_the_newest_at_or_before_the_cutoff(tmp_path):
    store = _store(tmp_path)
    for stamp in ("2026-10-08T15:15:00+05:30", "2026-10-16T15:15:00+05:30",
                  "2026-10-22T15:15:00+05:30", "2026-11-02T15:15:00+05:30"):
        _fit(store, stamp)

    assert latest_native_fit(store, CLOSE) == "2026-10-22T15:15:00+05:30"
    assert latest_native_fit(store, "2026-10-10T15:30:00+05:30") == \
        "2026-10-08T15:15:00+05:30"
    assert latest_native_fit(store, "2026-01-01T15:30:00+05:30") is None


# --------------------------------------------- the mask consequence, end to end

def test_the_absence_kind_decides_the_d2_mask_bit(tmp_path):
    """Why this matters: structural clears the bit before D4 is consulted."""
    from seraph.live.engine_adapter import DailyVintageProducer, registry_from_store

    structural = _store(tmp_path / "a")
    persist(structural, DAY, {}, hawkes_mode="absent")

    transient = _store(tmp_path / "b")
    _fit(transient, "2026-10-22T15:15:00+05:30")
    persist(transient, DAY, {}, hawkes_mode="absent")

    after = datetime.now(IST) + timedelta(seconds=2)
    kinds = {}
    for name, store in (("structural", structural), ("transient", transient)):
        registry = registry_from_store(store, allow_legacy=False)
        rows = DailyVintageProducer(store, deployments=registry).vintages_for([], after)
        hawkes = [r for r in rows if r.producer == "hawkes" and r.value is None]
        assert hawkes, f"{name}: expected a declared Hawkes absence"
        kinds[name] = hawkes[0].absence

    assert kinds["structural"] == "structural"
    assert kinds["transient"] == "transient"


def test_the_publication_threshold_is_untouched(tmp_path):
    """This fix changes eligibility, never the warm-up requirement."""
    from seraph.orchestration.standardize import MIN_WINDOW_OBS

    assert MIN_WINDOW_OBS == 252
