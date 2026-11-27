# Amendment 10 (PROPOSED, awaiting approval) — the native estimation grid must respect declared session structure

**Date:** 2026-10-26
**Status:** **PROPOSED. Not implemented. Production is unmodified.**
**Raised by:** a deep dated Hawkes walk over the recovered corpus produced
**zero** fits in fifty minutes.
**Asks for:** approval of Part B only. Part A is an integration defect against
evidence the repository already holds, and Part C is a bug fix.

No threshold, equation, window length, refit cadence or validation requirement
is changed by anything below. `MIN_WINDOW_OBS` stays 252. FR10's 500-session
horizon stays 500. NFR17 is untouched.

---

## 1. What blocks a historical fit, measured

`NativeHistory.coverage()` refuses a window when

```python
grid_gaps = sum(a.date() == b.date() and b - a != timedelta(minutes=5)
                for a, b in zip(times, times[1:]))
if coverage['incomplete_members'] or coverage['grid_gaps']:
    return dict(fitted=False, reason='Incomplete common native-bar coverage')
```

Five candidates probed directly. The last row is decisive:

| candidate | incomplete_members | grid_gaps | result |
|---|---|---|---|
| 2023-06-30 | 13 | 1 | refused |
| 2023-12-29 | 15 | 1 | refused |
| 2024-03-28 | 3 | 1 | refused |
| 2025-09-30 | 1 | 2 | refused |
| **2026-03-31** | **0** | **1** | **refused** |

Perfect member coverage, refused on one hole in a ~37,000-bin window.

**Refusing is scientifically correct.** FR10 v4 fits a discrete-time process on
a 5-minute lattice; fitting across an interior hole would treat non-adjacent
bins as adjacent and corrupt the lag structure. The defect is not the refusal.
It is that the grid is derived from **bar timestamps alone and never consults
the declared session calendar**, so intervals that are legitimately *outside
trading* are read as missing data.

## 2. The complete irregular-session census

Twelve irregular sessions exist in the 21-year corpus. **Only four are
declared** in `seraph/market_calendar/sessions.py`:

| session | IST range | slots (75 = regular) | dow | nature | declared |
|---|---|---|---|---|---|
| 2019-10-27 | 18:15–19:10 | 12 | Sun | Muhurat | no |
| 2020-03-13 | 09:15–15:25 | 64 | Fri | circuit-breaker halt | no |
| 2020-03-23 | 09:15–15:25 | 64 | Mon | circuit-breaker halt | no |
| 2020-11-14 | 18:15–19:10 | 12 | Sat | Muhurat | no |
| 2021-02-24 | 09:15–11:40 | 30 | Wed | NSE outage, truncated | no |
| 2021-11-04 | 18:15–19:10 | 12 | Thu | Muhurat | no |
| 2022-10-24 | 18:15–19:10 | 12 | Mon | Muhurat | no |
| 2023-11-12 | 18:15–19:10 | 12 | Sun | Muhurat | no |
| 2024-03-02 | 09:15–12:25 | 21 | Sat | DR special_live | **yes** |
| 2024-05-18 | 09:15–12:25 | 21 | Sat | DR special_live | **yes** |
| 2024-11-01 | 18:00–18:55 | 12 | Fri | Muhurat | **yes** |
| 2025-10-21 | 13:45–14:40 | 12 | Tue | Muhurat | **yes** |

Separately, **2022-03-07** is a regular session (74 of 75 slots) with a single
missing 09:30 bin.

### None of it is recoverable, and that was verified at source

Two candidates could plausibly have been acquisition defects. Both were
re-queried read-only through the authorised Kite pipeline:

* **2022-03-07 09:30 IST** — all eight most liquid NSE names return exactly six
  candles, `09:15 09:20 09:25 09:35 09:40 09:45`. No 09:30 candle exists.
* **2021-02-24 afternoon** — RELIANCE, HDFCBANK and INFY each return exactly 30
  candles ending 11:40. No resumption data exists.

**Correction to an earlier over-claim.** I first reported the two
circuit-breaker gaps as "exactly 60 minutes", matching NSE's documented
market-wide procedure of a 45-minute halt plus a 15-minute pre-open call
auction. 60 minutes is the distance between consecutive bar *starts*. The
actual non-trading interval, from the end of the last pre-halt bar to the start
of the first post-halt bar, is **55 minutes** in both cases:

