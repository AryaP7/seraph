#!/usr/bin/env python3
# C12 — Historical portfolio stress artefact (FR43 presentation support).
"""What a portfolio of NSE names actually did through past stress, offline.

Why this exists
---------------
Entering holdings into SERAPH returned "uncovered 100%, no measured sector
observation was available". True, and useless to look at. The repository
already contains thirty years of NSE closes; this turns them into the one
thing a viewer can check against their own holdings.

**It is a backtest, never a forecast.** Every number here is what these
instruments did between two dates that have already happened. SERAPH has
no demonstrated predictive skill and nothing in this file implies one. The
surface that draws it is titled accordingly.

Offline by construction
-----------------------
Reads `vendor/eod2/src/eod2_data/daily/*.csv` — files in this repository —
and nothing else. No database, no network, no Docker. That is deliberate:
the console must be demonstrable on a laptop with everything switched off,
and the research atlas's one dependency on Postgres is the exception this
avoids repeating.

    python scripts/build_portfolio_stress.py

Writes `artefacts/portfolio_stress/windows.json`.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAILY = ROOT / "vendor" / "eod2" / "src" / "eod2_data" / "daily"
NIFTY_CSV = ROOT / "artefacts" / "nse_reference" / "ind_nifty500list.csv"
BENCHMARK = DAILY / "nifty 500.csv"
OUT = ROOT / "artefacts" / "portfolio_stress"

#: Stress episodes, each a real peak-to-trough stretch of the Indian market.
#: `title` is what the interface shows; `note` is what makes it checkable.
WINDOWS = (
    ("gfc-2008", "2008-09-01", "2008-10-27", "Global financial crisis",
     "Lehman Brothers failed on 15 September 2008; the Nifty bottomed in "
     "late October."),
    ("taper-2013", "2013-05-22", "2013-08-28", "Taper tantrum",
     "The US Federal Reserve signalled tapering on 22 May 2013; the rupee "
     "hit a record low in August."),
    ("ilfs-2018", "2018-08-28", "2018-10-26", "IL&FS default cascade",
     "IL&FS began defaulting in September 2018, freezing NBFC funding."),
    ("covid-2020", "2020-01-14", "2020-03-23", "COVID-19 crash",
     "The Nifty fell from its January 2020 high to its 23 March trough."),
    ("tightening-2022", "2022-01-17", "2022-06-17", "Global tightening",
     "Central banks began raising rates through the first half of 2022."),
)


def read_closes(path: Path) -> dict:
    """`date -> adjusted close` for one instrument, or an empty mapping.

    The EOD2 files carry several series codes; only EQ rows are prices for
    the ordinary equity line, and a non-positive close is a data defect
    rather than a price, so both are dropped rather than carried.
    """
    out: dict = {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                series = (row.get("Series") or "EQ").strip()
                if series and series != "EQ":
                    continue
                raw = (row.get("Close") or "").strip()
                day = (row.get("Date") or "").strip()
                if not raw or not day:
                    continue
                try:
                    close = float(raw)
                except ValueError:
                    continue
                if close > 0:
                    out[day] = close
    except OSError:
        return {}
    return out


def path_through(closes: dict, sessions: list) -> list | None:
    """The instrument's value through `sessions`, indexed to 1.0 at the start.

    Returns None unless the instrument traded on the first session and on
    at least 80% of the rest: an instrument that listed halfway through the
    window has no 'what it did' to report, and carrying it with a silent
    gap would understate the portfolio's fall.
    """
    first = closes.get(sessions[0])
    if not first:
        return None
    seen, series, last = 0, [], 1.0
    for day in sessions:
        price = closes.get(day)
        if price:
            seen += 1
            last = price / first
        series.append(round(last * 10000))
    if seen < max(2, int(0.8 * len(sessions))):
        return None
    return series


def main() -> int:
    started = datetime.now(timezone.utc)
    if not DAILY.is_dir():
        raise SystemExit(f"[stress] no price files at {DAILY}")
    if not NIFTY_CSV.exists():
        raise SystemExit(f"[stress] no constituent list at {NIFTY_CSV}")

    with NIFTY_CSV.open(encoding="utf-8-sig", newline="") as fh:
        members = [
            dict(symbol=(r.get("Symbol") or "").strip(),
                 name=(r.get("Company Name") or "").strip(),
                 sector=(r.get("Industry") or "").strip())
            for r in csv.DictReader(fh) if (r.get("Symbol") or "").strip()
        ]
    print(f"[stress] {len(members)} constituents", flush=True)

    bench = read_closes(BENCHMARK)
    if not bench:
        raise SystemExit(f"[stress] the benchmark series is unreadable: "
                         f"{BENCHMARK}")
    print(f"[stress] benchmark has {len(bench)} sessions", flush=True)

    # One pass over the price files; the windows share it.
    closes: dict = {}
    missing = []
    for member in members:
        file = DAILY / f"{member['symbol'].lower()}.csv"
        series = read_closes(file)
        if series:
            closes[member["symbol"]] = series
        else:
            missing.append(member["symbol"])
    print(f"[stress] {len(closes)} price files read, {len(missing)} absent",
          flush=True)

    # The index series begins 2012-02-21, so 2008 has no benchmark. The
    # constituent files go back to 1995, so the window itself is reachable;
    # what is missing is the line to compare against, and that is said on
    # the surface rather than silently dropping the worst crash in the
    # record or quietly substituting a different index.
    calendar = set()
    for series in closes.values():
        calendar |= series.keys()

    windows = []
    for key, start, end, title, note in WINDOWS:
        lo, hi = date.fromisoformat(start), date.fromisoformat(end)
        sessions = sorted(d for d in bench
                          if lo <= date.fromisoformat(d) <= hi)
        benchmark_missing = None
        if len(sessions) < 5:
            sessions = sorted(d for d in calendar
                              if lo <= date.fromisoformat(d) <= hi)
            benchmark_missing = (
                "The NIFTY 500 index series in this repository begins "
                "2012-02-21, so there is no benchmark to compare against "
                "for this window. The instrument prices are complete.")
        if len(sessions) < 5:
            print(f"[stress] {key}: only {len(sessions)} sessions; skipped",
                  flush=True)
            continue
        bench_path = None if benchmark_missing else path_through(bench,
                                                                 sessions)
        paths, covered = {}, 0
        for symbol, series in closes.items():
            track = path_through(series, sessions)
            if track is not None:
                paths[symbol] = track
                covered += 1
        bench_move = (bench_path[-1] / 10000 - 1.0) if bench_path else None
        windows.append(dict(
            key=key, title=title, note=note,
            start=sessions[0], end=sessions[-1], sessions=len(sessions),
            # Month labels only: the chart needs an axis, not 104 date
            # strings per window repeated in the payload.
            labels=[d[:7] for d in sessions],
            benchmark=dict(label="NIFTY 500", path=bench_path,
                           unavailable=benchmark_missing,
                           total_return=round(bench_move, 5)
                           if bench_move is not None else None,
                           trough=round(min(bench_path) / 10000 - 1.0, 5)
                           if bench_path else None),
            covered=covered, of=len(members), paths=paths))
        shown = (f"{bench_move * 100:+.1f}%" if bench_move is not None
                 else "no benchmark for this window")
        print(f"[stress] {key}: {len(sessions)} sessions, {covered}/"
              f"{len(members)} instruments, benchmark {shown}", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    payload = dict(
        windows=windows,
        sectors={m["symbol"]: m["sector"] for m in members if m["sector"]},
        names={m["symbol"]: m["name"] for m in members if m["name"]},
        provenance=dict(
            built_at=datetime.now(timezone.utc).isoformat(),
            seconds=round((datetime.now(timezone.utc)
                           - started).total_seconds(), 1),
            source="vendor/eod2/src/eod2_data/daily/*.csv",
            benchmark=str(BENCHMARK.relative_to(ROOT)).replace("\\", "/"),
            constituents=len(members), price_files=len(closes),
            basis=("closing prices indexed to 1.0 at each window's first "
                   "session and expressed in basis points, so 10000 is "
                   "unchanged and 6200 is a 38% fall; EQ series only"),
            caveat=("A record of what these instruments did between two past "
                    "dates. Not a forecast, and not evidence of predictive "
                    "skill.")))
    target = OUT / "windows.json"
    target.write_text(json.dumps(payload, separators=(",", ":")),
                      encoding="utf-8")
    size = target.stat().st_size / 1_000_000
    print(f"[stress] wrote {len(windows)} windows to {target} "
          f"({size:.1f} MB) in {payload['provenance']['seconds']}s",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
