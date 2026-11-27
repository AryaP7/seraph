# P0 — a committed decision is not a live one, and one bar is not catching up.
"""The scheduler reported a five-hour-old reading as live. Twice over.

Two defects, both measured on the 2026-10-26 15:05 scheduled pass.

**One bar per invocation.** `run_live.py --once` returns as soon as a single
tick closes any bars, and `LiveLoop.tick()` does

    closed.extend(self.builder.close_elapsed(moment))

so `bars_closed` counts the builder's RESTORED open bars finalising by elapsed
wall-clock time. The 15:05 pass closed 44 symbol-bars for one 10:10 slot,
returned 0, and advanced the stream by exactly one five-minute slot — without
waiting for the feed to connect. `--catch-up` drains every available batch in
order instead, bounded by `--max-batches` and the timeout.

**Calling it live.** The engine was honest about it. That decision's own
payload records:

    computed_at 2026-10-26T15:05:06   bar_end 2026-10-26T10:10:00
    recency: state='stale'  age_minutes=295.1  may_publish_as_current=False

`live_session_pass.py` nevertheless wrote `"outcome":
"live_decision_committed"` and returned 0, because it asked only whether a
decision existed. `classify_outcome` now reads the decision's own recency, and
unknown recency fails toward "not current" rather than toward "live".

These tests pin the classification and the plumbing that feeds it. They do not
need a market, a broker or a feed.
"""
import json
import sqlite3
from pathlib import Path

import pytest

from scripts.live_session_pass import classify_outcome, post_state

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "prototype_runs" / "live.sqlite"


# ------------------------------------------------------- the classification

def test_no_decision_is_not_a_stale_decision():
    outcome, code, fields = classify_outcome(None)
    assert outcome == "no_live_decision_committed"
    assert code == 4
    assert fields["is_current_data"] is False


def test_a_current_decision_is_the_only_thing_called_live():
    outcome, code, fields = classify_outcome(
        {"recency": {"state": "live", "age_minutes": 0.1,
                     "newest_observation": "2026-10-26T10:05:00+05:30"}})
    assert outcome == "live_decision_committed"
    assert code == 0
    assert fields["is_current_data"] is True
    assert fields["lag_minutes"] == pytest.approx(0.1)


def test_a_stale_decision_is_named_stale_and_does_not_exit_zero():
    """The exact shape of the 15:05 regression."""
    outcome, code, fields = classify_outcome(
        {"recency": {"state": "stale", "age_minutes": 295.1,
                     "newest_observation": "2026-10-26T10:10:00+05:30"}})
    assert outcome == "stale_decision_committed"
    assert code == 5, "a backlog must not exit 0"
    assert fields["is_current_data"] is False
    assert "295.1 minutes old" in fields["outcome_note"]
    assert "NOT a current market reading" in fields["outcome_note"]


def test_historical_only_is_also_not_current():
    outcome, code, _ = classify_outcome(
        {"recency": {"state": "historical_only", "age_minutes": 99999.0}})
    assert outcome == "stale_decision_committed"
    assert code == 5


def test_unknown_recency_fails_toward_not_current():
    """A decision with no recency is not evidence of currency."""
    outcome, code, fields = classify_outcome({"decision_id": "x"})
    assert outcome == "stale_decision_committed"
    assert code == 5
    assert fields["is_current_data"] is False


# ------------------------------------------------- the plumbing that feeds it

@pytest.mark.skipif(not LIVE.exists(), reason="no live store in this checkout")
def test_post_state_carries_the_recency_the_classifier_needs():
    """Without this the classifier sees nothing and mislabels every pass."""
    out = post_state(LIVE)
    decision = out.get("live_decision")
    if decision is None:
        pytest.skip("no live decision committed yet")
    assert "recency" in decision, "post_state must carry recency"
    assert "bar_end" in decision
    assert "computed_at" in decision


@pytest.mark.skipif(not LIVE.exists(), reason="no live store in this checkout")
def test_the_stored_decisions_record_their_own_staleness():
    """The engine's honesty is the thing the wrapper was failing to read."""
    con = sqlite3.connect(LIVE)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT payload_json FROM live_decisions WHERE stream_id='live'"
        ).fetchall()
    finally:
        con.close()
    if not rows:
        pytest.skip("no live decisions yet")
    for row in rows:
        recency = (json.loads(row["payload_json"]) or {}).get("recency") or {}
        assert recency, "every live decision must carry its recency"
        assert "state" in recency and "age_minutes" in recency
        # and a decision whose data is not live must not claim it may publish
        if recency["state"] != "live":
            assert recency.get("may_publish_as_current") is False


# ------------------------------------------------------- the catch-up option

def test_catch_up_is_offered_and_bounded():
    """A drain must be bounded, or a bad feed becomes an unbounded loop."""
    source = (ROOT / "scripts" / "run_live.py").read_text(encoding="utf-8")
    assert '"--catch-up"' in source
    assert '"--max-batches"' in source
    assert "max(1, int(args.max_batches))" in source, "the bound must be used"
    # and it must distinguish stale from live in its exit status
    assert "return 3" in source, "a stale drain needs its own exit status"


def test_once_mode_is_preserved_unchanged():
    """Existing callers of --once must not change behaviour."""
    source = (ROOT / "scripts" / "run_live.py").read_text(encoding="utf-8")
    assert "if args.once:" in source
    assert "A bounded WAIT, not one poll" in source
