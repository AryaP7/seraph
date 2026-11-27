# FR14 detector flags vs portfolio sectors — findings and one proposal

**Status: awaiting owner approval.** Nothing in §4 has been applied to the
code. The diagnostics in §5 *have* been applied, because they only report what
is already true and change no flag.

Raised by: redesigned-frontend session, 2026-10-26.
Evidence: research DB `daily_prices` on **2026-10-23** (2,706 symbols, latest
completed session), the 12-holding test portfolio in `fixtures/test_portfolio.py`
(invented ownership, real symbols), and the FR14 baskets in
`seraph/ingestion/hawkes_universe.py`.

---

## 1. The defect

`portfolio_overlay` (FR43) decides whether a holding is exposed by matching the
holding's **sector string** against the keys of the FR14 micro-flag mapping:

```python
"flag":    flags.get(sector, "none"),
"covered": sector in flags,
```

The two sides speak different languages and can never meet:

| side | vocabulary | example values |
|---|---|---|
| FR14 micro-flags | detector names | `steel`, `aluminium`, `auto_components`, `pharmaceuticals`, `solar` |
| portfolio holdings | NSE macro-sectors | `METALS & MINING`, `FINANCIAL SERVICES`, `HEALTHCARE`, `INFORMATION TECHNOLOGY` |

Measured on the test portfolio with the real flag artefact present:

```
flags present : True   ['steel']
overlap       : []
addressable   : False
exposedPct    : 0.0
uncoveredPct  : 100.0
```

`exposedPct` is **0.0 with a live flag raised on steel, while the portfolio
holds TATASTEEL.** The number is arithmetically correct and, shown on its own,
says the opposite of the truth: it reads as "nothing is exposed" when it means
"nothing was looked at".

## 2. Where an authoritative sector table does and does not exist

I looked before proposing anything.

