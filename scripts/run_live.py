"""Live market loop — the entry point a scheduler calls.

    python scripts/run_live.py --status        # read state only; connect to nothing
    python scripts/run_live.py --once          # wait (bounded) for ONE finalized batch
    python scripts/run_live.py                 # run until the session drains

The ordinary launcher owns this runtime and keeps it waiting across sessions.
The standalone default stops after the session drains; --stay-running retains
it. Credentials follow the existing login client's environment/.env and daily
token cache. A configured source can still be disconnected or broker-rejected;
health reports that state and never substitutes archived ticks.

Daily producers supply persisted vintages with explicit deployment manifests.
The cold start uses eligible history, and current publication requires the
existing 252-observation ECDF threshold for every non-structural pillar.
A bounded exchange calendar only verifies the dates its notices cover.

What T07 added
--------------
Durability. A decision, its checkpoint, the advanced stream head and its
outbox events commit in **one** transaction (`seraph/live/store.py`), so a
crash before the commit leaves nothing and a replay after it returns the same
logical decision. On start the runtime restores the last checkpoint rather
than silently beginning from an empty filter, and the lifecycle
(`seraph/live/lifecycle.py`) says which state it is in and why it is not
publishing.

`--status` reads the store and the clock and connects to nothing. `--once` is
a bounded wait for one finalized batch with an explicit timeout, not
connect-and-immediately-poll — polling once at an arbitrary instant almost
never lands on a bar close.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from seraph.live import LiveLoop, MarketClock, ReplayFeed, resolve_feed  # noqa: E402
from seraph.live.engine_adapter import (
    registry_from_store,                                  # noqa: E402
    DailyVintageProducer, NullProducers, attach)
from seraph.live.inference import InferenceService                        # noqa: E402
from seraph.live.lifecycle import SessionLifecycle, next_session_window   # noqa: E402
from seraph.live.store import LiveStore                                   # noqa: E402
from seraph.operations import JobStore                                    # noqa: E402

JOB = "live.market_loop"

#: A small, liquid default. The real universe comes from C3 once a point-in-time
#: snapshot is reachable; this is enough to prove the path end to end.
DEFAULT_SYMBOLS = ("RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK")

#: `--once` waits this long for a bar to close before giving up and saying so.
DEFAULT_ONCE_TIMEOUT = 330.0        # one five-minute bar, plus a margin


def session_dates(clock: MarketClock, *, back: int = 400) -> list[str]:
    """Recent sessions, for the service's process clock."""
    from datetime import timedelta

    today = clock.now().date()
    out = []
    for offset in range(back, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        if clock.is_session(day):
            out.append(day)
    return out


def build(*, replay: bool, store: LiveStore, clock: MarketClock,
          producers: str = "daily", hawkes_config=None) -> "tuple[LiveLoop, InferenceService, object]":
    """Assemble the runtime.

    R01/T03: `producers=NullProducers()` was hardwired here, so every pillar
    reported a structural absence, no CSRS was ever produced and the
    publication gate correctly refused to call anything current. That was an
    honest description of a runtime with no producer attached -- and it is no
    longer the only option.

    `daily` attaches `DailyVintageProducer`, which reads the vintages
    `scripts/run_daily.py` persists (migration 003). `none` keeps
    `NullProducers` reachable, because "no producer is connected" is a state
    the runtime must still be able to be in and report.
    """
    feed = resolve_feed(allow_replay=ReplayFeed([], label="empty replay")
                        if replay else None, use_env_file=True)
    mode = "historical_replay" if replay else "live_shadow"
    loop = LiveLoop(feed, clock=clock, mode=mode)
    # The deployment registry is built from the vintages the store actually
    # holds. It used to be left empty, so `reason_unusable` refused every
    # real vintage with `bundle original rmt is not registered`: the producer
    # handed over a stored, available vintage and the service then withheld
    # it, which kept the daily pillars out of the current-risk path
    # entirely. A bundle is registered because a vintage was produced by it,
    # so one nobody has produced for is still correctly refused.
    deployments = (registry_from_store(store, allow_legacy=replay) if producers == "daily"
                   else None)
    from seraph.market_calendar import DecisionClock
    from seraph.orchestration.standardize import MIN_WINDOW_OBS
    service = InferenceService(session_dates=session_dates(clock),
                               decision_clock=DecisionClock(clock.calendar),
                               warmup_observations=MIN_WINDOW_OBS,
                               deployments=deployments)
    attached = (DailyVintageProducer(store=store, deployments=deployments) if producers == "daily"
                else NullProducers())
    if hawkes_config is not None:
        if replay or producers != 'daily':
            raise ValueError('Native Hawkes requires the live daily-producer runtime')
        from seraph.pillars.hawkes.runtime import NativeHistory, NativeHawkesProducer
        config = json.loads(Path(hawkes_config).read_text(encoding='utf-8'))
        from seraph.market_calendar.native_sessions import schedule_from_config
        attached = NativeHawkesProducer(
            NativeHistory(Path(hawkes_config).parent / config['history_file']), attached,
            members=config['members'], rebalance_date=config['rebalance_date'],
            window_sessions=config['window_sessions'], refit_sessions=config.get('refit_sessions', 5),
            session_schedule=schedule_from_config(hawkes_config, config))
    # The stream is part of the decision identity (X04), so a replay's
    # decisions can never be read as the live stream's.
    evaluator = attach(loop, service, producers=attached,
                       stream_id="replay" if replay else "live")
    return loop, service, evaluator


def cold_start(service, store, cutoff):
    """C8/FR28: restore real, eligible vintage history; never manufacture ranks."""
    from seraph.live.inference import Vintage, ORDER
    history = []
    rejected = []
    for pillar in ORDER:
        # One observation per distinct `input_end`. That is the rule the
        # standardizer admits by and the rule `warm_start`'s batch contract
        # requires -- two emissions for one pillar in a single Kalman update
        # are ill-defined. A window refitted and re-registered yields two
        # usable bundles for one `input_end`; that is a second REGISTRATION,
        # not a second observation. Admitting both aborted every live cold
        # start with `duplicate pillar hawkes in one update batch`.
        chosen: dict[str, dict] = {}
        for row in store.vintage_history(pillar, limit=100000):
            if row['value'] is None or datetime_from_iso(row['emission_available_at']) >= cutoff:
                continue
            reason = service.deployments.reason_unusable(row['bundle_id'], cutoff)
            if reason:
                rejected.append(dict(vintage=row['input_end'], reason=reason))
                continue
            prior = chosen.get(row['input_end'])
            if prior is None:
                chosen[row['input_end']] = row
                continue
            # Keep whichever became available FIRST: the observation as it
            # first existed, which is what a point-in-time restore could have
            # had. Deterministic, and independent of row order.
            if (datetime_from_iso(prior['emission_available_at'])
                    <= datetime_from_iso(row['emission_available_at'])):
                keep, drop = prior, row
            else:
                keep, drop = row, prior
            chosen[row['input_end']] = keep
            note = ('duplicate registration for one input_end; kept the bundle '
                    'that became available first')
            if keep['value'] != drop['value']:
                # Not silently resolved: a genuine disagreement is reported.
                note = (f"duplicate registration for one input_end with "
                        f"DISAGREEING values {keep['value']!r} (kept) vs "
                        f"{drop['value']!r} (dropped); kept the bundle that "
                        f"became available first")
            rejected.append(dict(vintage=row['input_end'],
                                 bundle_id=drop['bundle_id'], reason=note))
        for input_end in sorted(chosen):
            row = chosen[input_end]
            history.append(Vintage(producer=pillar, input_end=row['input_end'],
                emission_available_at=row['emission_available_at'],
                bundle_id=row['bundle_id'], value=row['value'], variance=row['variance']))
    service.warm_start(history, cutoff=cutoff)
    return dict(observations={p: service.standardizer.observations(p) for p in ORDER},
                admitted=[v.key for v in history], rejected=rejected,
                note='Actual stored history only; absent history remains absent')


def datetime_from_iso(value):
    from datetime import datetime
    return datetime.fromisoformat(value)


def update_feed_lifecycle(lifecycle, health):
    """A configured feed is not necessarily an established connection."""
    if not health['is_live'] or not health['connected']:
        reasons = (health['detail'],)
        if lifecycle.state != 'degraded' or lifecycle.degraded_reasons != reasons:
            lifecycle.degrade(reasons)
    elif lifecycle.state in ('connecting', 'degraded', 'reconnecting'):
        lifecycle.to('waiting_session', reason='broker connection established')


def restore(service: InferenceService, store: LiveStore,
            lifecycle: SessionLifecycle, loop: "LiveLoop | None" = None) -> dict:
    """Resume from the last checkpoint, or say why a rebuild is needed.

    R08: this used to restore the INFERENCE service and nothing else. The
    bar builder came back empty and the input cursor was never read, so
    after a crash mid-bar the runtime re-accepted ticks it had already
    consumed -- double-counting the open bar's volume and moving its close --
    while the filter state resumed correctly. Half-recovered is the worst of
    the three possible states, because the inconsistency is between two
    components that each look fine.

    `loop` is optional so `--status` can report restorability without
    building a feed, which is the one thing `--status` must never do.
    """
    head = store.head()
    if head.checkpoint_id is None:
        lifecycle.to("warming_up", reason="no checkpoint; cold start")
        return dict(restored=False,
                    reason="no checkpoint exists; this is a cold start")
    lifecycle.to("restoring", reason=f"checkpoint {head.checkpoint_id}")
    try:
        record = store.load_checkpoint(head.checkpoint_id)
        from seraph.live.inference import StateSnapshot

        state = record["state"]
        service.restore(StateSnapshot(
            state_id=record["checkpoint_id"],
            pipeline_version=state.get("pipeline_version", ""),
            as_of=state.get("as_of"),
            filter_state=state.get("filter_state", {}),
            standardizer=state.get("standardizer", {}),
            vintages=state.get("vintages", {}),
            decisions=state.get("decisions", 0),
            calendar_id=state.get("calendar_id", ""),
            bundle_ids=tuple(state.get("bundle_ids", ())),
            config_id=state.get("config_id", ""),
            config=state.get("config", {})))

        # The bar builder and the input cursor, which R08 found unrestored.
        cursor = record.get("input_cursor") or {}
        bars_restored = False
        if loop is not None and state.get("bars"):
            loop.builder.restore(state["bars"])
            bars_restored = True
        return dict(restored=True, checkpoint_id=head.checkpoint_id,
                    as_of=state.get("as_of"),
                    bars_restored=bars_restored,
                    open_bars=(len(loop.builder.partial())
                               if loop is not None else None),
                    consumed_batches=len(cursor.get("batches", ())),
                    config_id=state.get("config_id", ""))
    except Exception as exc:                                  # noqa: BLE001
        # A checkpoint that cannot be validated is rebuilt, never forced.
        # R05 makes this reachable for a changed configuration, which is the
        # point: a rebuild is correct and a silent resume was not.
        lifecycle.to("warming_up", reason=f"checkpoint unusable: {exc}")
        return dict(restored=False, reason=f"{type(exc).__name__}: {exc}")


def report_status(store: LiveStore, clock: MarketClock,
                  lifecycle: SessionLifecycle, *, hawkes_config=None) -> int:
    """Read-only. Connects to no feed and starts no job."""
    from seraph.pillars.hawkes.runtime import read_worker_status
    status = dict(
        store=store.describe(),
        native_hawkes=read_worker_status(hawkes_config),
        lifecycle=lifecycle.describe(),
        market=next_session_window(clock),
        note=("--status reads persisted state and the clock. It connects to "
              "no feed and starts no job, so running it can never change what "
              "the next real pass will do"))
    print(json.dumps(status, indent=2, default=str))
    head = store.head()
    if head.decision_id is None:
        print("\n[live] NO DECISION HAS EVER BEEN COMMITTED.")
    else:
        latest = store.latest_decision()
        print(f"\n[live] last decision {head.decision_id} "
              f"as_of {latest['as_of']} ({latest['publication_state']})")
    if not status["market"]["calendar_verified"]:
        print("[live] calendar coverage is incomplete; no confident current "
              "label can be derived from it")
    return 0


def commit(store: LiveStore, loop: LiveLoop, service: InferenceService,
           evaluator, decision) -> dict | None:
    """Persist one pass: bars, then the decision transaction.

    R11: `result` used to be `evaluator.results[-1]` unconditionally -- the
    evaluator's most recent result, not the one belonging to the `decision`
    being committed. On a pass that produced no new decision that re-committed
    the previous one, and on any pass where the two disagreed it persisted a
    payload describing one decision under another's identity. The result is
    now matched to the decision by bar end, and a mismatch returns None
    rather than guessing.

    R08: the bar-builder snapshot travels inside the checkpoint state, in the
    same transaction as the decision, so the recoverable boundary between a
    closed bar and a committed decision is one atomic write rather than two
    independent ones.
    """
    for bar in loop.last_closed:
        store.record_closed_bar(bar)

    # `LiveDecision.bar_end` is what the decision id is derived from
    # (`engine_adapter.decision_id`), so it is the join key between the
    # loop's decision and the service's result.
    bar_end = getattr(decision, "bar_end", None)
    result = next((c for c in reversed(evaluator.results)
                   if bar_end and c.request.decision_id.endswith(bar_end)), None)
    if result is None:
        # Nothing to commit for THIS decision. Committing the evaluator's
        # most recent result instead is what R11 found: it persisted a
        # payload describing one decision under another's identity.
        return None

    state = asdict(service.snapshot())
    # One recoverable boundary: filter state, bar state and input cursor are
    # written together or not at all.
    state["bars"] = loop.builder.snapshot()
    head = store.head()
    return store.commit_decision(
        decision_id=result.request.decision_id,
        as_of=result.request.as_of.isoformat(),
        computed_at=result.computed_at.isoformat(),
        payload=decision.describe(),
        publication_state=("current" if decision.publishable else "withheld"),
        state=state,
        expected_version=head.version,
        input_cursor=dict(batches=list(result.request.input_batch_ids),
                          watermarks={s: loop.builder.watermark(s)
                                      for s in loop._symbols}),
        pipeline_version=result.request.pipeline_version,
        events=[dict(event_kind="decision",
                     aggregate_id=result.request.decision_id,
                     idempotency_key=result.request.decision_id,
                     payload=dict(
                         as_of=result.request.as_of.isoformat(),
                         publishable=decision.publishable))])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="*", default=list(DEFAULT_SYMBOLS))
    parser.add_argument("--stay-running", action="store_true", help="wait across closed sessions")
    parser.add_argument("--owner-pid", type=int)
    parser.add_argument("--catch-up", action="store_true",
                        dest="catch_up",
                        help="drain every available batch in order, then report "
                             "the lag. Exit 0 only when the newest observation "
                             "is live; exit 3 when it is stale, so a scheduled "
                             "pass cannot record a backlog as current")
    parser.add_argument("--max-batches", type=int, default=400,
                        dest="max_batches",
                        help="bound on batches processed by --catch-up")
    parser.add_argument("--once", action="store_true",
                        help="wait (bounded) for ONE finalized batch, then exit")
    parser.add_argument("--once-timeout", type=float,
                        default=DEFAULT_ONCE_TIMEOUT,
                        help="how long --once waits for a bar to close")
    parser.add_argument("--status", action="store_true",
                        help="report persisted state, lifecycle and clock; "
                             "connect to nothing and start no job")
    parser.add_argument("--producers", choices=("daily", "none"),
                        default="daily",
                        help="daily: read the vintages scripts/run_daily.py "
                             "persisted. none: attach NullProducers, which "
                             "reports every pillar as a structural absence "
                             "and publishes nothing (R01's honest default)")
    parser.add_argument("--replay", action="store_true",
                        help="use an explicit replay feed. Its output is never "
                             "publishable as a current reading")
    parser.add_argument("--interval", type=float, default=5.0,
                        help="seconds between passes")
    parser.add_argument("--store", type=Path,
                        default=Path(os.environ.get("SERAPH_LIVE_STORE", ROOT / "prototype_runs" / "live.sqlite")))
    parser.add_argument("--jobs", type=Path,
                        default=ROOT / "prototype_runs" / "jobs.sqlite")
    parser.add_argument("--calendar", type=Path,
                        default=os.environ.get('SERAPH_EXCHANGE_CALENDAR'),
                        help='Evidence-backed bounded NSE cash-session calendar JSON')
    parser.add_argument('--hawkes-config', type=Path,
                        default=os.environ.get('SERAPH_NATIVE_HAWKES_CONFIG'),
                        help='Explicit native-history/basket/window configuration')
    args = parser.parse_args(argv)

    if args.status:
        return _run(args)
    from seraph.news.worker_lock import worker_lock, WorkerAlreadyRunning
    try:
        with worker_lock(args.store, name='market-runtime'):
            # The numerical C5 job runs in its own owned process. Its durable
            # outputs are read by the bar-close loop without waiting on a fit.
            worker = None
            log = None
            try:
                if args.hawkes_config and not args.replay and args.producers == 'daily':
                    import subprocess
                    log = args.hawkes_config.with_suffix('.worker.log').open('a', encoding='utf-8')
                    worker = subprocess.Popen([sys.executable, str(ROOT/'scripts/run_native_hawkes.py'),
                        '--config', str(args.hawkes_config.resolve()), '--store', str(args.store.resolve()),
                        '--owner-pid', str(os.getpid())], stdout=log, stderr=log,
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                return _run(args)
            finally:
                if worker is not None and worker.poll() is None:
                    worker.terminate()
                    worker.wait(timeout=10)
                if log is not None:
                    log.close()
    except WorkerAlreadyRunning:
        print('[live] a runtime already owns this store; no duplicate started')
        return 0


def _run(args):
    from seraph.market_calendar.exchange import load as load_calendar
    calendar_path = getattr(args, 'calendar', None)
    clock = MarketClock(load_calendar(calendar_path) if calendar_path else None)
    store = LiveStore(args.store)
    lifecycle = SessionLifecycle()

    # --status is answered BEFORE anything is built or connected. The audit's
    # complaint was that asking what the system would do changed what it did.
    if args.status:
        return report_status(store, clock, lifecycle, hawkes_config=getattr(args, 'hawkes_config', None))

    loop, service, evaluator = build(replay=args.replay, store=store,
                                     clock=clock, producers=args.producers,
                                     hawkes_config=getattr(args, 'hawkes_config', None))
    # R08: the loop is handed over so the BAR BUILDER is restored too, not
    # only the inference service.
    restored = restore(service, store, lifecycle, loop)
    if not restored['restored'] and args.producers == 'daily':
        restored['warm_start'] = cold_start(service, store, clock.now())
    print(f"[live] restore: {json.dumps(restored, default=str)}")

    lifecycle.to("connecting")
    symbols = sorted(set(args.symbols) | set(getattr(evaluator.producers, 'members', ())))
    health = loop.connect(symbols)
    print(f"[live] feed: {health['source_kind']} "
          f"(live={health['is_live']}) — {health['detail']}")
    update_feed_lifecycle(lifecycle, health)

    jobs = JobStore(args.jobs)

    def pass_once(context) -> dict:
        decision = loop.tick()
        update_feed_lifecycle(lifecycle, decision.feed)
        if (decision.bars_closed and decision.feed['connected']
                and decision.feed['is_live'] and lifecycle.state in (
                "waiting_session", "connecting", "degraded", "checkpointed",
                "reconnecting")):
            lifecycle.open_session(decision.decision_ts[:10])
        committed = commit(store, loop, service, evaluator, decision)
        context.checkpoint({"last_decision_ts": decision.decision_ts,
                            "head": store.head().version})
        line = (f"[live] {decision.decision_ts} "
                f"state={lifecycle.state} "
                f"market={decision.market['state']} "
                f"bars={decision.bars_closed} "
                f"recency={decision.recency['state']} "
                f"publishable={decision.publishable}")
        if committed:
            line += f" committed={committed['decision_id']}"
        if decision.skipped_reason:
            line += f" — {decision.skipped_reason}"
        if not decision.feed['connected']:
            line += f" — {decision.feed['detail']}"
        print(line, flush=True)
        return decision.describe()

    if getattr(args, "catch_up", False):
        # P0. `--once` stops at the FIRST batch, and `tick()` closes the
        # builder's restored open bars by elapsed time, so one invocation
        # advances the stream by whatever was already buffered and exits 0
        # even when the newest observation is hours old. Drain instead, in
        # order, bounded, and then say how far behind we are.
        deadline = time.monotonic() + args.once_timeout
        batches = processed = 0
        newest = None
        last_ts = None
        while batches < max(1, int(args.max_batches)):
            outcome = jobs.run(JOB, pass_once, max_attempts=1)
            if outcome.status == "lock_unavailable":
                print(f"[live] {outcome.error}")
                return 1
            detail = outcome.detail or {}
            closed = int(detail.get("bars_closed") or 0)
            recency = detail.get("recency") or {}
            newest = recency.get("newest_observation") or newest
            last_ts = detail.get("decision_ts") or last_ts
            if closed:
                batches += 1
                processed += closed
                continue
            # A dry tick. Draining the backlog is NOT being caught up: the
            # websocket handshake takes ~1s, so the first tick after connect
            # polls an empty buffer, closes whatever the builder restored, and
            # looks finished. `--once` lost that race on every scheduled pass
            # -- it exited 0 having processed only bars stamped hours earlier.
            #
            # So while the market is OPEN, keep waiting for the live feed to be
            # heard from, and stop early only once the newest observation is
            # actually live. With the market shut there is nothing to wait for.
            if (recency or {}).get("state") == "live":
                break
            market_open = (detail.get("market") or {}).get("state") == "open"
            if not market_open and processed:
                break
            if time.monotonic() >= deadline:
                if not processed:
                    print(f"[live] --catch-up saw no finalized batch in "
                          f"{args.once_timeout:.0f}s. Market is "
                          f"{clock.state()['state']}; next open "
                          f"{clock.next_open()}")
                    return 2
                print(f"[live] --catch-up drained {processed} bar(s) but the "
                      f"feed stayed behind for {args.once_timeout:.0f}s", flush=True)
                break
            time.sleep(max(1.0, args.interval))

        state = (clock.recency(newest).describe() if newest else {})
        lag = state.get("age_minutes")
        summary = dict(batches=batches, bars=processed,
                       newest_observation=newest, decision_ts=last_ts,
                       recency=state.get("state"), lag_minutes=lag,
                       bounded_by=("max_batches"
                                   if batches >= int(args.max_batches)
                                   else "drained"))
        print(f"[live] catch-up: {json.dumps(summary, default=str)}", flush=True)
        if state.get("state") != "live":
            # Processed, but behind. Saying 0 here is what let a scheduled pass
            # record a five-hour-old backlog as a current reading.
            print(f"[live] NOT CURRENT: newest observation {newest} is "
                  f"'{state.get('state')}'"
                  + (f", {lag:.1f} min behind" if isinstance(lag, (int, float))
                     else ""), flush=True)
            return 3
        return 0

    if args.once:
        # A bounded WAIT, not one poll. Polling once at an arbitrary instant
        # almost never lands on a bar close, so "--once did nothing" used to
        # be indistinguishable from "the market is shut".
        deadline = time.monotonic() + args.once_timeout
        while True:
            outcome = jobs.run(JOB, pass_once, max_attempts=1)
            if outcome.status == "lock_unavailable":
                print(f"[live] {outcome.error}")
                return 1
            detail = outcome.detail or {}
            if detail.get("bars_closed"):
                return 0
            if time.monotonic() >= deadline:
                print(f"[live] --once timed out after {args.once_timeout:.0f}s "
                      f"with no finalized batch. Market is "
                      f"{clock.state()['state']}; next open "
                      f"{clock.next_open()}")
                return 2
            time.sleep(max(1.0, args.interval))

    print("[live] running until the session drains; Ctrl+C to stop")
    try:
        while True:
            from seraph.operations.jobs import pid_alive
            if args.owner_pid and pid_alive(args.owner_pid) is False:
                break
            state = clock.state()["state"]
            if state in ("closed_for_day", "not_a_session"):
                if lifecycle.state == "collecting":
                    lifecycle.begin_drain()
                if lifecycle.state == "draining_session":
                    # Poll the feed OUT before calling the session over: a
                    # late tick for the final bar is the normal case.
                    jobs.run(JOB, pass_once, max_attempts=1)
                    if lifecycle.drain_complete(
                            last_tick_at=loop.decisions[-1].bar_end
                            if loop.decisions else None):
                        lifecycle.close_session()
                        print("[live] session drained and checkpointed")
                        if not args.stay_running:
                            break
                    time.sleep(max(1.0, args.interval))
                    continue
                if args.stay_running:
                    time.sleep(max(1.0, min(args.interval, 30.0)))
                    continue
                print(f"[live] market is {state}; next open {clock.next_open()}")
                break
            jobs.run(JOB, pass_once, max_attempts=1)
            time.sleep(max(1.0, args.interval))
    except KeyboardInterrupt:
        lifecycle.to("stopped", reason="operator interrupt")
        print("\n[live] stopped")
    print(json.dumps(dict(loop=loop.status(), lifecycle=lifecycle.describe(),
                          store=store.describe()), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