| session | last pre-halt bar ends | first post-halt bar starts | interval |
|---|---|---|---|
| 2020-03-13 | 09:25 | 10:20 | **55 min** |
| 2020-03-23 | 10:00 | 10:55 | **55 min** |

55 minutes is *consistent with* 45 + 15 if the breaker tripped a few minutes
into the 09:20 (resp. 09:55) bar, but that is an inference, not a measurement,
and it is why B2 registers these as `evidence_status="declared"` pending a
dated circular. Nothing was fabricated or interpolated.

### The existing reference series is already affected

`tod_profile` carries **91** slots. Only **75** (09:20–15:30) are supported by
50 or more sessions; the other **16** — 18:05 to 19:15, plus 15:35 — are
supported by **1 to 6 sessions each**.

**All 22 registered fits** contain 2024-11-01 and 2025-10-21 inside their
500-session windows. So each declared "500-session" horizon is in fact 498
regular sessions plus two one-hour evening sessions counted as equals.

To be precise about magnitude rather than alarming: those two sessions supply
**24 of 37,374 bins (0.064%)**, the excitation chain still resets correctly at
each date change, and the likelihood effect is correspondingly small. The fault
is structural, not numerical.

## 3. What each treatment recovers

| treatment | sessions dropped | blocking | earliest window start | fits |
|---|---|---|---|---|
| T0 strict (production today) | 0 | 5 | 2024-05-21 | **21** |
| T1 exclude declared-irregular only | 2 | 3 | 2022-03-08 | **81** |
| **T2 = T1 + boundary at halts** | 2 | 0 | 2019-10-01 | **141** |
| T3 exclude every gap session | 5 | 0 | 2019-10-01 | **141** |

T0's 21 reproduces the 22 actually registered, which validates the model.

**T2 strictly dominates T3.** Both recover 141 fits, but T3 discards
2020-03-13, 2020-03-23 and 2022-03-07 — the most extreme systemic-stress
sessions in the corpus — from a *contagion* model's estimation window, for zero
additional fits. That is avoidable selection bias.

## 4. The proposal

### Part A — integration defect, no approval sought

**A session the calendar declares irregular is not part of the 500 regular
sessions of a Hawkes estimation window.**

`NativeHistory.coverage()` and `PooledStream` must consult
`SessionCalendar.is_special()`. This uses only evidence the repository already
holds. It is not a methodology change: a 12-slot evening Muhurat session and a
21-slot Saturday disaster-recovery systems test are not comparable to a 75-slot
regular session, their time-of-day semantics differ (11:30 on a backup-site
Saturday is not a normal 11:30), and counting them among the 500 misstates the
declared horizon.

### Part B — APPROVAL REQUESTED

**(B1) A post-halt resumption is a session open.**

FR10 v4 already requires "the intensity reset to the time-of-day baseline **at
each session open**". The implementation derives session opens from *date
changes alone*, so it under-implements FR10 rather than FR10 needing amendment.
After a market-wide circuit breaker the exchange re-opens with its own
15-minute pre-open call auction, so the resumption is a session open in the
exchange's own terms. The measured 55-minute non-trading intervals are
consistent with that procedure (see the correction in section 2); the argument
rests on the re-open being a re-open, not on the interval's exact length.

Mechanically this is one additional `True` in an array the estimator already
consumes:

```python
for i in range(counts.size):
    if session_starts[i]:
        exc = 0.0          # reset to mu*ToD(t), AMENDMENT-03 section 4
    lam[i] = base[i] + alpha * exc
    exc = phi * exc + counts[i]
```

It is also the honest claim: nothing is asserted about an interval in which the
market was not trading.

**(B2) Declare the eight undeclared irregular sessions**, with
`evidence_status="declared"` and prose evidence, as `TradingSession` entries.
`windows` is already validated as an ordered disjoint tuple, so a halt day is
representable as a genuine two-window session exactly as the Saturday DR days
already are. `evidence_status` upgrades to
`verified_against_exchange_notice` when dated circulars are held.

**Why this needs your approval and Part A does not:** B1 is an interpretation of
FR10's phrase "session open" on which SPEC and ARCHITECTURE are silent, and
AGENTS.md section 9 says to flag and ask rather than invent. B2 adds declared
data about market history.

### Part C — bug fix, no approval sought

