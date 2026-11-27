# C11 — import quality checks the parser cannot make (FR43 inputs).
"""What is wrong with an imported portfolio, stated before it is analysed.

`workspace.parse_holdings` is deliberately **pure** — no database, no
identity, no writes — which is right, and it means two things it cannot do:

* it cannot tell whether a symbol exists in the NSE corpus, because that
  needs the price store;
* it cannot tell a holding that is genuinely worth nothing from one whose
  price was never found.

The second is not hypothetical. `AcceptedRow.to_holding()` reads
``value=self.value or 0.0``, so a row carrying a quantity and no price is
accepted and then valued at **zero**. It then sits in the exposure
calculation at 0.00% and changes nothing, which reads as "this holding
carries no risk" when the truth is "nobody priced it". 40 shares of a real
security are not zero rupees.

This module does not change that coercion — how an unpriced holding should
be treated in an exposure calculation is a scientific decision for the owner,
not a default to be switched quietly. What it does is make the condition
**visible**, so the frontend can say so and the number is read with the
caveat attached.
"""
from __future__ import annotations

import math


def inspect_rows(accepted, *, priced: "set[str] | None" = None) -> dict:
    """Quality findings for a parsed import.

    `accepted` is the `ImportPreview.accepted` list. `priced` is the set of
    symbols the price corpus knows; pass `None` to skip that check rather
    than have it silently pass.

    Returns `{unpriced, unknown, zero_valued, unclassified, checked_symbols}`,
    each a list of symbols, plus a `notes` list naming what was NOT checked.
    """
    unpriced, zero_valued, unclassified, unknown = [], [], [], []
    notes = []

    for row in accepted or ():
        symbol = getattr(row, "symbol", None) or ""
        value = getattr(row, "value", None)
        price = getattr(row, "price", None)
        quantity = getattr(row, "quantity", None)
        sector = getattr(row, "sector", None)

        # No value and no way to derive one: `to_holding()` will make this
        # 0.0, and that zero is an absence wearing a measurement's clothes.
        if value is None and not (quantity is not None and price is not None):
            unpriced.append(symbol)
        elif value == 0:
            # A genuine zero is possible (a fully exited position left in the
            # file) and is NOT the same finding, so it is reported apart.
            zero_valued.append(symbol)

        if not sector:
            unclassified.append(symbol)
        if priced is not None and symbol and symbol not in priced:
            unknown.append(symbol)

    if priced is None:
        notes.append("symbols were not checked against the price corpus; "
                     "an unlisted or mistyped symbol would be accepted")

    return dict(
        unpriced=sorted(set(unpriced)),
        unknown=sorted(set(unknown)),
        zero_valued=sorted(set(zero_valued)),
        unclassified=sorted(set(unclassified)),
        checked_symbols=priced is not None,
        notes=notes,
    )


def summary(findings: dict) -> list[str]:
    """One human sentence per finding, or an empty list when all is well."""
    lines = []
    if findings.get("unpriced"):
        lines.append(
            f"{len(findings['unpriced'])} holding(s) have no price and no way "
            f"to derive one — {', '.join(findings['unpriced'][:6])}. They are "
            f"valued at ZERO in the analysis below, which is a missing price "
            f"shown as a measurement, not a holding that is worth nothing")
    if findings.get("unknown"):
        lines.append(
            f"{len(findings['unknown'])} symbol(s) are not in the price "
            f"corpus — {', '.join(findings['unknown'][:6])}. They were "
            f"accepted at the value supplied in the file; nothing verified "
            f"that they exist")
    if findings.get("zero_valued"):
        lines.append(
            f"{len(findings['zero_valued'])} holding(s) carry an explicit "
            f"value of zero — {', '.join(findings['zero_valued'][:6])}. That "
            f"is a supplied zero, not a missing price")
    if findings.get("unclassified"):
        lines.append(
            f"{len(findings['unclassified'])} holding(s) carry no sector and "
            f"group under UNCLASSIFIED, so no sector flag can reach them")
    lines.extend(findings.get("notes") or [])
    return lines

