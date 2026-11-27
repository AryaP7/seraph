# SERAPH console — screen captures, 2026-10-30

Captured at the pane's native 1024x768, 1:1 with no viewport scaling — an
earlier set was taken with a 1600x1000 emulated viewport downscaled into
the pane and was unreadable. From the redesigned console in its **normal
configuration**: real
archive and live stores, `SERAPH_NEWS_WORKER=1`, news channel attached and
acquiring. 1600×1000 viewport. Nothing staged — every number is what the
installation held at capture time.

The portfolio used throughout is `fixtures/test_portfolio.py`: **real NSE
symbols with invented quantities and cost bases**, marked `TEST-INPUT`. Prices
and model outputs are the system's own.

---

### 01 — `01-current-live-csrs.jpg`
**The live reading.** CSRS **0.090 (GREEN)** for session
`2026-10-26T10:05:05+05:30`, with the FR29 95% interval −0.537 to 0.717 and the
dial drawn on an *unfilled* 0–1 scale. Pillar readings beside it: Hawkes
0.1997, RMT 0.2333, Hamilton `—` (structural, `no_data_coverage`).

Note the two honesty mechanisms: the composite is labelled **"LIVE, BUT NOT
PUBLISHABLE AS A CURRENT READING"** with the publication gate's own recorded
reasons (`warmup_incomplete`, bars not known at cutoff), and the pillar panel
states *"Scored: hawkes, rmt. Absent: hamilton (structural). A pillar that
declared an absence is not a zero and is not substituted."*

### 02 — `02-risk-map-globe.jpg`
**The 3D globe console (F2 news intelligence).** Evidenced map nodes with a
documented route, sector observation panels, and the retail news-intelligence
card stating *"0 holding(s) have a documented route from news; 0 mapped
holdings have no current matched event"* — an absence reported rather than
filled in.

### 03 — `03-workspace-holdings-provenance.jpg`
**Portfolio Workspace, holdings in force.** Eleven positions with a
`SECTOR_SOURCE` column: `supplied` where the file carried a sector, `nse` where
it was filled from NSE's published constituent list, `—` where neither did.
`NOTLISTEDXYZ` sits as `unclassified` with no source. Total ₹4,821,800.50.

### 04 — `04-sector-provenance-and-exposure.jpg`
**The most load-bearing capture.** Three things at once:

1. **Sector provenance** — as imported 2, classified from NSE 8,
   unclassified 1, disputed 1; the disputed row shown in full
   (`LT`: file said `CAPITAL GOODS`, NSE says `Construction`) with the file's
   value kept and saved. Reference data identified as
   `nse_nifty500:2026-10-26:31b764a95cc0`.
2. **FR43 exposure refusing to print a number** — *"exposure: not measured …
   the FR14 detectors do not cover any holding in this portfolio, so no
   exposure figure exists. This is not an exposure of zero."* A bare 0% here
   would read as "nothing is exposed" when it means "nothing was looked at".
3. **Concentration**, which *is* measurable from the holdings alone: largest
   holding ICICIBANK 17.35%, top-3 45.47%, top-5 65.61%, HHI 0.119868,
   effective positions 8.34.

### 05 — `05-tradingview-zerodha.jpg`
**External imports, with their real limits on screen.** The TradingView field
states that a watchlist carries no quantities and that TradingView has no
public share URL for portfolios at all; the NSE-symbol extraction is labelled
**unverified**, with the reason. Zerodha is read-only (`GET
/portfolio/holdings`), behind an unticked authorisation box. Below, the RBAC
refusals at retail role for Scenarios and Regulator Cases — enforced by the
backend's `WORKFLOW_ROLES`, not by hiding buttons.

### 06 — not captured

**Pillar internals at regulator role.** Blocked: see the note at the
foot of this file. The view renders correctly; the console could not be
driven to it while the news channel was rebuilding.

<!-- original caption retained for when this is recaptured -->
### 06 (pending) — `06-pillars-regulator.jpg`
**Pillar internals at regulator role.** Hawkes (verified fitted archive,
branching ratio 0.0953), RMT (verified fitted archive, 0.2415), Hamilton
(causal research archive, `NOT_PRODUCTION`, score-eligible **false**). The same
screen at retail reads *"Model internals are not supplied to this role."*