**Not in the repo.** The only `sector`-bearing columns in the research DB are
`user_portfolio.sector` (whatever the user's own CSV said),
`hawkes_output.sector_microflag` (the detector's *output*, not an input),
`tariff_events.sectors_affected` and `macro_covariates.g_t_sector_weighted`.
No symbol → sector table exists. `artefacts/flow_raw/nse_ind_close_all_*.csv`
is NSE's Index Close All report — index-level OHLC, **not** constituent
membership. `vendor/eod2/src/data/sectors.csv` is a 35-line list of index
*names*. Before this work, the NSE industry vocabulary appeared nowhere in the
repo except my own test fixture.

**But NSE publishes one.** `ind_nifty500list.csv` on `nsearchives.nseindia.com`
carries a per-symbol `Industry` column — NSE's own macro-sector vocabulary,
501 symbols across 20 industries. That is now ingested (§6) and is what §3's
evidence is measured against. It is authoritative *for classification*; §3 is
about why it is still the wrong key for FR14.

## 3. Why mapping NSE industries to detectors would be wrong — measured

The detectors are **narrower than** NSE industries and are not nested
one-to-one. This is no longer an argument from inspection: below is what an
industry→detector map would actually do, computed against NSE's real
constituent list.

| detector | basket | an industry-map would flag | wrongly caught | example false positives |
|---|---|---|---|---|
| `steel` | 4 | 20 | **16** | HINDALCO, HINDZINC, HINDCOPPER, GMDCLTD |
| `aluminium` | 3 | 20 | **17** | JSWSTEEL, JINDALSTEL, JSL, GRAVITA |
| `auto_components` | 5 | 40 | **36** | BAJAJ-AUTO, APOLLOTYRE, ASHOKLEY, CEATLTD |
| `pharmaceuticals` | 6 | 44 | **38** | APOLLOHOSP, ASTERDM, BIOCON, ALKEM |
| `solar` | 4 | 70 | **68** | ABB, ASTRAL, AIAENG, APLAPOLLO |

**174 symbols would be flagged where the detectors measure 22.**

Three findings make this fatal, not merely imprecise:

1. **`steel` and `aluminium` become indistinguishable.** All seven basket
   members of both sit in the single industry `Metals & Mining`. An
   industry-keyed map cannot tell them apart: a flag raised on steel would
   light up HINDALCO and HINDZINC, and a flag on aluminium would light up
   JSWSTEEL and JINDALSTEL. The mapping is not lossy — it is **non-functional**.
2. **OEMs would absorb a component-supplier signal.** The `auto_components`
   basket is five suppliers; the industry holds 40 names including the
   carmakers. BAJAJ-AUTO would be reported as exposed to a tariff measured on
   MOTHERSON and BHARATFORG. **MARUTI in the test portfolio is this case.**
3. **Hospitals would absorb a drug-tariff signal.** `pharmaceuticals` is six
   manufacturers; `Healthcare` holds 44 including APOLLOHOSP and ASTERDM.

`solar` is the clearest case of all: 2 of its 4 members (WEBELSOLAR,
BORORENEW) are not in the Nifty 500 at all, and the 2 that are (SUZLON,
INOXWIND) are classified `Capital Goods` alongside ABB and ASTRAL. Mapping
that industry across would flag 68 unrelated engineering firms.
`hawkes_universe.py` already says it: solar is the basket no index covers.

So the answer to "symbol→industry map, many-to-many industry→detector map, or
both?" is: **the industry map is worth having for presentation (§6), and is
the wrong key for FR14.** A many-to-many industry→detector map is the wrong
shape because the detectors are not defined over industries at all — and as
(1) shows, two of them are not even separable in that vocabulary.

## 4. Proposal (needs approval — NOT applied)

**Match on symbol membership, which is the detectors' own definition of
themselves.** FR14 detectors are not an abstract taxonomy; they are explicit
baskets of named NSE symbols, with a reverse lookup that the Hawkes ingestion
path already uses:

```python
# seraph/ingestion/hawkes_universe.py
TARIFF_SECTOR_BASKET: dict[str, tuple[str, ...]] = {
    "steel": ("TATASTEEL", "JSWSTEEL", "SAIL", "JINDALSTEL"),
    ...
}
def sector_of(symbol: str) -> str | None: ...
```

A holding is within a detector's scope **iff its symbol is in that detector's
basket**. This introduces no new classification rule and invents no mapping —
it reads the definition the detector already carries. It is also exactly as
narrow as the measurement: a flag on `steel` would reach TATASTEEL, and reach
nothing the detector did not measure.

**The change:** in `portfolio_overlay`, derive each holding's flag key from
`sector_of(holding.symbol)` rather than from `holding.sector`; a holding whose
symbol is in no basket stays `covered: False` and keeps landing in
`uncoveredPct`, as now.

**Effect on the test portfolio** — from meaningless to measurable:

| | today (sector match) | proposed (symbol match) |
|---|---|---|
| holdings in detector scope | 0 of 12 | **2 of 12** (SUNPHARMA → `pharmaceuticals`, TATASTEEL → `steel`) |
| value in detector scope | 0.00% | **8.97%** (SUNPHARMA 8.56%, TATASTEEL 0.41%) |
| `uncoveredPct` | 100.0 | **91.03** |
| with the live `steel` flag | `exposedPct` 0.0, unmeasurable | TATASTEEL flagged amber, `exposedPct` 0.41% of a 8.97%-covered book |

### Coverage this buys, stated plainly

- 5 detectors, **22 distinct symbols**, no symbol in two baskets.
- All 22 are present in the 2026-10-23 price corpus — nothing is unpriceable.
- **2,684 of 2,706 corpus symbols (99.2%) are in no basket.** For a diversified
  Indian portfolio, most value will sit outside detector scope and must keep
  reporting as *unknown*, never as *clear*. This proposal does not widen
  coverage; it stops the 0.8% that is covered from being reported as 0%.

### Ambiguous cases I am not resolving

1. **`HINDZINC` sits in the `aluminium` basket.** Hindustan Zinc is a zinc
   producer; National Aluminium (also in the basket) is aluminium. Whether a
   zinc producer belongs in an aluminium tariff detector is a research
   question. Flagged, not touched.
2. **`SUZLON` and `INOXWIND` sit in the `solar` basket.** Both are wind-turbine
   manufacturers. The basket name says solar.
3. **`BORORENEW`** (Borosil Renewables) makes solar glass — upstream of module
   assembly. In scope or not is a judgement.
4. **OEM vs supplier for `auto_components`** — see §3. The current basket
   draws the line at suppliers. Worth confirming that is intended.

### Unmapped instruments

Anything not in the 22: the whole financial sector, IT, FMCG, energy, capital
goods, and 10 of the 12 test holdings (AXISBANK, HDFCBANK, ICICIBANK, INFY,
ITC, LT, MARUTI, RELIANCE, SBIN, TCS — 91.03% of value). These are **not
zero-exposure**; they are outside what FR14 measures. A non-equity instrument
(ETF, bond, cash) is likewise unmapped and must not be silently treated as
covered.

### The basket's own caveat, carried forward

`hawkes_universe.py` states that the basket "needs team confirmation before
results are reported", is "a defensible starting selection, not an
authoritative taxonomy", and should be replaced by NSE sectoral index
membership once that is ingested. **Coverage computed from it is provisional
too.** Approving §4 approves the *linkage mechanism*; it does not ratify the
basket contents, which still want the team's / Dr. Satisha's sign-off before
any FR14 exposure figure appears in the report.

## 5. Applied already (no methodological change)

These only make the existing truth visible, so they did not wait for approval.

- **`detector_coverage(holdings)`** in `seraph/decision_support/portfolio_quality.py`
  — reports symbol-level scope as a diagnostic, carrying `applied: False` and
  the basket caveat. Changes no flag.
- **`exposure_state(overlay_value, coverage)`** — returns one of three states
  and, crucially, a `display` field that is **`None` whenever the figure is not
  a measurement**:

  | state | means | `display` |
  |---|---|---|
  | `measured` | every holding sits in covered scope; `exposedPct` is a real share | the number |
  | `partial` | some value covered, the rest neither flagged nor cleared | the number, with the covered share |
  | `no_coverage` | nothing the detectors cover; **no exposure figure exists** | **`None`** |

  A view that renders `display` *cannot* print a misleading 0%, because in the
  `no_coverage` state there is no number to print — it has to render the
  headline instead. This is the guard requested while §4 is unapproved.

`portfolio_overlay` itself is unchanged. It already distinguished
covered-and-clear from not-covered (`covered`, `uncoveredPct`,
`PARTIAL_COVERAGE`); what was missing was a matching key that could ever be
satisfied, and a presentation that refuses to be misread.

## 6. Applied already — sector enrichment for imports

`seraph/ingestion/nse_sectors.py` (C2) reads NSE's published constituent list
and fills in a **blank** sector on imported holdings. This needed no approval:
it uses NSE's own classification for the purpose NSE publishes it for, and it
decides no flag.

- **The gap it closes.** Only the CSV path carries a sector. PDF and Kite
  holdings carry none, so every such holding became `unclassified` and the
  FR43 `bySector` breakdown collapsed to a single 100% bucket.
- **Measured on the PDF path** (12 holdings, prices 2026-10-23): before, one
  bucket at 100% `unclassified`; after, 8 real industries — Financial Services
  49.25%, Information Technology 14.02%, Healthcare 8.56%, FMCG 8.42%,
  Automobile and Auto Components 7.33%, Construction 7.14%, Oil Gas 4.86%,
  Metals & Mining 0.41%. 12 enriched, 0 unmatched.
- **A declared sector is never overwritten.** On the CSV path 0 rows were
  enriched and the one genuine disagreement was reported rather than silently
  corrected: the fixture said `LT = CAPITAL GOODS`, NSE says `Construction`.
  That is a real error in my fixture, surfaced by the source. Overwriting
  would have hidden it; the `conflicts` list shows both readings and leaves
  the decision to the user.
- **It does not guess.** A symbol outside the constituent list returns `None`
  and stays `unclassified`. With no cache and no network, `industry_map()`
  returns empty with a reason rather than a partial mapping.
- **F1/F2 boundary untouched.** This is market reference data, in the same
  family as the bhavcopy and index-close files beside it. Nothing here reads a
  headline, a sentiment score or an event feed.

Note this *also* bears on §4: with enrichment on, an industry-keyed FR14 map
would now have real industries to over-flag on every import path, which makes
getting the key right more urgent rather than less.

---

## What I need from you

**Approve or reject §4** (symbol-membership matching in `portfolio_overlay`).

If approved, I will also need to know whether the basket contents in §4's
"ambiguous cases" stand as they are for the report, or whether FR14 exposure
should stay out of the report until NSE sectoral index membership is ingested.