# --------------------------------------------------------------------------
# turning an import into analysable rows WITHOUT the silent zero
# --------------------------------------------------------------------------
def analysable_rows(accepted, *, sectors=None) -> dict:
    """Split an import into rows safe to analyse and rows that are not.

    `AcceptedRow.to_holding()` reads ``value=self.value or 0.0``. For a row
    carrying a quantity and no price that produces a holding worth zero,
    which then sits in the exposure calculation contributing nothing — a
    missing price wearing a measurement's clothes.

    This does not change that method, because other callers depend on it and
    how an unpriced holding should be treated is the owner's decision. It
    offers the alternative: rows whose value is genuinely known go to
    `rows`, rows whose value is not go to `withheld` with a reason, and the
    caller analyses the first and reports the second.

    `sectors` is an optional `{symbol: sector}` map used to fill a blank
    sector — the enrichment a PDF statement needs, since statements carry no
    sector column. A symbol absent from the map keeps its blank sector and is
    reported as unclassified rather than guessed at.
    """
    rows, withheld = [], []
    for row in accepted or ():
        symbol = getattr(row, "symbol", None) or ""
        value = getattr(row, "value", None)
        price = getattr(row, "price", None)
        quantity = getattr(row, "quantity", None)

        if value is None and quantity is not None and price is not None:
            value = quantity * price
        if value is None:
            withheld.append(dict(
                symbol=symbol, quantity=quantity,
                reason=("no value and no price to derive one. Analysing it "
                        "would require valuing it at zero, which is a "
                        "missing price presented as a measurement")))
            continue

        sector = getattr(row, "sector", None)
        enriched_from = None
        if not sector and sectors:
            looked_up = sectors.get(symbol)
            if looked_up:
                sector = looked_up
                enriched_from = "symbol sector map"

        entry = dict(symbol=symbol, value=float(value),
                     quantity=float(quantity or 0.0),
                     sector=sector or "unclassified")
        if enriched_from:
            entry["sector_source"] = enriched_from
        rows.append(entry)

    return dict(
        rows=rows, withheld=withheld,
        analysed_value=round(sum(r["value"] for r in rows), 2),
        withheld_count=len(withheld),
        note=("withheld rows are excluded from the analysis rather than "
              "valued at zero; the exposure percentages below are shares of "
              "the analysed value, not of the whole file"),
    )

# --------------------------------------------------------------------------
# FR14 flag taxonomy vs portfolio sector taxonomy
# --------------------------------------------------------------------------
def flag_coverage(holdings, flags) -> dict:
    """Can the FR14 flags address this portfolio's sectors at all?

    **The defect this exposes.** `portfolio_overlay` matches a holding's
    sector against the FR14 micro-flag keys by name. The flags are emitted
    by the Hawkes sector detector in its own vocabulary — `aluminium`,
    `auto_components`, `pharmaceuticals`, `solar`, `steel` — while a
    portfolio is classified in NSE macro-sectors such as `FINANCIAL
    SERVICES` or `METALS & MINING`. The two taxonomies do not overlap, so
    every holding reads `covered=False` and `exposedPct` is 0.0 **even when
    flags are present**.

    A 0.0 exposure that means "the detector does not speak about these
    sectors" is indistinguishable, on screen, from one that means "these
    sectors were checked and are clear". This returns the difference.

    Resolving it needs a mapping from NSE macro-sectors to detector
    sectors, and that is a methodological decision — it determines which
    holdings get flagged — so it is reported here, not invented.
    """
    portfolio_sectors = sorted({
        str((h.get("sector") if isinstance(h, dict)
             else getattr(h, "sector", None)) or "unclassified")
        for h in (holdings or ())})
    flag_sectors = sorted(flags or {})

    def norm(name):
        return str(name).strip().lower().replace("&", "and").replace("_", " ")

    overlap = {s for s in portfolio_sectors
               if norm(s) in {norm(f) for f in flag_sectors}}

    addressable = bool(overlap)
    return dict(
        portfolio_sectors=portfolio_sectors,
        flag_sectors=flag_sectors,
        overlap=sorted(overlap),
        addressable=addressable,
        flags_present=bool(flag_sectors),
        reason=(
            "no FR14 flags were available at this decision, so nothing could "
            "be flagged" if not flag_sectors else
            "the FR14 flag taxonomy and this portfolio's sector taxonomy do "
            "not overlap, so no holding can be matched to a flag however the "
            "market behaves. An exposure of 0% here means the detector does "
            "not speak about these sectors — NOT that they were checked and "
            "found clear" if not addressable else
            "the taxonomies overlap; exposure percentages are meaningful for "
            "the overlapping sectors"),
    )

