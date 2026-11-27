# C12 — the redesigned CURRENT view must show a LIVE decision when one exists.
"""A genuine live decision must reach CURRENT; a replay must not impersonate it.

`composite_status` read `LiveStore(path, stream_id="replay")` unconditionally
— the only `stream_id` anywhere in the dashboard package. So a decision the
live loop committed to the `live` stream was structurally unreachable, and
CURRENT kept displaying the last REPLAYED session. That is precisely the
substitution the view's own docstring says it exists to prevent, and it made
criterion "the live decision is correctly displayed in CURRENT" unmeetable.

These tests pin both halves: the live stream wins when it has a decision, and
the replay stream remains the fallback — clearly labelled — when it does not.
They use a throwaway copy of the store, never the live one.

The copy's live stream is **cleared explicitly** rather than assumed empty. An
earlier revision asserted that the authoritative store held no live decision;
once the live loop actually committed one — on 2026-10-26 at 10:05, which is
the outcome this view exists to display — that assumption became false and
these tests failed for a reason that had nothing to do with the view. A test
should establish its own premise.
"""
import shutil
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "prototype_runs" / "live.sqlite"

pytestmark = pytest.mark.skipif(
    not SOURCE.exists(), reason="no live store; run_daily.py writes its vintages")

LIVE_DECISION_ID = "test:live-preference"


@pytest.fixture
def store_copy(tmp_path):
    """A disposable copy whose LIVE stream is empty. Never the real store."""
    target = tmp_path / "live.sqlite"
    shutil.copy2(SOURCE, target)
    with sqlite3.connect(target) as db:
        db.execute("DELETE FROM live_decisions WHERE stream_id='live'")
        db.execute("DELETE FROM runtime_head WHERE stream_id='live'")
    return target


def _status(path):
    from seraph.dashboard.redesign import current_session as CS
    return CS.composite_status({"pillars": []}, str(path))


def _commit_live(path, *, decision_id, csrs_value):
    from seraph.live.store import LiveStore

    csrs = dict(
        ts="2026-10-26T09:25:00+05:30",
        csrs=csrs_value, variance=0.01, ci_lower=0.228, ci_upper=0.620,
        shapley=[0.0, csrs_value, 0.0], alert_level="green",
        mask=[False, True, False],
        effective_weights=[[0.0, 1.0, 0.0]] * 3,
        xi_mode="uniform", weights_artefact_id="0" * 64,
        reconciliation_mode="kalman")
    LiveStore(path, stream_id="live").commit_decision(
        decision_id=decision_id,
        as_of="2026-10-26T09:25:00+05:30",
        computed_at="2026-10-26T09:25:30+05:30",
        payload=dict(csrs=csrs, pillar_diagnostics={}, warnings=[],
                     note="live shadow pass"),
        publication_state="withheld", state={})


def test_the_fixture_really_does_start_with_an_empty_live_stream(store_copy):
    """The premise, established rather than assumed."""
    from seraph.live.store import LiveStore

    assert LiveStore(store_copy, stream_id="live").latest_decision() is None
    assert LiveStore(store_copy, stream_id="replay").latest_decision() is not None


def test_replay_is_the_fallback_and_is_labelled_as_such(store_copy):
    out = _status(store_copy)
    assert out["available"] is True
    assert out["stream"] == "replay"
    assert out["is_live"] is False
    assert out["publishable"] is False
    assert "not a live reading" in (out.get("note") or "")


def test_a_committed_live_decision_is_preferred_over_the_replay(store_copy):
    """The whole point: once the live loop commits, CURRENT must follow it."""
    before = _status(store_copy)
    assert before["stream"] == "replay"
    replay_value = before["value"]

    # deliberately NOT equal to the replay value, so preference is observable
    # rather than coincidental
    _commit_live(store_copy, decision_id=LIVE_DECISION_ID, csrs_value=0.4242)

    after = _status(store_copy)
    assert after["stream"] == "live", "a live decision must win"
    assert after["is_live"] is True
    assert after["value"] == pytest.approx(0.4242)
    assert after["value"] != pytest.approx(replay_value)
    assert after["decision_id"] == LIVE_DECISION_ID
    assert after["as_of"] == "2026-10-26T09:25:00+05:30"
    # the publication state still travels, so a withheld live reading is not
    # silently promoted just because it is live
    assert after["publication_state"] == "withheld"
    assert after["publishable"] is False


def test_this_test_never_writes_to_the_authoritative_store(store_copy):
    """The copy carries the test decision; the real store must not.

    Phrased against the id this test writes, not against the real store being
    empty — the real store legitimately holds live decisions now.
    """
    from seraph.live.store import LiveStore

    marker = "test:isolation-marker"
    _commit_live(store_copy, decision_id=marker, csrs_value=0.1234)

    assert LiveStore(store_copy, stream_id="live").latest_decision() is not None

    with sqlite3.connect(SOURCE) as db:
        hits = db.execute(
            "SELECT COUNT(*) FROM live_decisions WHERE decision_id IN (?,?)",
            (marker, LIVE_DECISION_ID)).fetchone()[0]
    assert hits == 0, "a test decision id must never appear in the real store"