`manifest.n_sessions = int(new_sess[lo:hi + 1].sum())` derives the session
counter and the estimator's segment array from the **same array**. Marking gap
boundaries there would inflate `n_sessions` and silently alter FR10's declared
500-session horizon. The implementation must keep two arrays — `new_sess`
(date changes, for counting) and `new_segment` (for the estimator) — with a
test asserting `n_sessions == window_sessions`.

## 5. Risks, and what is NOT claimed

| risk | assessment |
|---|---|
| look-ahead | none. The gap mask is computed from bars already inside the window; exclusion only ever extends the window **backwards**. Asserted by `exclude_only_extends_backwards`. |
| horizon drift | addressed by Part C and its test. |
| selection bias | **avoided** by preferring boundary treatment over exclusion for halts, so no stress session is discarded. |
| provenance | **unaffected by B1.** `event_hash_of` hashes the count vectors and `input_row_hash` the bar content; neither takes `session_starts`, so stored manifests stay verifiable and `verify_manifest` keeps passing. Exclusion *does* change both hashes, which is a further reason to prefer boundary treatment where a choice exists. |
| point-in-time validity | the special-session registry carries no arrival date, unlike `NativeSessionSchedule` which keys on arrival. For sessions already in the past relative to a candidate this is sound, but the asymmetry is noted rather than hidden. |
| does this make Hawkes publishable? | **No.** 141 fits is still short of `MIN_WINDOW_OBS` 252, and the capacity proof shows 252 is unreachable at cadence 5 regardless (best five-year window in 21 years holds 249). This amendment changes how many genuine fits exist, not whether the warm-up gate passes. |

## 6. Evidence and tests

* `tests/test_hawkes_grid_discontinuities.py` — 5 tests, passing today: the
  reset works at any marked boundary and only ever lowers intensity; the event
  hash ignores segmentation but changes when bars are dropped; the
  counter/segment conflation is pinned so Part C's landing is visible; and an
  overnight boundary is not a gap while an interior hole is.
* The harness in the session scratchpad reuses `PooledStream`, `window()` and
  `fit_discrete_hawkes` unmodified and alters only `session_starts`. Its
  fidelity check reproduces a stored fit before any comparison is believed.

### The measured fit impact

The harness first proves itself. On candidate **2026-10-16**, whose stored fit
was produced today under the same session schedule, `NAIVE` reproduces
production exactly:

| quantity | stored fit | harness NAIVE |
|---|---|---|
| n_bars | 37,179 | **37,179** |
| alpha | 0.08314493077046205 | **0.08314493077046205** |
| phi | 0.5020926663172002 | **0.5020926663172002** |
| MTS (`value`) | 0.20046400104407525 | **0.20046400104407525** |

`validated_against_production: true`, `n_bars_vs_expected: 0`. Everything below
is therefore measured against a faithful reproduction of the production path,
not an approximation of it.

**Control, candidate 2026-10-16 (`grid_gaps = 0`).** BOUNDARY must be a no-op
where there is nothing to fix, and it is — bit for bit:

| treatment | window start | n_bars | gaps | segments | n_sessions | alpha | phi | MTS |
|---|---|---|---|---|---|---|---|---|
| NAIVE | 2024-10-11 | 37,179 | 0 | 500 | 500 | 0.08314493 | 0.50209267 | 0.20046400 |
| **BOUNDARY** | 2024-10-11 | 37,179 | 0 | **500** | 500 | **0.08314493** | **0.50209267** | **0.20046400** |
| EXCLUDE (declared special) | 2024-10-11 | 37,179 | 0 | 500 | 500 | 0.08314493 | 0.50209267 | 0.20046400 |
| REGULAR-ONLY (all 12) | 2024-10-09 | 37,305 | 0 | 500 | 500 | 0.08302652 | 0.50271281 | 0.20042096 |

`control_noop: true`, `boundary_adds_segments: 0`.

**Gap window, candidate 2026-03-31 (`grid_gaps = 1`).**