# --------------------------------------------------------------------------
# FR14 detector coverage, by the detector's own definition
# --------------------------------------------------------------------------
#: The three things an exposure number can mean. `portfolio_overlay` already
#: carries the raw material for this distinction (`coveredPct`/`uncoveredPct`);
#: what it does not carry is a refusal to be read as a measurement when it is
#: not one, which is what `exposure_state` below adds.
EXPOSURE_STATES = ("measured", "partial", "no_coverage")


def detector_coverage(holdings) -> dict:
    """Which holdings an FR14 detector is even **defined over**.

    `flag_coverage` above compares the two *taxonomies* and finds they do not
    meet. This answers the narrower question that actually has an answer: the
    FR14 detectors are not an abstract vocabulary needing a translation table,
    they are **explicit baskets of named NSE symbols** — `TARIFF_SECTOR_BASKET`
    in `seraph/ingestion/hawkes_universe.py`, with a reverse lookup
    `sector_of(symbol)` the Hawkes ingestion path already uses. A holding is
    within a detector's scope if, and only if, its symbol is in that
    detector's basket. That is the detector's own definition of itself, so
    reading it here invents nothing.

    **This is diagnostic and does not change any flag.** `portfolio_overlay`
    still matches on sector name, so nothing here alters which holdings are
    reported as exposed. Switching the overlay's matching key from sector name
    to basket membership would change which holdings get flagged, and that is
    a methodological decision — it is proposed in
    `docs/FR14-PORTFOLIO-TAXONOMY.md`, not applied here. `applied: False` in
    the returned dict records that.

    Carries the basket's own caveat forward: the module that defines it says
    it "needs team confirmation before results are reported" and is "a
    defensible starting selection, not an authoritative taxonomy". Coverage
    computed from a provisional basket is itself provisional.
    """
    try:
        from seraph.ingestion.hawkes_universe import (
            TARIFF_SECTOR_BASKET, sector_of)
    except ImportError as exc:                              # pragma: no cover
        return dict(available=False, applied=False,
                    reason=f"the FR14 detector baskets are unreadable: {exc}")

    rows = []
    for h in (holdings or ()):
        symbol = str((h.get("symbol") if isinstance(h, dict)
                      else getattr(h, "symbol", "")) or "").strip().upper()
        raw = (h.get("value") if isinstance(h, dict)
               else getattr(h, "value", None))
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = None
        rows.append((symbol, value, sector_of(symbol)))

    # Shares are of the value that could be sized. A holding with no value is
    # counted in neither share and reported separately — the same rule
    # `analysable_rows` applies, for the same reason.
    sizeable = math.fsum(v for _, v, _ in rows if v is not None)
    unvalued = sorted({s for s, v, _ in rows if v is None})

    def share(selected):
        if sizeable <= 0.0:
            return None
        return 100.0 * math.fsum(
            v for s, v, d in rows if v is not None and selected(d)) / sizeable

    within = sorted(
        (dict(symbol=s, detector=d, valuePct=(
            None if sizeable <= 0.0 or v is None else 100.0 * v / sizeable))
         for s, v, d in rows if d is not None),
        key=lambda r: (r["detector"], r["symbol"]))
    outside = sorted({s for s, _, d in rows if d is None and s})

    return dict(
        available=True,
        applied=False,
        detectors=sorted(TARIFF_SECTOR_BASKET),
        basket_size={k: len(v) for k, v in sorted(TARIFF_SECTOR_BASKET.items())},
        within=within,
        outside=outside,
        withinPct=share(lambda d: d is not None),
        outsidePct=share(lambda d: d is None),
        unvalued=unvalued,
        caveat=("the FR14 baskets are marked in their own module as needing "
                "team confirmation before results are reported — a defensible "
                "starting selection, not an authoritative taxonomy. Coverage "
                "read from them is provisional too"),
        note=("coverage by the detector's own symbol membership. Diagnostic "
              "only: portfolio_overlay still matches on sector name, so this "
              "changes no flag. See docs/FR14-PORTFOLIO-TAXONOMY.md"),
    )


