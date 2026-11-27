#!/usr/bin/env python3
# C12 — Research-atlas builder for the Quantitative Research Lab (FR39-FR42).
"""Pre-compute what the Research Lab draws, READ-ONLY, into JSON artefacts.

Why an artefact and not a query at render time
----------------------------------------------
The console must open without a database. `prototype_app.store_paths`
already treats its three SQLite stores as independent for exactly this
reason, and `_priced_symbols` swallows every Postgres failure rather than
let a page render block on one. A research workspace that issued a 1000-day
eigendecomposition per page view would reverse that: a cold DB, a held lock
or a slow disk would stop the console opening at all.

So this runs **once, offline, by hand**, and writes JSON that the payload
adapter reads in milliseconds. Missing artefact → the Lab says the atlas has
not been built. It never substitutes a value.

What is real here
-----------------
Everything. There are no synthesised series in this file:

* **Spectra** are `numpy.linalg.eigh` on the correlation matrix that
  `seraph.pillars.rmt.engine._correlation` builds from `daily_prices`, over
  the member list `universe_snapshots` holds for that date. The
  Marchenko-Pastur edges come from the engine's own `mp_bounds` at the
  realised aspect ratio q = T/N (AMENDMENT-02), not at a nominal Q = 2.
* **The Hamilton timeline** is `hamilton_output` exported row for row.
* `rmt_output` is EMPTY in this installation (0 rows, schema present), which
  is why the spectrum is recomputed rather than read. That is recorded in
  the provenance block instead of being papered over.

Nothing is written to any database. The only writes are the JSON files under
`artefacts/research_atlas/`.

    python scripts/build_research_atlas.py              # full atlas
    python scripts/build_research_atlas.py --stride 10  # coarser evolution

The math is imported, never re-implemented: `_correlation` and `mp_bounds`
are the same functions C6 scores with, so a number shown in the Lab is the
number the pillar would produce.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import asyncpg  # noqa: E402

from seraph.pillars.rmt import T_WINDOW, mp_bounds  # noqa: E402
from seraph.pillars.rmt.engine import _correlation  # noqa: E402
from seraph.store.bootstrap import resolve_dsn  # noqa: E402

OUT = ROOT / "artefacts" / "research_atlas"

#: Dates the Lab offers as named spectra. Each is a session the Indian market
#: actually had; the loader snaps to the latest trading day at or before it
#: and records which day it used, so a label can never imply a session that
#: did not trade.
#: `gfc-2008` is deliberately absent. `daily_prices` begins 2005-01-03 and
#: C6 scores on a 1000-session window, so the first window that closes is
#: 2009-01-09 — the 2008 trough cannot be scored at the production window
#: length from this corpus at all. The 2009 entry below spans the crisis
#: instead and says so. Inventing a shorter window for one chart would make
#: that spectrum incomparable with every other date in the atlas.
LANDMARKS = (
    ("gfc-2009", "2009-03-09", "Global financial crisis",
     "The earliest window this corpus can close; it spans the 2008 collapse. "
     "The 2008 trough itself is out of reach — prices begin 2005-01-03 and "
     "the window is 1000 sessions"),
    ("taper-2013", "2013-08-28", "Taper tantrum", "Rupee at a record low"),
    ("calm-2017", "2017-01-02", "Reference session",
     "A quiet cross-section, for contrast"),
    ("ilfs-2018", "2018-09-24", "IL&FS default cascade", "NBFC funding stress"),
    ("covid-2020", "2020-03-23", "COVID-19 crash", "Nifty's 2020 trough"),
    ("tightening-2022", "2022-06-17", "Global tightening cycle",
     "Nifty's 2022 trough"),
    ("latest", None, "Latest closed window",
     "The most recent session the price corpus can score"),
)


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------
async def load_panel(pool):
    """The price panel and membership history, exactly as C6 would see them.

    Mirrors `scripts/compare_rmt_statistics.load` rather than inventing a
    second loader, so a spectrum drawn in the Lab is built from the same
    rows the pillar reads.
    """
    snaps = await pool.fetch(
        "SELECT rebalance_date, members FROM universe_snapshots "
        "ORDER BY rebalance_date")
    snaps = [(s["rebalance_date"], list(s["members"])) for s in snaps]
    if not snaps:
        raise SystemExit("[atlas] universe_snapshots is empty; C3 has not run")
    universe = sorted({s for _, m in snaps for s in m})
    rows = await pool.fetch(
        "SELECT symbol, date, adj_close FROM daily_prices "
        "WHERE date >= '2001-01-01' AND adj_close > 0 AND symbol = ANY($1::text[])",
        universe)
    dates = sorted({r["date"] for r in rows})
    di = {d: i for i, d in enumerate(dates)}
    si = {s: j for j, s in enumerate(universe)}
    px = np.full((len(dates), len(universe)), np.nan)
    for r in rows:
        px[di[r["date"]], si[r["symbol"]]] = float(r["adj_close"])
    return dict(dates=dates, di=di, universe=universe, si=si, px=px,
                snaps=snaps, rows=len(rows))


#: A recognisable large-cap watchlist for the console's market tape. Fixed
#: rather than ranked, because ranking by the largest move would make the
#: tape a selection of the day's extremes and read as more dramatic than
#: the market was. A symbol absent from the corpus is simply skipped.
TAPE_SYMBOLS = (
    "RELIANCE", "HDFCBANK", "TCS", "INFY", "ICICIBANK", "SBIN", "ITC",
    "LT", "AXISBANK", "BHARTIARTL", "KOTAKBANK", "HINDUNILVR", "MARUTI",
    "TATASTEEL", "NTPC", "ONGC", "POWERGRID", "SUNPHARMA",
)


async def load_tape(pool):
    """Real closes for the market tape, from `daily_prices`.

    The console's ticker was a hardcoded JavaScript array —
    `["NIFTY 50","24,812.30",-0.34]` and five more like it — stamped
    FABRICATED PREVIEW and shown on every page. The corpus holds genuine
    adjusted closes for these names, so the tape can simply be true.

    These are individual equities, not index levels, and the artefact says
    so: an index level is not in this corpus and will not be invented.
    """
    rows = await pool.fetch(
        "SELECT symbol, date, adj_close FROM daily_prices "
        "WHERE symbol = ANY($1::text[]) AND adj_close > 0 "
        "  AND date >= (SELECT max(date) - INTERVAL '12 days' FROM daily_prices) "
        "ORDER BY symbol, date",
        list(TAPE_SYMBOLS))
    by_symbol: dict = {}
    for r in rows:
        by_symbol.setdefault(r["symbol"], []).append(
            (r["date"], float(r["adj_close"])))
    tape, as_of = [], None
    for symbol in TAPE_SYMBOLS:
        series = by_symbol.get(symbol) or []
        if len(series) < 2:
            continue
        (d1, c1), (d0, c0) = series[-1], series[-2]
        as_of = max(as_of, d1) if as_of else d1
        tape.append(dict(symbol=symbol, close=round(c1, 2),
                         previous=round(c0, 2),
                         change_pct=round((c1 / c0 - 1.0) * 100, 2)
                         if c0 else None,
                         date=d1.isoformat(), previous_date=d0.isoformat()))
    return dict(
        rows=tape,
        as_of=as_of.isoformat() if as_of else None,
        basis=("adjusted close from daily_prices, against the previous "
               "session in the same series"),
        note=("Individual NSE equities, not index levels. This corpus holds "
              "no index series, so none is shown."))


async def load_hamilton(pool):
    """`hamilton_output`, row for row. The one pillar with a full history here."""
    rows = await pool.fetch(
        "SELECT date, xi_1, xi_2, xi_3, lsd_t, p_hat_22, p_hat_33, "
        "       tau_half_stressed, tau_half_crisis, estimation_uncertainty, "
        "       ar_t, bas_t, rv_t_yz "
        "FROM hamilton_output ORDER BY date")
    out = []
    for r in rows:
        out.append(dict(
            date=r["date"].isoformat(),
            xi=[_f(r["xi_1"]), _f(r["xi_2"]), _f(r["xi_3"])],
            lsd=_f(r["lsd_t"]),
            p22=_f(r["p_hat_22"]), p33=_f(r["p_hat_33"]),
            tau_stressed=_f(r["tau_half_stressed"]),
            tau_crisis=_f(r["tau_half_crisis"]),
            uncertainty=_f(r["estimation_uncertainty"]),
            ar=_f(r["ar_t"]), bas=_f(r["bas_t"]), rv=_f(r["rv_t_yz"])))
    return out


def _f(v):
    """A float, or None. Never a zero standing in for a missing value."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