| treatment | window start | n_bars | gaps | segments | n_sessions | alpha | phi | MTS | llf |
|---|---|---|---|---|---|---|---|---|---|
| NAIVE | 2024-03-22 | 37,293 | 1 | 500 | 500 | 0.09232156 | 0.53934059 | 0.25064370 | -16700.4757 |
| **BOUNDARY** | 2024-03-22 | 37,293 | 1 | **501** | **500** | 0.09234933 | 0.53924989 | 0.25067625 | **-16700.4278** |
| EXCLUDE (declared special) | 2024-03-21 | 37,347 | 0 | 500 | 500 | 0.09241166 | 0.53944657 | 0.25102194 | -16705.6612 |
| REGULAR-ONLY (all 12) | 2024-03-19 | 37,473 | 0 | 500 | 500 | 0.09192057 | 0.54271778 | 0.25158791 | -16776.6706 |

### What these numbers do and do not establish

**The one valid likelihood comparison favours BOUNDARY.** NAIVE and BOUNDARY fit
**identical data** -- the same 37,293 bars -- and differ only in segmentation, so
their log-likelihoods are directly comparable. BOUNDARY is higher:

```
llf(BOUNDARY) - llf(NAIVE) = -16700.4278 - (-16700.4757) = +0.0479
```

That is the expected direction and the point of the change: propagating
excitation across an interval in which the market was not trading is a
mis-specification, and removing it fits the data better.

**EXCLUDE and REGULAR-ONLY llf values are NOT comparable to these.** They use
more bars (37,347 and 37,473), and a log-likelihood over a different sample is
not a model-selection quantity. They are reported for completeness only; the
lower values reflect more data, not worse fit.

**Horizon preserved.** BOUNDARY adds exactly one segment (500 -> 501) while
`n_sessions` stays **500**. This is Part C's property holding: the harness
alters only `session_starts`, never the date-derived counter.

**Parameter sensitivity is small.** Relative change in MTS against NAIVE:

| treatment | gap window | control window |
|---|---|---|
| BOUNDARY | **+0.013%** | 0.000% (exact) |
| EXCLUDE declared special | +0.151% | 0.000% (exact) |
| REGULAR-ONLY (all 12) | +0.377% | **-0.022%** |

So dropping the two Muhurat sessions from a gap-free window moves MTS by
**0.022%**, which confirms the earlier claim that the irregular-session
contamination is **structural rather than numerically material** -- 24 of 37,374
bins. The case for Part A rests on the declared horizon meaning what it says,
not on a large numerical correction.

### A limitation, stated

The only discontinuity reachable for this test is the one inside the
2026-03-31 window, which is the **2024-05-18 Saturday DR session** (a 1h35m
inter-window interval). A window containing a **60-minute circuit-breaker
halt** (2020-03-13, 2020-03-23) cannot be formed until Part A lands, because
such a window is refused today. So the BOUNDARY mechanism is demonstrated and
its direction measured, but its magnitude on a genuine halt window is **not yet
measured**. That measurement is the first thing to run if Part B is approved,
and it should be run before the rebuilt series is used for anything.


## 7. Recommendation

Approve **Part B1** and **Part B2**, implement with **Part A** and **Part C**,
and rebuild the historical reference series. Expected result: **21 -> 141**
genuine point-in-time fits, no stress session discarded, provenance hashes
preserved, and the declared horizon unchanged.

Decline B1 and the honest position is that the Hawkes reference series is capped
at **21-22 observations** by five market discontinuities, of which none are
recoverable — which is a defensible state to be in, but it should be a chosen
one rather than an accident of how `new_sess` happens to be computed.

---

# 8. IMPLEMENTED (2026-10-26) — conditionally approved, all four conditions met

Approved conditionally by the owner with four pre-activation conditions. Each is
discharged below with its evidence. `session_structure` defaults to **False**,
so production is strict until a caller opts in.

## 8.1 What was changed

| file | change |
|---|---|
| `seraph/market_calendar/sessions.py` | `SessionKind` gains `"halted"`. `SPECIAL_SESSIONS` 4 -> 10: five Diwali Muhurat evening sessions and the 2021-02-24 outage (close corrected 15:30 -> **11:45**). New `INTRADAY_HALTS` registry with the three halt days as genuine two-window sessions. |
| `seraph/pillars/hawkes/basket_stream.py` | `new_segment` separated from `new_sess` (**Part C**). `segment_opens` threaded through `build()` and `finish()`. `window()` hands the estimator `new_segment`; `manifest.n_sessions` still counts `new_sess`. |
| `seraph/pillars/hawkes/runtime.py` | `NativeHawkesProducer(session_structure=False)`. `coverage()` gains `exclude_sessions` and `segment_opens`. New `_undeclared_gaps()`: a declared re-open is not a gap, an undeclared hole still is. |
| `scripts/warm_native_hawkes_history.py` | `--session-structure`, off by default. |