def exposure_state(overlay_value, coverage=None) -> dict:
    """Say which of the three things this portfolio's `exposedPct` means.

    `exposedPct` is a share of portfolio value sitting in amber-flagged
    sectors. When the flag source covers nothing the portfolio holds, that sum
    is 0.0 — arithmetically correct and, printed on its own, a lie: it reads
    as "nothing is exposed" when it means "nothing was looked at".

    Returns `state` (one of `EXPOSURE_STATES`) and `display` — the number a
    renderer may print, which is **`None` whenever the figure is not a
    measurement**. A view that prints `display` cannot show a misleading 0%,
    because there is no 0% to show; it has to render the `headline` instead.
    """
    value = overlay_value or {}
    exposed = value.get("exposedPct")
    uncovered = value.get("uncoveredPct")
    if uncovered is None:
        uncovered = 0.0 if value.get("coveredPct") is None else \
            100.0 - float(value["coveredPct"])
    uncovered = float(uncovered)

    if uncovered >= 100.0 - 1e-9:
        state = "no_coverage"
        headline = ("not measured — the FR14 detectors do not cover any "
                    "holding in this portfolio, so no exposure figure exists. "
                    "This is not an exposure of zero")
    elif uncovered > 1e-9:
        state = "partial"
        headline = (f"partially measured — {100.0 - uncovered:.1f}% of value "
                    f"sits in sectors the detectors cover; the remaining "
                    f"{uncovered:.1f}% is neither flagged nor cleared")
    else:
        state = "measured"
        headline = ("measured — every holding sits in a sector the detectors "
                    "cover" + (", and none is flagged"
                               if not exposed else ""))

    out = dict(
        state=state,
        headline=headline,
        display=(None if state == "no_coverage" else exposed),
        exposedPct_raw=exposed,
        uncoveredPct=uncovered,
        measurable=state != "no_coverage",
    )
    if coverage and coverage.get("available"):
        # The symbol-level reading, when the caller computed it, so a view can
        # say *why* coverage is missing rather than only that it is.
        out["within_detector_symbols"] = [r["symbol"] for r in coverage["within"]]
        out["outside_detector_count"] = len(coverage["outside"])
    return out


def concentration(overlay_value) -> dict:
    """How concentrated the portfolio is, from the shares the overlay found.

    This is **descriptive arithmetic on the values the user supplied**, not a
    risk model and not a measurement of the market: the shares come from
    `portfolio_overlay`'s `byHolding`/`bySector`, which are value divided by
    total value. It therefore survives the case `exposure_state` exists for —
    no FR14 coverage at all — because nothing here consults a flag. A user
    whose exposure cannot be measured can still be told that 48% of their
    book is in one sector.

    No threshold is applied and no verdict is returned. "Concentrated" is a
    judgement that depends on a mandate this system does not know, so the
    shares are reported and the reader draws the line.

    `hhi` is the Herfindahl-Hirschman index on value shares, in [0, 1]: the
    sum of squared shares, 1 for a single position and 1/n for n equal ones.
    `effectivePositions` is its reciprocal — the number of equally-sized
    positions that would be this concentrated, which is the form that reads
    without knowing what an HHI is.
    """
    value = overlay_value or {}
    holdings = list(value.get("byHolding") or ())
    sectors = list(value.get("bySector") or ())
    if not holdings:
        return dict(available=False,
                    reason=("no per-holding shares to measure; the overlay "
                            "returned none, so there is nothing to apportion"))

    shares = sorted((float(h.get("exposurePct") or 0.0) for h in holdings),
                    reverse=True)
    hhi = math.fsum((s / 100.0) ** 2 for s in shares)
    sector_shares = sorted(
        ((str(s.get("sectorId") or "UNCLASSIFIED"), float(s.get("pct") or 0.0))
         for s in sectors), key=lambda kv: -kv[1])
    top_holding = max(holdings, key=lambda h: float(h.get("exposurePct") or 0.0))

    return dict(
        available=True,
        positions=len(holdings),
        topHoldingSymbol=str(top_holding.get("symbol") or ""),
        topHoldingPct=round(float(top_holding.get("exposurePct") or 0.0), 4),
        top3Pct=round(math.fsum(shares[:3]), 4),
        top5Pct=round(math.fsum(shares[:5]), 4),
        hhi=round(hhi, 6),
        effectivePositions=(round(1.0 / hhi, 2) if hhi > 0 else None),
        sectors=len(sector_shares),
        topSectorId=(sector_shares[0][0] if sector_shares else None),
        topSectorPct=(round(sector_shares[0][1], 4) if sector_shares else None),
        basis=("value shares of the supplied holdings at the stated market "
               "date; descriptive, with no threshold applied and no flag "
               "consulted"),
    )
