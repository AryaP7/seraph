# C2 — Ingestion: instrument → NSE industry reference data (supports FR43).
"""NSE's own published industry classification for a symbol.

**Why this exists.** A portfolio arrives from a CSV, a broker PDF or a Kite
holdings call. Only the CSV path carries a sector at all, and that one is
whatever the person who wrote the file typed — nothing validates it. The PDF
and Kite paths carry none, so every holding from them lands in
`portfolio.UNCLASSIFIED` and the FR43 `bySector` breakdown collapses into one
bucket. This module supplies the missing classification from the source that
is entitled to define it.

**The source.** NSE publishes the constituent list for each of its indices as
a CSV with a per-symbol `Industry` column — its own macro-sector vocabulary
(`Financial Services`, `Metals & Mining`, `Healthcare`, …). For the Nifty 500
that is 501 symbols across 20 industries, which is the right breadth here
because FR52 already builds SERAPH's universe as the NSE top 500: a holding
outside it is outside what the rest of the system models too.

This is **F1 reference data** — the shape of the market, in the same family as
the bhavcopy and the index close file next to it. It is not an F2 news input
and nothing here reads a headline, a sentiment score or an event feed, so the
F1/F2 boundary is untouched.

**What it will not do.** It does not guess. A symbol absent from the
constituent list comes back `None` and must stay `UNCLASSIFIED` downstream —
an unclassified holding is a known unknown, and inventing a plausible sector
for it would put a fabricated label into an exposure breakdown. It also does
not fabricate availability: with no cache and no network, `industry_map()`
returns an empty mapping and says why, rather than part of an answer.

**What it is not for.** An NSE industry is *broader* than an FR14 tariff
detector, so this must not be used to decide FR14 exposure — mapping industry
to detector would flag 174 symbols where the detectors measure 22, and would
make `steel` and `aluminium` indistinguishable because both sit in `Metals &
Mining`. See `docs/FR14-PORTFOLIO-TAXONOMY.md`. Use
`hawkes_universe.sector_of` for detector scope; use this for presentation.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

#: All SERAPH timestamps are IST and explicit.
IST = timezone(timedelta(hours=5, minutes=30))

ROOT = Path(__file__).resolve().parents[2]

#: Cached beside the other raw NSE artefacts, so a re-run costs no request and
#: the provenance record `_Fetcher` writes sits with its siblings.
DEFAULT_CACHE_DIR = ROOT / "artefacts" / "nse_reference"

#: NSE's index constituent lists. Nifty 500 first: it is the broadest list
#: that matches FR52's universe. The others are narrower subsets of it and are
#: only consulted to fill a gap, newest-published wins on conflict.
CONSTITUENT_URL = (
    "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv")
REFERER = "https://www.nseindia.com/"

#: A real Nifty 500 list carries ~500 rows. A file with a handful is a
#: placeholder, an error page saved as CSV, or a different product — it would
#: parse cleanly and silently classify almost nothing.
MIN_PLAUSIBLE_ROWS = 400

#: The columns NSE actually ships. Checked rather than assumed: a layout change
#: that dropped `Industry` would otherwise classify every holding as unknown
#: and look like a portfolio of unlisted names.
REQUIRED_COLUMNS = ("Symbol", "Industry")

#: Values that mean "nobody said", not "the sector is ". `portfolio.UNCLASSIFIED`
#: is the sentinel `workspace.AcceptedRow.to_holding()` substitutes for a
#: missing sector, so a holding that has been through that conversion arrives
#: carrying the word rather than a blank. Treating it as a declared sector
#: would make every PDF holding a *conflict* and enrich none of them.
BLANK_SECTORS = frozenset({"", "unclassified", "unknown", "none", "n/a", "-"})


class SectorSourceUnavailable(RuntimeError):
    """The classification could not be read. Carries why, for the UI to show."""


def parse_constituents(text: str) -> dict[str, str]:
    """`{SYMBOL: Industry}` out of an NSE constituent CSV.

    Pure: no network, no cache, no clock — so the parsing is testable against a
    fixture without reaching NSE.
    """
    reader = csv.DictReader(io.StringIO(text))
    names = [c.strip() for c in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in names]
    if missing:
        raise SectorSourceUnavailable(
            f"NSE constituent CSV is missing {missing}; header was {names}. "
            f"Nothing is classified from a file we cannot read")

    out: dict[str, str] = {}
    for row in reader:
        symbol = str(row.get("Symbol") or "").strip().upper()
        industry = str(row.get("Industry") or "").strip()
        if symbol and industry:
            out[symbol] = industry

    if len(out) < MIN_PLAUSIBLE_ROWS:
        raise SectorSourceUnavailable(
            f"NSE constituent CSV carried only {len(out)} usable rows, below "
            f"the {MIN_PLAUSIBLE_ROWS} a real list has. Treating it as "
            f"truncated rather than classifying from a partial file")
    return out


def industry_map(
    *,
    cache_dir: Path | None = None,
    refresh: bool = False,
    allow_network: bool = True,
) -> dict:
    """Load `{SYMBOL: Industry}`, from cache when warm.

    Returns `{available, industries, count, source, detail}`. `available` is
    `False` with a `detail` when the list could not be had — the caller shows
    that reason instead of an unclassified portfolio that looks classified.

    `allow_network=False` makes this cache-only, which is what a dashboard
    render wants: a page load must not block on NSE.
    """
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    name = "ind_nifty500list.csv"
    cached = cache_dir / name

    if not allow_network and not cached.exists():
        return dict(
            available=False, industries={}, count=0, source=str(cached),
            detail=("no cached NSE constituent list and network lookups are "
                    "off for this call; holdings stay unclassified"))

    try:
        if cached.exists() and not refresh:
            text = cached.read_text(encoding="utf-8", errors="replace")
            source = str(cached)
        else:
            from seraph.ingestion.macro_client import _Fetcher
            cache_dir.mkdir(parents=True, exist_ok=True)
            text = _Fetcher(cache_dir, refresh=refresh, gap_s=0.0).get(
                CONSTITUENT_URL, name, referer=REFERER)
            source = CONSTITUENT_URL
        industries = parse_constituents(text)
    except SectorSourceUnavailable as exc:
        return dict(available=False, industries={}, count=0,
                    source=str(cached), detail=str(exc))
    except Exception as exc:                                # noqa: BLE001
        # Transport, DNS, a block: all the same answer to the caller, which is
        # "unclassified, and here is why" rather than a half-filled mapping.
        return dict(
            available=False, industries={}, count=0, source=CONSTITUENT_URL,
            detail=(f"could not read NSE's constituent list "
                    f"({type(exc).__name__}: {exc})"))

    return dict(available=True, industries=industries,
                count=len(industries), source=source, detail="",
                version=_version(cached, text))


def _version(cached: Path, text: str) -> str:
    """A short, stable identity for the reference data that did a lookup.

    Carried into a saved holding's provenance so a classification can be
    re-derived or disputed later: content hash first, because NSE republishes
    the same path as constituents change, and a path alone would make two
    different lists indistinguishable.
    """
    import hashlib
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]
    stamp = ""
    try:
        if cached.exists():
            stamp = datetime.fromtimestamp(
                cached.stat().st_mtime, tz=IST).date().isoformat()
    except OSError:                                          # pragma: no cover
        stamp = ""
    return f"nse_nifty500:{stamp or 'undated'}:{digest}"


def classify(rows, *, industries: dict[str, str] | None = None, **kwargs) -> dict:
    """Fill in a blank `sector` on holdings that have none.

    **Only blanks are filled.** A sector the import already carried is left
    exactly as it arrived, even where NSE disagrees: overwriting what a
    broker's own statement said would quietly rewrite the user's data, and the
    disagreement is itself worth seeing. Disagreements are reported in
    `conflicts` so a view can show both readings and let the user decide.

    Returns `{rows, enriched, unmatched, conflicts, available, detail}` with
    `rows` a new list — the input is not mutated.
    """
    if industries is None:
        loaded = industry_map(**kwargs)
        if not loaded["available"]:
            return dict(rows=[dict(r) for r in (rows or ())], enriched=[],
                        unmatched=[], conflicts=[], available=False,
                        detail=loaded["detail"])
        industries = loaded["industries"]

    out, enriched, unmatched, conflicts = [], [], [], []
    for row in (rows or ()):
        row = dict(row)
        symbol = str(row.get("symbol") or "").strip().upper()
        declared = str(row.get("sector") or "").strip()
        official = industries.get(symbol)

        if official is None:
            if symbol:
                unmatched.append(symbol)
        elif declared.casefold() in BLANK_SECTORS:
            row["sector"] = official
            enriched.append(dict(symbol=symbol, sector=official))
        elif declared.casefold() != official.casefold():
            conflicts.append(dict(symbol=symbol, declared=declared,
                                  nse=official))
        out.append(row)

    return dict(
        rows=out, enriched=enriched, unmatched=sorted(set(unmatched)),
        conflicts=conflicts, available=True,
        detail=("blank sectors filled from NSE's published constituent list; "
                "declared sectors left as imported, with disagreements "
                "reported rather than overwritten"))