A false start worth recording: the first attempt filtered sessions upstream but
the refusal fires inside `coverage()`, which reads rows straight from the store.
`grid_gaps` stayed at 1 and the probe caught it before anything was claimed.

## 8.2 Condition 1 — the actual circuit-breaker windows, verified

Derived from the bars. `intraday_bars.ts` labels a bar START, so a window closes
five minutes after its last bar start:

| session | windows (IST) | non-trading interval |
|---|---|---|
| 2020-03-13 | 09:15-09:25, **10:20**-15:30 | 09:25 -> 10:20 = **55 min** |
| 2020-03-23 | 09:15-10:00, **10:55**-15:30 | 10:00 -> 10:55 = **55 min** |
| 2022-03-07 | 09:15-09:30, **09:35**-15:30 | 5 min (one bar) |
| 2021-02-24 | 09:15-**11:45** (truncated) | n/a, the session simply ends |

This corrected my own earlier "exactly 60 minutes" claim -- see the correction
in section 2.

## 8.3 Condition 2 — point-in-time evidence discipline

Every one of the nine entries carries `evidence_status="declared"`, prose
evidence naming what the corpus shows, and a `corroborating_observation` drawn
from the bars. None claims a dated exchange circular. `evidence_status` upgrades
to `verified_against_exchange_notice` when one is held -- the field exists
precisely so the difference is visible.

## 8.4 Condition 3 — the 500-session horizon is preserved

Measured three ways:

* **unit**: declaring a re-open adds a segment and no session. `new_sess`
  unchanged, `n_sessions` 1 -> 1, `new_segment.sum()` 1 -> 2.
* **manifest**: `manifest.n_sessions == 1` while
  `inputs['session_starts'].sum() == 2`.
* **end to end**: with the flag on, `coverage()['observed_sessions']` is
  **exactly 500**, not 502/503. The intermediate 502/503 was the bug in 8.1
  before `coverage()` learned about exclusions, and is the reason the condition
  is checked at the coverage level and not only in the stream.

`tests/test_native_session_structure.py` pins all three (10 tests).

## 8.5 Condition 4 — no historical provenance is corrupted

Calendar behaviour compared entry by entry across **2005-01-01 .. 2026-12-31**,
old registry versus new:

| | |
|---|---|
| dates whose behaviour changed | **6** -- exactly the six declared in `SPECIAL_SESSIONS` |
| changed dates inside the replay range 2025-10-14..2026-10-23 | **0** |
| changed dates on the live date 2026-10-26 | **0** |
| stored decisions on any declared date | **0** of 256 |
| stored vintages on any declared date | **0** |
| registered Hawkes fits whose 500-session window spans one | **0** of 22 |
| halt days whose `close_timestamp` moved | **0** (they keep regular hours by design) |

All six changes are corrections: three weekend Muhurat sessions were previously
invisible to `is_session`, and three closes were wrong (2021-02-24 claimed 15:30
against an actual 11:45; two Muhurat days claimed 15:30 against 19:15).

Provenance hashes are untouched by Part B1 on top of that: `event_hash_of`
hashes the count vectors and `input_row_hash` the bar content, and neither takes
`session_starts`, so stored manifests stay verifiable.

## 8.6 The behavioural result, and why it is narrow

Same candidate, same store, same arrival; only the flag differs:

| candidate | flag | fitted | observed_sessions | grid_gaps | incomplete_members |
|---|---|---|---|---|---|
| 2026-03-31 | off | no | 500 | **1** | 0 |
| **2026-03-31** | **on** | **YES** | **500** | **0** | 0 |
| 2024-03-28 | off | no | 500 | 1 | 3 |
| 2024-03-28 | **on** | **no** | 500 | **0** | **3** |

The second pair is the reassuring one. 2024-03-28's declared-structure gap is
resolved and it is **still refused**, because three members genuinely lack bars
in its window. The change removes only the declared-structure refusals; a real
coverage failure, and an undeclared hole, still block the fit.

---

# 9. Stock-specific special pre-open sessions (2026-10-26, later)

## 9.1 The two events, and the evidence actually held

