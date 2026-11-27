# C8/FR28 — the live restore path admits one observation per distinct input_end.
"""A window refitted twice is one observation, not two.

The 09:25 scheduled live pass on 2026-10-26 ran against a genuinely open
market with a live broker token and produced nothing at all:

    InferenceError: warm start could not assimilate the batch observing
    through 2026-10-22T15:15:00+05:30: kind='CONTRACT_VIOLATION'
    field='emissions' detail='duplicate pillar hawkes in one update batch'

`prototype_runs/live.sqlite` held two computed hawkes vintages for
`input_end=2026-10-22T15:15:00+05:30`, identical in value and differing only
in `bundle_id` and registration time — the same window refitted and
re-registered. `record_daily_vintage` is idempotent on
`(producer, input_end, bundle_id)`, so the store accepts that by design and
the reader has to choose; `cold_start` instead admitted both, and
`filter.update` correctly refused two emissions for one pillar.

These tests pin the rule the rest of the system already states — "one
observation per distinct input_end, the rule the standardizer admits by" — and
pin the contract violation that follows from breaking it, so neither half can
regress silently.
"""
from datetime import datetime

import pytest

from seraph.live.inference import (DeploymentRegistry, InferenceError,
                                   InferenceService, ModelBundle, Vintage)
from seraph.live.store import LiveStore

from scripts.run_live import cold_start

SESSIONS = ("2026-10-20", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-26")
CUTOFF = datetime.fromisoformat("2026-10-26T10:05:00+05:30")

HAWKES_END = "2026-10-22T15:15:00+05:30"
RMT_END = "2026-10-22T15:30:00+05:30"
VALUE = 0.20008944992338842

#: the real pair, with their real registration times: the legitimate fit, and
#: the re-registration written by the run that defeated the cadence gate.
FIRST_AVAILABLE = "2026-10-24T18:02:45.081189+05:30"
SECOND_AVAILABLE = "2026-10-25T23:44:51.273019+05:30"


def _bundle(bundle_id, producer, trained_through, available_at):
    return ModelBundle(bundle_id=bundle_id, producer=producer,
                       trained_through=trained_through,
                       available_at=available_at)


def _fixture(tmp_path, *, second_value=VALUE):
    """A store holding two registered bundles for ONE hawkes observation."""
    store = LiveStore(tmp_path / "live.sqlite")
    first = _bundle("native-hawkes:first", "hawkes", HAWKES_END, FIRST_AVAILABLE)
    second = _bundle("native-hawkes:second", "hawkes", HAWKES_END, SECOND_AVAILABLE)
    rmt = _bundle("rmt:only", "rmt", RMT_END, "2026-10-22T16:00:00+05:30")
    for bundle in (first, second, rmt):
        store.register_deployment(bundle)

    store.record_daily_vintage(
        producer="hawkes", input_end=HAWKES_END, origin="computed",
        emission_available_at=FIRST_AVAILABLE, value=VALUE,
        bundle_id=first.bundle_id)
    store.record_daily_vintage(
        producer="hawkes", input_end=HAWKES_END, origin="computed",
        emission_available_at=SECOND_AVAILABLE, value=second_value,
        bundle_id=second.bundle_id)
    # a second pillar, so the restored batch is not hawkes-only
    store.record_daily_vintage(
        producer="rmt", input_end=RMT_END, origin="computed",
        emission_available_at="2026-10-22T16:00:00+05:30", value=0.2322,
        bundle_id=rmt.bundle_id)

    service = InferenceService(
        session_dates=SESSIONS,
        deployments=DeploymentRegistry([first, second, rmt]))
    return store, service


def test_the_store_really_does_hold_two_rows_for_one_observation(tmp_path):
    """The fixture is only meaningful if the store accepts the pair."""
    store, _ = _fixture(tmp_path)
    rows = [r for r in store.vintage_history("hawkes", limit=100)
            if r["input_end"] == HAWKES_END]
    assert len(rows) == 2, "idempotency is on (producer, input_end, bundle_id)"
    assert len({r["bundle_id"] for r in rows}) == 2


def test_a_refit_of_one_window_is_not_a_second_observation(tmp_path):
    """The whole point: cold_start completes, and admits hawkes exactly once."""
    store, service = _fixture(tmp_path)

    report = cold_start(service, store, CUTOFF)

    assert service.standardizer.observations("hawkes") == 1
    assert service.standardizer.observations("rmt") == 1
    admitted = [key for key in report["admitted"] if "hawkes" in key]
    assert len(admitted) == 1


def test_the_kept_registration_is_the_one_that_became_available_first(tmp_path):
    """Deterministic, and point-in-time: the observation as it first existed."""
    store, service = _fixture(tmp_path)

    cold_start(service, service_store := store, CUTOFF)

    assert service_store is store
    kept = service._latest["hawkes"]
    assert kept.bundle_id == "native-hawkes:first"
    assert kept.emission_available_at == FIRST_AVAILABLE


def test_the_dropped_registration_is_reported_rather_than_silent(tmp_path):
    store, service = _fixture(tmp_path)

    report = cold_start(service, store, CUTOFF)

    dropped = [r for r in report["rejected"]
               if r.get("bundle_id") == "native-hawkes:second"]
    assert len(dropped) == 1, report["rejected"]
    assert "duplicate registration" in dropped[0]["reason"]
    assert "available first" in dropped[0]["reason"]


def test_a_duplicate_whose_value_disagrees_says_so(tmp_path):
    """Picking one is not the same as pretending they agreed."""
    store, service = _fixture(tmp_path, second_value=0.9)

    report = cold_start(service, store, CUTOFF)

    dropped = [r for r in report["rejected"]
               if r.get("bundle_id") == "native-hawkes:second"]
    assert len(dropped) == 1
    assert "DISAGREEING" in dropped[0]["reason"]
    # and the kept value is still the first-available one, not the louder one
    assert service._latest["hawkes"].value == pytest.approx(VALUE)


def test_without_the_rule_the_batch_violates_the_emission_contract(tmp_path):
    """Pins WHY the rule exists: two emissions for one pillar are refused.

    This is the 09:25 failure reproduced directly, so a future change that
    drops the de-duplication cannot look harmless.
    """
    _, service = _fixture(tmp_path)
    both = [
        Vintage(producer="hawkes", input_end=HAWKES_END,
                emission_available_at=FIRST_AVAILABLE,
                bundle_id="native-hawkes:first", value=VALUE),
        Vintage(producer="hawkes", input_end=HAWKES_END,
                emission_available_at=SECOND_AVAILABLE,
                bundle_id="native-hawkes:second", value=VALUE),
    ]

    with pytest.raises(InferenceError) as caught:
        service.warm_start(both, cutoff=CUTOFF)

    assert "duplicate pillar hawkes" in str(caught.value)