# --------------------------------------------------------------------------
# spectra
# --------------------------------------------------------------------------
def members_at(snaps, d):
    cur = []
    for rd, m in snaps:
        if rd <= d:
            cur = m
        else:
            break
    return cur


def window_returns(panel, d, members):
    """The (T, N) log-return window C6 would score on `d`, and its columns.

    A column is kept only when every price in the window is finite and
    positive, which is the same admission rule `compare_rmt_statistics`
    uses. Dropping a column changes N and therefore q, so the realised q is
    recorded with every spectrum rather than assumed.
    """
    i = panel["di"][d]
    if i - T_WINDOW < 0:
        return None, []
    block = panel["px"][i - T_WINDOW: i + 1]
    cols, keep = [], []
    for s in members:
        j = panel["si"].get(s)
        if j is None:
            continue
        v = block[:, j]
        if np.isfinite(v).all() and (v > 0).all():
            cols.append(np.diff(np.log(v)))
            keep.append(s)
    if not cols:
        return None, []
    return np.column_stack(cols), keep


def spectrum(returns, members, *, with_vector: bool):
    """One window's spectrum, with the MP edges at its realised q.

    `eigvalsh` when the vectors are not needed: over a thousand strided
    windows that is the difference between a minute and several.
    """
    t_obs, n_sym = returns.shape
    q = t_obs / n_sym
    lam_minus, lam_plus = mp_bounds(q)
    corr, degenerate = _correlation(returns)
    if with_vector:
        ev, evec = np.linalg.eigh(corr)
        ev = ev[::-1]
        v1 = np.asarray(evec[:, ::-1][:, 0], dtype=float)
    else:
        ev = np.linalg.eigvalsh(corr)[::-1]
        v1 = None
    above = ev > lam_plus
    total = float(ev.sum())
    out = dict(
        n=int(n_sym), t=int(t_obs), q=float(q),
        lambda_minus=float(lam_minus), lambda_plus=float(lam_plus),
        lam1=float(ev[0]),
        lam1_share=float(ev[0] / total) if total > 0 else None,
        k_above=int(above.sum()),
        f_t=float(above.sum()) / n_sym,
        signal_mass=float(ev[above].sum()) / n_sym if above.any() else 0.0,
        degenerate_columns=int(degenerate.sum()),
        trace=total)
    if v1 is not None:
        w = v1 ** 2
        # Inverse participation ratio -> participation ratio. PR is the
        # effective number of names carrying the leading mode: 1 means one
        # stock is the market mode, N means every name shares it equally.
        ipr = float((w ** 2).sum())
        out["participation_ratio"] = (1.0 / ipr) if ipr > 0 else None
        order = np.argsort(-w)[:25]
        out["leading_loadings"] = [
            dict(symbol=members[int(k)], weight=float(v1[int(k)]),
                 share=float(w[int(k)]))
            for k in order]
        out["eigenvalues"] = [round(float(x), 6) for x in ev]
    return out