Five members blocked every historical candidate. Two of them are the same class
as the four already in `native_sessions.PREOPEN_NOTICES` -- a single basket
member in a call auction while the rest traded, so the pooled 5-minute grid is
not uniform that day.

| member | date | data signature | event |
|---|---|---|---|
| RELIANCE | 2023-07-20 | broker returns 6 candles 09:15-10:30, **first at 10:00** | NSE special pre-open for the Jio Financial Services demerger; call auction 09:00-10:00 |
| SIEMENS | 2025-04-07 | 09:15 candle, then nothing until 09:35 | scrip in the Call Auction in the Special Pre-open Session, Siemens Energy India demerger, record date 7 April |

Both confirmed by independent public reporting, and for RELIANCE the published
window (09:00-10:00) matches the data to the bar: the first candle is at 10:00.
The discovered ex-JFS price was Rs 2,580 against a Rs 2,841.85 prior close,
implying Rs 261.85 per JFS share.

**The dated circulars are NOT held.** `PREOPEN_NOTICES` verifies a circular PDF
by sha256 and refuses anything else, so these two cannot go there. They are
registered instead in a new `STOCK_PREOPEN_SESSIONS` tuple of
`TradingSession`s at `evidence_status="declared"` -- the same standard all ten
existing `SPECIAL_SESSIONS` entries use -- with prose evidence naming both the
data signature and the public reporting. `evidence_status` upgrades to
`verified_against_exchange_notice` when the notices are obtained.

Their declared shapes differ because their data does:

* **RELIANCE 2023-07-20** -- a late open: one window, `09:00`-side auction then
  `("10:00:00", "15:30:00")`, `kind="short"`.
* **SIEMENS 2025-04-07** -- a mid-session interruption: two windows,
  `("09:15:00", "09:20:00")` and `("09:35:00", "15:30:00")`, `kind="halted"`.

Neither is in `SPECIAL_SESSIONS`, so `is_special` stays False for both and no
decision timestamp moves. They join the producer's excluded-session set, which
is the treatment AMENDMENT-10 Part A already gives a declared-irregular day.

## 9.2 Measured effect

The counterfactual predicted the 2025-07-01 epoch would unblock, and it did.
Rerunning only that epoch's candidate range -- not a full historical scan --
produced fits where the strict rule had refused on a **one-member, three-bar**
shortfall:

| | |
|---|---|
| fits before | **42** |
| fits after the two registrations | **see section 9.4** |
| first new fit | 2025-07-23, value 0.350328022 |

The new values (0.337-0.350) sit **above the entire 2026 range**
(0.2001-0.2888), so the reference now reaches into a materially
higher-contagion period. Series spread rose 0.0887 -> **0.150239**, a 70%
widening.

## 9.3 Normalisation: boundary pinning is NOT resolved, and cannot be by count

The extended reference does **not** free the latest rank. Measured on the
46-observation series (2025-07-23 .. 2026-10-22):

| measure | value |
|---|---|
| Kendall tau against time | **-0.9246** |
| latest value is the series minimum | **yes** |
| rank of the latest observation | **0 / 45 = 0.0000** |
| **linear trend R^2** | **0.8643** |
| mean-reversion coefficient | -0.0923, **t = -2.60** (no significant reversion) |

**86.4% of the reference "distribution" is trend, not spread.** An ECDF
percentile is a calibrated transform only when the reference window is
approximately stationary; this one is dominated by a monotone decline, and for
a monotone series the latest value is the extreme **by construction**. That is
why 6, 22, 42 and 46 observations all produced rank 0.0. The transform has
degenerated into a saturated trend detector rather than a percentile.

**This is a pathology DEC-1 cannot catch.** Its HAC variance is *smallest* at
the distribution's edge, because `p(1-p) -> 0` there, so it would report a
trend-pinned rank as precisely estimated. A stationarity condition on the
reference window would catch it. The two are complementary, and neither alone
is sufficient -- which is the same shape of conclusion the joint DEC-1/DEC-5
evaluation reached.

No score was forced to be nonzero.

## 9.4 Remaining blocker

**HFCL** alone still holds the 2024-07-01 and 2025-01-01 epochs, and it was not
silently excluded. It is absent from Kite's NSE **EQ** instrument master
entirely and trades only as `HFCL-BE`, a Trade-for-Trade series with different
settlement and liquidity. AMENDMENT-09 already decided not to splice the two
without dated exchange evidence of the series change, and that decision stands.