### 07 — `07-historical-2020-replay-fr41.jpg`
**Historical replay, 2020-04-30.** CSRS **0.990 (RED)** with the FR41 overlay —
CSRS against official Nifty 500 returns on two independent y-axes, with the
caption explaining that the two series are not comparable in level and that the
descriptive correlation (0.101) is *"not a validation result and not an
advance-warning claim"*. The "WHY THIS IS NOT A CURRENT READING" panel lists
the four specific reasons.

### 08 — `08-early-warning-unvalidated.jpg`
**FR30 early warning.** NO WARNING — forecast 6.95% below the calibrated
threshold 12.52%, 15-session horizon. The **UNVALIDATED** banner is the point:
*"No advance-warning skill, calibration or economic effect size has been
demonstrated. AMENDMENT-03 measured Pillar 1 at approximately no skill at every
intraday horizon."* Realised history: Brier 0.0634, AUC 0.638, base rate 6.83%,
false episodes/yr 1.01.

### 09 — not captured (pending)

<!-- caption retained -->
### 09 (pending) — `09-signal-feed-news.jpg`
**F2 news channel.** Sourced Federal Register documents with links and
timestamps, each carrying its own evidence state and *"No supported target
impact"* where none is established. Kept structurally separate from the F1
market pillars — no news signal enters the CSRS.

### 10 — not captured (pending)

<!-- caption retained -->
### 10 (pending) — `10-evaluation-preregistered.jpg`
**FR32–FR37 pre-registered evaluation.** Design hash `c2d71ea22ef30ffa…`,
intact: yes. **0 measured cells, 152 unavailable, 152 not publishable** — each
retained with a reason (`insufficient_test_sample`,
`structural_pillar_absence`). The banner refuses a single ranking: *"Tables A,
B and C answer three different questions, are not directly comparable, and must
not be placed in a single ranking."*

### 11 — not captured (pending)

<!-- caption retained -->
### 11 (pending) — `11-installation-health.jpg`
**Installation health.** Worst check failing; 22 ok, 2 stale, 1 failing. The
failing source is named with its error (`mofcom_rare_earth_18_2025`, 63
consecutive failures, SSL handshake failure). Daily schedule and per-check
freshness with explicit ages.

### 12 — `12-exposure-reads-saved-portfolio.jpg`
**The EXPOSURE tab reading the saved snapshot.** Total ₹4,821,800.5,
`exposedPct: 0`, `coveredPct: 0`, `uncoveredPct: 100`, with the per-sector
breakdown each marked `covered: false`. Before the fix this tab reported "No
holdings supplied" while a committed snapshot sat in the store — the screen
contradicting the system's own state.

*Rendering note:* this view is the original console's card and prints raw
JSON. It is correct but unstyled; the Workspace panel (capture 04) is the
designed surface for the same figures.

---

## What these captures do not show

- **A non-zero FR43 exposure.** Not available: the FR14 detectors are defined
  over 22 named symbols, and the fix that would let a flag reach a holding is
  proposed and **awaiting approval** in `docs/FR14-PORTFOLIO-TAXONOMY.md`.
- **A published current CSRS.** The live composite exists and is shown, but the
  publication gate withholds it for `warmup_incomplete`.
- **A verified NSE TradingView import.** The URL handling is verified against
  live pages; NSE symbol extraction is not, and says so on screen.
- **A real Zerodha account.** Never accessed.


---

## Why four captures are missing

While recapturing I found that `news_branch` has regressed from **11.5 s**
(2026-10-26, 2,248-event corpus) to **73.8 s** at regulator role / 36.1 s at
retail (3,792 events). The corpus grew about 18%; the cost grew six-fold, so
the growth is superlinear. The profile points at `news/registry.resolve`
(14.4k to 21.1k calls, but 5.5 s to 38.4 s), 2.27 M `re.search` calls costing
27.3 s, and ~14,000 SQLite connections inside `news/acquisition.observation`
costing 25.9 s for single-row reads.

The effect on the console is that a 74 s rebuild sits behind a 30 s refresh
timer, so it never stops rebuilding: every view is painted as stale and clicks
stop registering. Pillars, Signal Feed, Evaluation and Health could not be
reached.

Mitigated on the console side (the refresh is now paced to twice its measured
cost, and news requests are judged against a 180 s deadline rather than 15 s,
which was shorter than the work and was letting the timer stack a second
rebuild on the first). **The regression itself is not fixed** — it is inside
the F2 extraction and registry resolution, and it needs its own session.

## A note on the stale-element veil

Streamlit paints a dimming overlay over a custom component while a background
rerun is in flight. For these captures that overlay was suppressed in the
browser. No data and no application code was changed by it — it removes a
rendering veil, nothing else.