def mp_density(q, lam_minus, lam_plus, points=240):
    """The Marchenko-Pastur density on its own support.

    rho(x) = q * sqrt((lam_plus - x)(x - lam_minus)) / (2 pi x), sigma^2 = 1.
    Evaluated here so the Lab plots the analytic law rather than a smoothed
    copy of the empirical histogram it is meant to be compared against.
    """
    xs = np.linspace(lam_minus, lam_plus, points)
    inner = np.clip((lam_plus - xs) * (xs - lam_minus), 0.0, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        rho = q * np.sqrt(inner) / (2.0 * np.pi * xs)
    rho = np.nan_to_num(rho, nan=0.0, posinf=0.0, neginf=0.0)
    return [[round(float(x), 5), round(float(y), 6)] for x, y in zip(xs, rho)]


# --------------------------------------------------------------------------
async def main(stride: int) -> int:
    started = datetime.now(timezone.utc)
    dsn = resolve_dsn()
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=4)
    try:
        print("[atlas] loading price panel and membership ...", flush=True)
        panel = await load_panel(pool)
        print(f"[atlas] {len(panel['dates'])} sessions, "
              f"{len(panel['universe'])} symbols, {panel['rows']:,} price rows",
              flush=True)
        print("[atlas] exporting hamilton_output ...", flush=True)
        hamilton = await load_hamilton(pool)
        print(f"[atlas] {len(hamilton)} Hamilton days", flush=True)
        print("[atlas] building the market tape ...", flush=True)
        tape = await load_tape(pool)
        print(f"[atlas] {len(tape['rows'])} tape symbols as of "
              f"{tape['as_of']}", flush=True)
        rmt_rows = await pool.fetchval("SELECT count(*) FROM rmt_output")
    finally:
        await pool.close()

    OUT.mkdir(parents=True, exist_ok=True)
    dates = panel["dates"]
    usable = [d for d in dates[T_WINDOW + 1:]]
    if not usable:
        raise SystemExit(f"[atlas] fewer than {T_WINDOW} sessions; nothing to do")

    # ---- named spectra ---------------------------------------------------
    landmarks = []
    for key, target, title, note in LANDMARKS:
        # `None` means "whatever the corpus can currently close", which is
        # the only landmark whose date is not chosen in advance.
        if target is None:
            d = usable[-1]
        else:
            want = date.fromisoformat(target)
            got = [d for d in usable if d <= want]
            if not got:
                print(f"[atlas] {key}: no session at or before {target}; "
                      f"skipped", flush=True)
                continue
            d = got[-1]
        members = members_at(panel["snaps"], d)
        returns, keep = window_returns(panel, d, members)
        if returns is None or returns.shape[1] < 2:
            print(f"[atlas] {key}: window unusable at {d}; skipped", flush=True)
            continue
        spec = spectrum(returns, keep, with_vector=True)
        spec.update(key=key, date=d.isoformat(),
                    requested=target or d.isoformat(), title=title,
                    note=note, members_in_snapshot=len(members),
                    mp_density=mp_density(spec["q"], spec["lambda_minus"],
                                          spec["lambda_plus"]))
        (OUT / f"spectrum-{key}.json").write_text(
            json.dumps(spec, separators=(",", ":")), encoding="utf-8")
        landmarks.append({k: spec[k] for k in (
            "key", "date", "title", "note", "n", "t", "q", "lam1_share", "f_t",
            "lambda_plus", "k_above", "participation_ratio")})
        print(f"[atlas] {key}: {d} N={spec['n']} T={spec['t']} "
              f"q={spec['q']:.2f} lam1_share={spec['lam1_share']:.4f} "
              f"F_t={spec['f_t']:.4f} PR={spec['participation_ratio']:.1f}",
              flush=True)

    # ---- the evolution ---------------------------------------------------
    run = usable[::stride]
    print(f"[atlas] spectral evolution over {len(run)} windows "
          f"(stride {stride}) ...", flush=True)
    evolution = []
    for k, d in enumerate(run):
        members = members_at(panel["snaps"], d)
        returns, keep = window_returns(panel, d, members)
        if returns is None or returns.shape[1] < 2:
            continue
        s = spectrum(returns, keep, with_vector=False)
        evolution.append(dict(
            date=d.isoformat(), n=s["n"], q=round(s["q"], 4),
            lam1_share=round(s["lam1_share"], 6),
            f_t=round(s["f_t"], 6), k_above=s["k_above"],
            signal_mass=round(s["signal_mass"], 6),
            lambda_plus=round(s["lambda_plus"], 5)))
        if k % 50 == 0:
            print(f"[atlas]   {k}/{len(run)} {d}", flush=True)

    finished = datetime.now(timezone.utc)
    provenance = dict(
        built_at=finished.isoformat(),
        seconds=round((finished - started).total_seconds(), 1),
        dsn_host=dsn.rsplit("@", 1)[-1] if "@" in dsn else "local",
        price_rows=panel["rows"], sessions=len(dates),
        symbols=len(panel["universe"]),
        universe_snapshots=len(panel["snaps"]),
        t_window=T_WINDOW, stride=stride,
        hamilton_rows=len(hamilton),
        rmt_output_rows=int(rmt_rows),
        rmt_note=("rmt_output holds 0 rows in this installation, so every "
                  "spectrum here is recomputed with the C6 engine's own "
                  "_correlation and mp_bounds over universe_snapshots "
                  "membership — not read from a stored pillar output."),
        reads=["daily_prices", "universe_snapshots", "hamilton_output"],
        writes=["artefacts/research_atlas/*.json"])

    (OUT / "spectral_evolution.json").write_text(
        json.dumps(dict(stride=stride, series=evolution),
                   separators=(",", ":")), encoding="utf-8")
    (OUT / "hamilton_regimes.json").write_text(
        json.dumps(dict(rows=hamilton), separators=(",", ":")),
        encoding="utf-8")
    (OUT / "market_tape.json").write_text(
        json.dumps(tape, separators=(",", ":")), encoding="utf-8")
    (OUT / "index.json").write_text(
        json.dumps(dict(landmarks=landmarks, provenance=provenance,
                        evolution_points=len(evolution),
                        hamilton_span=[hamilton[0]["date"], hamilton[-1]["date"]]
                        if hamilton else None),
                   indent=1), encoding="utf-8")
    print(f"[atlas] wrote {len(landmarks)} spectra, {len(evolution)} evolution "
          f"points, {len(hamilton)} Hamilton days to {OUT} "
          f"in {provenance['seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stride", type=int, default=5,
                    help="trading days between evolution windows (default 5)")
    args = ap.parse_args()
    raise SystemExit(asyncio.run(main(args.stride)))
