# Decision register — CSRS pillar eligibility, 2026-10-26

Prepared from a measured audit of the live store, the official engine and the
pre-registered pillar evidence. Every number below was produced by the official
`ArchiveReplay -> InferenceService -> KalmanReconciler -> score()` path against
`prototype_runs/live.sqlite`, read-only. Nothing was committed or pushed.

**Headline.** Hawkes is excluded from the composite by **two engineering
defects**, not by one scientific threshold. Correcting them is necessary but
**not sufficient**, and correcting them *today* would make the published CSRS
worse, not better: it would inject the ECDF's no-information placeholder 0.5
into the composite at half weight and move the latest score from **0.0900 to
0.2950** on zero information. The binding constraint is the Hawkes reference
history (3 observations exist; 252 are required), and that is a data-acquisition
problem, not a gate to relax.

Hamilton stays out. Its exclusion is supported by its own pre-registered tests,
which it fails under both surrogate families.

---

## 1. Status summary

| # | Finding | Kind | Status |
|---|---|---|---|
| D-1 | `run_daily.py` writes `absence="structural"` for Hawkes on every session without a fresh fit. Structural clears the mask bit unconditionally — even for a fresh, unsaturated carried-forward fit. | **Defect** (misclassification against AGENTS.md §5) | **Awaiting decision** — binds 251 of 254 sessions |
| D-2 | D4 `h_bars[hawkes] = 1.0` bar. The Hawkes pillar updates once per 5 sessions, so its eligibility lifetime is 0.8% of one of its own update cycles, against RMT's 299%. | **Defect** (false premise in ARCHITECTURE §D4) | **Awaiting decision** — binds the other 3 sessions |
| D-3 | The ECDF rank's own sampling uncertainty is never propagated. 0 of 777 stored vintages carry an estimation variance, so a rank from **0** reference observations is assimilated with the same `R₀ = 0.02` as a rank from 1,260. | **Defect / gap** (FR26, FR29 information accounting) | **Awaiting decision** — this is why D-1+D-2 must not be applied alone |
| D-4 | `MIN_WINDOW_OBS = 252` is a trading-**day** count applied to a pillar that emits ~49.7/year. Unsatisfiable by construction at any data depth. | Unit error | **Awaiting decision** (options carried forward from 2026-10-25) |
| D-5 | 11 Hawkes fits dated 2026-10-07..2026-10-23 were written at **daily** spacing by a run that defeated the five-session cadence gate. | Contaminated artefact | **Awaiting decision** — nothing removed |
| D-6 | `scripts/run_daily.py` archived path emitted the FR13-**gated** `mts` (0.0 on 352 of 473 rows) while the native producer emits the ungated `n/(1−n)`. | **Defect** | **FIXED** (FIX-1) — no stored value changed |
| D-7 | `scripts/live_session_pass.py` called `SessionCalendar.default()`, which does not exist. Without `--calendar` the scheduled live recorder raised `AttributeError` on step 1. | **Defect** | **FIXED** (FIX-2) — verified working |
| D-8 | No scheduled in-session live pass exists. `scripts/register_live_task.py` is referenced in the recorder's own docstring but is **absent**. The one registered task runs post-close (18:30) and its last run was **refused**. | Operational gap | **Reported** — see §6 |
| D-9 | Hamilton fails its pre-registered regime-support and surrogate-null criteria. | Scientific limitation, correctly handled | **No change — exclusion preserved** |

---

## 2. Why Hawkes is in no mask — measured, in order of what actually binds

Replay of all 254 sessions, official engine:

| configuration | composites | Hawkes masked in |
|---|---|---|
| as shipped | 254 | **0** |
| D-2 corrected only (`h = 375` bars) | 254 | 1 |
| D-1 corrected only (between-fit = transient) | 254 | 0 |
| D-1 **and** D-2 corrected | 254 | 2 |

So neither correction alone suffices, and the dominant gate is **D-1**: 251 of
254 sessions never reach D4 at all, because a stored `structural` absence has
already cleared the mask bit.

### D-1, stated precisely

AGENTS.md §5 defines the distinction: *"Structural → pillar excluded from the
mask. Transient → stays in the mask, D4 age-inflation handles it"*, and gives
the canonical structural case as *"a structurally-missing Hawkes score
pre-2015"* — i.e. a period in which the measurement **cannot exist**.

`scripts/run_daily.py` records, for every session with no fresh fit:

> `absence="structural"` … *"No fresh Hawkes estimate is supplied by this daily
> job."*

That sentence describes a **transient** condition — this job does not supply
it — not a structural one. A Hawkes fit for 2026-10-23 plainly *can* exist; one
exists for 2026-10-22, and the model is designed to refit every five sessions,
so "no new fit this session" is the ordinary between-fit state the carry-forward
machinery exists to handle. The native producer classifies the identical
condition the other way: *"Missing native inputs are transient once this
producer is configured, keeping Hawkes in the D2 mask."*

Two producers therefore disagree about the absence kind for one pillar, and the
archive replay reads the stricter one.

Measured (`tests/test_d4_cadence_and_eligibility.py`): a Hawkes fit observing
through 2026-10-22 15:15, evaluated at 2026-10-23 15:30 — 78 bars later, and
**not** saturated on a one-native-cycle scale — is masked **out** when the
session declares `structural` and masked **in** when it declares `transient`.

### D-2, stated precisely

D4's resolution (SPEC OQ10) sets `h_p` to *"each pillar's native update
cadence"*, and ARCHITECTURE §D4 reads that as *"Hawkes 5 min, RMT 1 trading day,
Hamilton 1 trading day — a signal becomes appreciably stale after roughly one of
its own update cycles."* The rule is sound; the parenthetical is false about the
pillar that was built.

With `R_max = 100·R₀` and saturation at `0.95·R_max`, the ceiling is reached at

```
Δ_sat = h · ln( (R_max/R₀ − 1) / (R_max/R₀ − 0.95·R_max/R₀) ) = 2.9857 · h
```

independent of `R₀`. So each pillar's eligibility lifetime is set entirely by
its own `h`:

| pillar | configured `h` | Δ_sat | measured native cycle | lifetime in its OWN cycles |
|---|---|---|---|---|
| RMT | 75 bars (1 session) | 2.986 sessions | 1 session (250.7 emissions/yr) | **299%** |
| Hamilton | 75 bars | 2.986 sessions | 1 session | **299%** |
| Hawkes | **1.0 bar** | **2.986 bars = 14.9 min** | **5 sessions** (49.7 emissions/yr) | **0.80%** |

The Hawkes cadence is measured, not assumed: `research_data/original_hawkes.parquet`
holds 473 observations over 2017-02-09..2026-08-20 with 473 distinct values and
consecutive gaps of 7 or 8 calendar days, and every native config carries
`refit_sessions = 5`. The pillar value is `n/(1−n)`, a function of the fitted
parameters alone, so it **cannot** change between fits — there is no
bar-frequency observation to be fresh.

The consequence is sharp enough to be worth stating: the native fit observes
through **15:15**, the end of the common continuous session (15:15–15:30 is the
closing auction, which the model's own grid excludes), and the decision is taken
at the nominal close **15:30** — exactly 3.0 bars later, against a 2.9857-bar
ceiling. The freshest observation that can possibly exist is excluded by **4.3
seconds** of trading time.

---

## 3. Why correcting D-1 and D-2 today would make the score worse

With D-1 and D-2 applied and the D-5 fits excluded, Hawkes enters the mask on
2026-10-22 and 2026-10-23, and the latest composite becomes:

| | as shipped | D-1 + D-2 |
|---|---|---|
| CSRS | 0.08998820433752137 | **0.2949941021687607** |
| mask | `(False, True, False)` | `(True, True, False)` |
| effective weights | `(0.0, 1.0, 0.0)` | `(0.5, 0.5, 0.0)` |
| variance | 0.09140964663211956 | 0.050529659337002764 |
| 95% interval | [−0.5026, 0.6826] | [−0.1456, 0.7356] |
| publishable as current | False | False |

That +0.2050 is **not** a contagion reading. On 2026-10-22 the Hawkes ECDF
reference window held **zero** prior observations, so `standardise` returned its
documented no-information midpoint (`ecdf_transform`: *"An empty window has no
distribution to rank against; the uninformative midpoint 0.5 is returned"*).
The implied filter state is **x_hawkes = 0.500000000000000 exactly** — the `x0`
prior, untouched, because the filter was updated toward 0.5 from a prior of 0.5.
It then carries forward unchanged to 2026-10-23.

So the entire movement is one hard-coded constant averaged against RMT's real
0.0900. This is **D-3**: because no pillar supplies an estimation variance, that
0.5 is assimilated with `R₀ = 0.02` — the same confidence as a rank backed by a
full five-year window.

**Therefore the correct sequence is D-3 before D-1/D-2, or D-1/D-2 only once the
Hawkes reference history exists.** Applying D-1 and D-2 on today's data would
publish a higher risk score built from a placeholder. The current single-pillar
CSRS is the scientifically correct output today — though for a different reason
than the code gives.

---

## 4. Decisions requested

### DEC-1 — D-3: propagate the ECDF rank's sampling uncertainty (recommended first)

A rank from `n` reference observations has binomial sampling standard error
`sqrt(p(1−p)/n)`, which is undefined at `n = 0` and ~0.0141 at `n = 1260`.
Feeding `estimation_variance = p(1−p)/n` (floored, and with an explicit refusal
at `n = 0` rather than a 0.5 placeholder) would let D4 down-weight an
under-warmed pillar automatically instead of trusting it equally.

- **Cost:** a new formula in the FR28→FR26 seam. Needs approval; it is not in
  any current amendment.
- **Benefit:** makes D-1 and D-2 safe to apply, and removes the "absence becomes
  a confident 0.5" path for every pillar, not just Hawkes.
- **Alternative:** have `standardise` refuse (return an `Err`/transient absence)
  below a declared minimum `n`, rather than emitting a midpoint. Smaller change,
  no new formula, but it converts a warning into a withholding.

### DEC-2 — D-1: the absence kind for a between-fit Hawkes session

- **A (recommended, after DEC-1):** between-fit sessions declare `transient`;
  sessions where no fit could exist (before any native history / basket) keep
  `structural`. Restores the documented meaning of both kinds and makes the two
  producers agree. **Must be paired with an age limit** (DEC-4), or a transient
  absence keeps an arbitrarily stale fit in the mask forever.
- **B:** leave as is. Honest status quo, but it mislabels a cadence gap as a
  structural impossibility and makes `refit_sessions` unobservable in the mask.

### DEC-3 — D-2: the D4 staleness scale for Hawkes

- **A (recommended):** `h_bars[hawkes] = 375.0` (5 sessions = one measured
  native cycle). Applies D4's own stated rule uniformly: every pillar then
  saturates after ~2.99 of **its own** update cycles, exactly as RMT does. This
  is a unit correction, not a relaxation — the absolute tolerance rises 375×,
  but the tolerance *in the pillar's own information-refresh units* becomes
  identical to RMT's.
- **B:** make Hawkes genuinely bar-frequency by refitting every bar, which is
  what FR13 (*"emit MTS_t at bar frequency"*) and AGENTS.md §2 (*"runs at bar
  frequency … the one genuinely latency-sensitive numerical component"*) assume.
  Then `h = 1` is right and D-2 is not a defect. **But** this changes
  `refit_sessions` from 5 to 1 — a declared parameter, part of `_compatible`,
  which invalidates every existing fit — and departs from the original pillar,
  which was weekly. Not recommended without a separate decision.
- **C:** leave as is, and document that Hawkes is eligible for 0.8% of trading
  time by construction.

### DEC-4 — an age limit on a transient absence

D2 row 3 (*"transient → mask true, D4 inflation handles it"*) carries no age
limit, so `mask = True` and `noise_saturated = True` can hold simultaneously.
Measured: an observation 13 sessions old is masked **out** if carried forward and
**in** if its producer declares a transient absence — identical information,
opposite mask. Declaring an absence is currently *more* favourable to inclusion
than saying nothing.

- **A (recommended):** apply the same saturation ceiling to a retained transient
  observation. Once `R` is at its ceiling, D4 is no longer "handling" anything.
- **B:** leave as is. Latent today (all stored Hawkes absences are structural),
  but it becomes live the moment DEC-2A is adopted.

### DEC-5 — D-4: the warm-up threshold's units

Carried forward unchanged from 2026-10-25. `MIN_WINDOW_OBS = 252` ("One trading
year") is a daily count; Hawkes emits ~49.7/year, so a five-year window holds
~248 and the gate is unsatisfiable at any depth. Options A (count in the
pillar's own cadence, ~50), A′ (a full five years at that cadence, ~248, needing
~5 more years of native history), B (nothing), C (make the pillar a daily
statistic — a methodology change), D (`require_warmup=False` — weakens a
declared safeguard).

Note this gate controls **publication**, not mask inclusion. It is why every one
of the 254 replay decisions is `withheld`, and it is currently the *only* thing
preventing the §3 placeholder score from being published as current.

### DEC-6 — D-5: the 11 mis-spaced fits

Real, dated, provenanced computations, each on 500 sessions with zero incomplete
members, but written at **daily** spacing by a run that defeated the five-session
cadence gate. They are in `prototype_runs/live.sqlite` and nothing was removed.

- **A:** remove exactly those 11 so the series rebuilds forward at the declared
  cadence. The only Hawkes observations then remaining are the archived
  2026-08-20 point and the legitimate 2026-10-22 fit.
- **B:** keep them and accept a daily-cadence ECDF for those dates.

Measured either way: with them excluded, Hawkes enters the mask on 1 session
(D-2 alone) or 2 (D-1+D-2); with them included, 3. The latest published CSRS is
**unaffected** in the as-shipped configuration, because the mask is
`(False, True, False)` and the Hawkes value carries weight 0.

---

## 5. Hamilton — no change recommended

Hamilton fails its own pre-registered criteria. From
`docs/evidence/20261013T030256Z-25-hamilton-surrogate-null.log`:

| test | result |
|---|---|
| AR(1) surrogates | real separation 2.020; null mean 4.109; **empirical p = 0.9524** |
| AAFT surrogates | real separation 2.020; null mean 2.147; **empirical p = 0.7143** |
| distinguishable under both families at p ≤ 0.05 | **False** |
| NFR17 (separation ≥ 3.0σ) | **False** (2.020) |

and from `…-24-hamilton-regime-support-validation.log`:

| criterion | result |
|---|---|
| R1 procedure validity | PASS |
| **R2 negative controls** | **FAIL** — a smooth AR(1) with **one** regime was *not* rejected at k=2 or k=3 |
| R5 separation | FAIL at k=2, 3, 4 |
| R6 fold stability, k=3 | **FAIL** (4/6 folds) |
| R9 BIC | prefers **k=4**, not the specified k=3 |
| R7 init robustness | PASS (8/8 identical) |

The causal TVTP walk-forward is separately unusable: 6/14 nesting violations to
LR = −2,322.88 (arithmetically impossible at a true maximum), 3/14 non-converged,
causal NFR17 = 0.269σ.

The R2 failure is decisive on its own: the acceptance criteria cannot reject a
process with no regime structure, so they have no discriminating power. There is
**no approved pathway to activation**, and `AMENDMENT-05`'s verdict ("Hamilton is
**not** cleared for production CSRS") stands. Note AMENDMENT-05 §5–6 still says
this work is blocked on Docker; it was in fact completed on 2026-10-12/13 and the
amendment was never updated. That doc should be amended to point at the evidence
above.

Enabling Hamilton to obtain a third pillar would be exactly the manufactured
participation the directive forbids.

---

## 6. Operational gaps (D-8)

- `scripts/register_live_task.py` is named in `live_session_pass.py`'s docstring
  as the registration mechanism and **does not exist**.
- The only registered task is **"SERAPH Daily Market Jobs"** →
  `run_market_jobs.py --scheduled`, Mon–Fri **18:30** (post-close), next run
  2026-10-26 18:30. There is **no scheduled in-session live CSRS pass**.
- That task's last run (2026-10-24 17:21) returned **0x800710E0** — the request
  was refused. Its settings are `DisallowStartIfOnBatteries = True`,
  `StopIfGoingOnBatteries = True`, `WakeToRun = False`, so it will silently not
  run on battery or while the machine is asleep. One line fixes it, on your
  machine rather than in the repo:

  ```powershell
  Set-ScheduledTask -TaskName "SERAPH Daily Market Jobs" -Settings (
      New-ScheduledTaskSettingsSet -StartWhenAvailable)
  ```

  Not applied: it changes your machine's power policy, not project code.
- Kite access tokens are invalidated daily at ~06:00 IST regardless of issue
  time. A token minted before the open is commonly dead by it, and
  `scripts/kite_login.py` is an interactive browser login.

---

# Addendum — the 252 blocker, resolved as a proof (2026-10-26, later)

This section supersedes **DEC-5** and **corrects my own DEC-1 recommendation**
above. Everything here is measured, read-only, against the real stores.

## 1. DEC-5 is no longer a judgement call: 252 is provably unreachable

FR28 specifies the reference window **temporally** — "a rolling five-year
window" — and states no observation count. The two constants are trading-DAY
conversions of that spec:

```
FULL_WINDOW_OBS = 252 * ECDF_WINDOW_YEARS   # "Trading days in the FR28 window"
MIN_WINDOW_OBS  = 252                       # "One trading year."
```

The conversion is exact for a pillar that emits once per trading day, and
wrong by **5.05x** for Hawkes. Measured emission rates:

| pillar | measured rate | source |
|---|---|---|
| RMT | 250.7 / year | 256 vintages over 1.02 y in the live store |
| Hawkes | **49.7 / year** | 473 observations over 9.52 y in `research_data/original_hawkes.parquet` |

Now the decisive step. A **full** five-year window can hold at most
`5 x rate` observations:

| pillar | five-year capacity | `MIN_WINDOW_OBS` | verdict |
|---|---|---|---|
| RMT | 1253.5 | 252 | satisfiable |
| Hawkes | **248.4** | 252 | **mathematically impossible** |

**The threshold exceeds the capacity of its own container.** A completeness
gate larger than the maximum its window can ever hold cannot be satisfied by
acquiring data, by waiting, or by any combination — so it is a unit error, not
a high bar. This also answers the standing question directly: **249 further
trading sessions would not help either.** A year of waiting adds ~50
observations while the five-year window starts dropping its oldest.

Confirmed empirically against the native corpus:

| scenario | common sessions | observations at cadence 5 |
|---|---|---|
| today | 779 | **55** |
| + fill the 3.34-year gap (830 sessions) | 1,609 | 221 |
| + also the 2019-10..2020-04 block (145) | 1,754 | **250** |

Complete recovery of every Kite-available session back to 2019-10 still lands
below 252, and FR28 would only ever admit ~248 of them.

**Recommendation (unchanged in spirit, now proven):** test the reference
window's **span**, not its count — "the window must span at least one trading
year". That is cadence-independent, identical to 252 for a daily pillar, and
satisfiable for any pillar. It is a faithful reading of FR28 rather than a new
rule. It remains your decision because it changes the FORM of an acceptance
threshold, and it is **not required** for a two-pillar composite: this gate
controls PUBLICATION only, never D2 mask inclusion.

## 2. Correction to DEC-1: a binomial variance would be wrong

Above I proposed feeding `standardise` a binomial `p(1-p)/n`. **That is not
defensible, and I withdraw it.** Consecutive Hawkes fits use a 500-session
window five sessions apart, so they share **495 of 500 sessions = 99.0%** of
their input. Measured on the archived series:

| quantity | value |
|---|---|
| lag-1 autocorrelation of the pillar statistic | **0.9754** |
| lag-10 / lag-50 | 0.7822 / 0.0511 |
| integrated autocorrelation time `1 + 2*sum(rho)` | **53.6** |
| effective sample size of 473 nominal observations | **8.8** |
| non-overlapping 500-session windows in 9.52 y | 4.8 |

So 473 nominal observations carry the independent information of about **nine**,
and a binomial standard error would understate the rank's uncertainty by
roughly `sqrt(53.6) ~ 7.3x`. Any uncertainty propagated for this pillar must be
**dependence-aware** (e.g. `p(1-p) * IAT / n`, with the integrated
autocorrelation time estimated causally on the trailing window).

This has a blunt consequence worth stating: **the Hawkes ECDF rank is
intrinsically a low-information transform**, and that is a property of the
pillar's design — a 500-session window refit every 5 sessions — not a data
gap. Acquiring more history improves rank *resolution* (1/n) but barely
improves *statistical support*, because the independent information is bounded
by the calendar span, not the count of fits.

## 3. The native coverage gap, exactly

One contiguous block, affecting every symbol:

```
2020-04-30  ->  2023-09-01     1,219 days = 3.34 years
```

Native corpus: 9,752,046 bars, 164 symbols, 922 distinct sessions,
2019-10-01..2026-10-23. Member start dates are bimodal — **23 symbols from
2019-10-01** (acquired for F07's COVID window) and **141 from 2023-09-01**. All
95 configured basket members are present only from 2023-09-01, giving **779**
common sessions.

The reported figure of "2.5 years" is **3.34 years**.

## 4. Why the historical fit backfill yields 16, not 56

Capacity says 55 fits are possible over the 779-session common grid. The
producer legitimately refuses most of them:

- **`--baskets config`** carries one `rebalance_date` (2026-07-01), and a
  window ending before that date cannot use a basket that did not exist yet.
  That leaves 80 eligible window ends -> **16 fits** at cadence 5.
- **`--baskets dated`** is the point-in-time-correct alternative (43 epochs,
  baskets of 91-98 members from C3's `universe_snapshots`), but those baskets
  draw from the full NSE universe while only **164 symbols have native bars**.
  A 30-minute run over candidates from 2025-09-01 produced **zero** fits, every
  candidate failing member coverage. Measured, not assumed.

Both refusals are correct. Applying the 2026-07-01 basket to a 2025 window
would be survivorship bias, and fitting a basket whose members have no bars is
impossible. **So the binding constraint is native-bar breadth and depth, and it
is precisely scoped:** the 3.34-year gap, plus bars for the dated baskets'
members that have none.

## 5. What this means for the primary target

A genuine Hawkes + RMT composite is gated on the **D2 mask** (DEC-2, DEC-3),
not on publication. With the mask corrections and a real reference series the
composite is computable today — but with 16 observations the Hawkes coordinate
carries an effective sample size near 1, so its rank is weakly identified and
its honest uncertainty is large. That is a two-pillar composite worth having
only if the uncertainty is propagated (DEC-1, dependence-aware). Admitting the
pillar while understating its uncertainty would be the worst of the options.

## 6. Also fixed since the main register

- **FIX-4** `seraph/dashboard/redesign/current_session.py` read
  `LiveStore(path, stream_id="replay")` unconditionally — the only `stream_id`
  in the dashboard package. A decision committed by the live loop to the
  `live` stream was therefore structurally unreachable, and CURRENT kept
  showing the last REPLAYED session. It now prefers a live decision, falls
  back to replay, and returns `stream`/`is_live` so the two cannot be
  conflated. Behaviour is unchanged while the live stream is empty.
  `tests/test_current_view_stream_preference.py` pins both halves.

---

# Addendum 2 - what the data recovery actually bought (2026-10-26, later still)

All measured read-only against the real stores after the recovery runs.

## 1. The gap is closed, for the whole native corpus

Two backfill passes against Kite (authorised source, idempotent C1 upsert, zero
rejected bars) over the contiguous 2020-05-01..2023-08-31 hole:

| pass | symbols | bars written | rejected |
|---|---|---|---|
| configured basket | 95 | ~5.75M | 0 |
| remaining native corpus | 69 | 4,253,047 | 0 |

`intraday_bars` coverage by year, before -> after:

| year | bars before | symbols before | bars after | symbols after |
|---|---|---|---|---|
| 2020 | 140,549 | 23 | 2,116,234 | 157 |
| 2021 | **absent** | **0** | 2,962,886 | **164** |
| 2022 | **absent** | **0** | 3,039,710 | **164** |

2021 and 2022 went from entirely absent to the full 164-symbol corpus. Common
support across the 95 configured members rose **779 -> 1,198 sessions**
(2021-12-24..2026-10-23), a 54% increase. The remaining pending windows are
pre-listing periods for later IPOs (PAYTM, POLICYBZR, DATAPATTNS, ETERNAL,
MTARTECH, MAXHEALTH, MAZDOCK); `backfill_intraday.py` deliberately leaves an
empty vendor response pending rather than recording it as complete coverage.

## 2. The recovered history does NOT by itself add reference observations

This is the important negative result, and it is a gate, not a data problem.
`NativeHawkesProducer.fit_pending` refuses any window whose end precedes the
basket's own rebalance date (`runtime.py:262`):

```python
if end is None or self.rebalance_date > end[:10]:
    return dict(fitted=False, reason='no_eligible_basket')
```

Under `--baskets config` the declared `rebalance_date` is 2026-07-01, so the
fittable window ends are exactly the 80 sessions in 2026-07-01..2026-10-23 ->
**16 fits at the declared 5-session cadence, no matter how deep the history
goes.** Measured, not argued: the config walk reported
`candidate_cadence_points: 80`, `fits_performed: 16`.

So deeper history buys capacity only through **point-in-time dated baskets**,
where each epoch is fitted with the basket that epoch actually had.

## 3. Measured fit capacity per C3 epoch

43 semi-annual epochs. An epoch is feasible only if every member of its
`build_symbol_list` projection has bars and 500 sessions of common support
precede a candidate at or after its rebalance date:

| epoch | basket | members with bars | common sessions | candidates | fits@5 |
|---|---|---|---|---|---|
| 2023-01-01 | 94 | 94 | 779 | 280 | 56 |
| 2023-07-01 | 95 | 95 | 779 | 280 | 56 |
| 2024-01-01 | 93 | 93 | 779 | 280 | 56 |
| 2024-07-01 | 95 | **94** | 0 | 0 | **0** |
| 2025-01-01 | 94 | **93** | 0 | 0 | **0** |
| 2025-07-01 | 94 | 94 | 779 | 280 | 56 |
| 2026-01-01 | 96 | 96 | 779 | 200 | 40 |
| 2026-07-01 | 95 | 95 | **1,198** | 80 | 16 |

Epochs before 2023 fail on members that have no bars at all (48-89 of ~92-98),
which is a symbol-acquisition question, not a gap-fill one.

## 4. HFCL is in the BE series, not EQ - already decided in AMENDMENT-09

Exactly **one** symbol blocks the 2024-07-01 and 2025-01-01 epochs: **HFCL**.
It is absent from Kite's NSE **EQ** instrument master (10,255 symbols) and
present only as **`HFCL-BE`** - the Trade-for-Trade / Book Entry series, which
carries different settlement (100% delivery, no intraday netting) and different
liquidity.

This is **not** a rename, so the TATAMOTORS -> TMPV precedent does not cover it:
that one is evidenced by a dated exchange circular (CML70875). Splicing
BE-series bars onto EQ-series history would join two different trading regimes
inside one symbol's jump series.

**Correction to my own framing:** I reached this independently and wrote it up
as a new decision. It is not new. `docs/AMENDMENT-09-native-depth-extension.md`
(25 October 2026) already records it, with the same reasoning and the same
refusal to work around it: "That is a series change, not a rename, and the two
are not interchangeable - a trade-for-trade counter has no intraday netting, so
its microstructure and hence its jump process differ from its EQ-series
history." AMENDMENT-09 stands; nothing here supersedes it. What is new is only
the measured cost, below.

Cost of leaving it, now measured rather than forecast: **249 of 699 candidate
cadence points**, i.e. roughly **50 fits**, from the two epochs
2024-07-01 and 2025-01-01.

## 4b. The measured capacity supersedes AMENDMENT-09's forecast

AMENDMENT-09 forecast the replay at "about 56" fits from 280 complete
candidates, and identified the residual blocker exactly: "the 2023 baskets have
every member present but 71 and 72 of them hold their first bar on 2023-09-01
... so candidates whose window reaches before then stay incomplete. That is
more acquisition of the same kind, not a new problem."

The 69-symbol backfill in section 1 is that acquisition. Simulating the walk's
own candidate/basket selection against the enlarged corpus
(`scratchpad/walk_capacity.py`, read-only):

| | before | after |
|---|---|---|
| config-basket common support | 779 | **1,198** |
| candidate cadence points | 423 (280 complete) | **699** |
| `incomplete common native-bar coverage` refusals | **180** | **0** |
| `refit_not_due` (cadence gate, correct) | 99 | 359 |
| blocked by HFCL alone | - | **249** |
| **feasible fits** | **56** | **91** |

Per epoch: 2023-07-01 x1, 2024-01-01 x24, 2025-07-01 x26, 2026-01-01 x24,
2026-07-01 x16, spanning 2023-12-29..2026-10-23.

So the acquisition did what AMENDMENT-09 said it would: **every one of the 180
coverage refusals is gone.** The ceiling is now set by the cadence gate and by
HFCL, not by bar coverage. With HFCL resolved the figure would be about 141 -
near the 140 that 699 candidates at cadence 5 allow.

**It still does not reach 252, and nothing was tuned so that it would.** The
arithmetic is AMENDMENT-09's and is unchanged: 252 fits at cadence 5 needs
`500 + 5 x 251 = 1,755` covered sessions against the 1,198 the configured
basket can supply. That ceiling is now structural rather than acquisitional -
the configured basket contains members that did not exist earlier (PAYTM and
POLICYBZR listed November 2021, DATAPATTNS December 2021), so no further
acquisition can extend their common support backwards. This is the same
conclusion the capacity proof in the first addendum reaches by an independent
route.

## 5. Reference observations now standing at 22

The cadence-correct walk produced, in the isolated store:

* **16 fits** from the config basket (2026-07-01..2026-10-16), and
* **5 fits** from the 2026-01-01 dated basket (2026-05-26..2026-06-24), plus
* the 1 legitimate production fit (2026-10-22),

= **22 distinct `input_end` values**, against `MIN_WINDOW_OBS` of 252
(shortfall 230). The dated walk refused 284 candidates as
`{"Incomplete common native-bar coverage": 180, "refit_not_due": 99}` - the 99
are the cadence gate working correctly, and the 180 are what the 69-symbol
backfill in section 1 was aimed at, because those baskets' common support was
pinned at 779 by members whose bars began 2023-09-01.

**Open methodological point (owner):** `StandardizerHistory.assimilate` keys on
`vintage.key` alone, so fits from different baskets enter one ECDF reference
series. For a point-in-time replay that is the correct choice - backdating
today's basket would be survivorship bias - but a basket change is a
composition discontinuity that the ECDF then reads as signal. Flagged, not
changed.

## 6. DEC-8 (new, engineering - applied) - C7 discarded a certifiable optimum

`AMENDMENT-05`'s causal-TVTP evidence (6/14 nesting violations, worst
LR = -2,322.88) is dated **2026-10-12**. The TVTP warm start that attacks it
(`_tvtp_start_from_constant`, `_tvtp_start_from_intercept_only`) landed
**2026-10-14**, and `20261013T023028Z-hamilton-causal-POSTFIX/WHY-STOPPED.md`
says so in terms: the identification failure "is a **separate defect** ... It is
diagnosed and attacked separately". **The causal validation was never re-run
against the fixed optimiser.** Every Hamilton validation artefact in
`docs/evidence/` is dated 2026-10-12 or 2026-10-13.

The warm-start experiment
(`20261013T074325Z-31-nesting-intercept-warm-start.log`) took the violations
from 6/14 -> 4/14 -> **2/14**, and named the residue precisely:

```
10  4520  38518.59  39378.13  -1719.08  False
       warning: a non-converged start reached llf 39392.03, 873.44 above
                the selected converged fit (38518.59)
11  4772  40705.23  41866.68  -2322.90  False
       warning: a non-converged start reached llf 41883.88, 1178.65 above
                the selected converged fit (40705.23)
```

The optimiser **found** the better optimum and discarded it for failing BFGS's
convergence test, then returned a fit below its own nested restriction. The
engine's own comment concedes the diagnosis: "the convergence test is failing on
a flat surface, not that the discarded point was wrong."

**Applied:** `seraph/pillars/hamilton/engine.py` now re-runs the same
maximisation *from* that best non-converged point (up to `polish=3` rounds),
which resets the inverse-Hessian approximation, and accepts it **only if it then
converges**. Converged-only selection is unchanged; no model, regime count,
covariate, threshold or convergence criterion is touched. NFR17 stays at
3 sigma.

Note the same two blocks also reported NFR17 separation of **2.50** and **2.17**
sigma once properly warm-started, against **0.269 sigma** in the pre-fix causal
run - so the separation statistic itself is sensitive to the optimiser defect.
That is why the exclusion needs re-measuring rather than restating.

## 7. FIX-5 (engineering, applied) - the live path could not cold-start at all

The 09:25 scheduled pass on 2026-10-26 is the first one that ran against a
genuinely open market with a live broker token. It produced nothing:

```
InferenceError: warm start could not assimilate the batch observing through
2026-10-22T15:15:00+05:30: kind='CONTRACT_VIOLATION' field='emissions'
detail='duplicate pillar hawkes in one update batch' retryable=False
```

**Cause.** `prototype_runs/live.sqlite` holds two computed hawkes vintages for
`input_end=2026-10-22T15:15:00+05:30`:

| value | available at | bundle |
|---|---|---|
| 0.20008944992338842 | 2026-10-24T18:02:45 | `native-hawkes:802b41d1...` |
| 0.20008944992338842 | 2026-10-25T23:44:51 | `native-hawkes:49bea67e...` |

Identical in value; the same window refitted and re-registered by the run that
defeated the cadence gate. `record_daily_vintage` is idempotent on
`(producer, input_end, bundle_id)` - bundle id is part of the natural key - so
the store accepts that by design and the READER has to choose. Both bundles are
registered, so `reason_unusable` passes both, `cold_start` admitted both, and
`warm_start` put two hawkes emissions into one Kalman update, which
`filter.update` correctly refuses.

Three further duplicate groups exist, all RMT (2026-08-20, 2026-08-21,
2026-10-19). They never fired because one of each pair carries the legacy
bundle id `"original rmt"`, which is not among the 769 registered deployments,
so `reason_unusable` already rejects it. Their values differ only in the last
floating-point bit (~1e-17), i.e. the same computation re-registered, not a
scientific disagreement.

**The contract is right and was kept.** Two emissions for one pillar in one
update are ill-defined under `PILLAR_ORDER`/`Vec3`. The defect is that
`cold_start` never applied the admission rule the rest of the system states -
`live_session_pass.py` reports warmup as "one observation per distinct
input_end, the rule the standardizer admits by", and
`StandardizerHistory.assimilate` dedupes on the vintage key. A re-registration
of an already-observed window is a second REGISTRATION, not a second
observation.

**Applied** in `scripts/run_live.py`: keep one usable vintage per
`(pillar, input_end)`, chosen as the one that became **available first** - the
observation as it first existed, which is what a point-in-time restore could
have had, and deterministic regardless of row order. Every discard is recorded
in `rejected`; a discard whose value DISAGREES with the kept one says so
explicitly rather than being resolved silently. No authoritative data was
modified, and the 12 mis-spaced production fits (DEC-6) are untouched - the fix
makes the live path correct whatever the store holds.

`tests/test_live_cold_start_dedup.py` pins six properties, including the
contract violation itself, so a future change that drops the rule cannot look
harmless.

## 8. First genuine live decision, and what its mask actually is

With FIX-5 applied, a pass run during the open session at 10:04 IST produced
`outcome: live_decision_committed` - the first decision ever written to the
`live` stream (it held none; `replay` held 255).

| | |
|---|---|
| decision id | `live_shadow:live:2026-10-26T10:05:00+05:30` |
| as of / computed at | 10:05:05 / 10:05:03 IST |
| market state | **open**, `calendar_verified: true`, `ran_on_closed_market: false` |
| broker | ok, 10,255 NSE instruments, token issued 2026-10-26 05:10:05 |
| **mask** | **(false, true, false)** - RMT only |
| **CSRS** | **0.08998820433717573** |
| publication | **withheld**: `warmup_incomplete` + 97 x `bar:<SYMBOL>:not_known_at_cutoff` |

`seraph/dashboard/redesign/current_session.py` then reports
`stream='live'`, `is_live=True`, that decision id and as-of, and
`publishable=False` - so FIX-4 is now verified against a real live decision
rather than a synthesised one.

**Hawkes is not in the live mask, and I did not force it in.** Production
carries 12 hawkes observations against 251 declared *structural* absences, and
a structural absence clears the mask bit unconditionally before D4 is
consulted. Admitting Hawkes live needs **DEC-2** (the absence kind for a
between-fit session) and **DEC-3** (`h_bars[hawkes]`), both still owner
decisions. Until they are decided, a live two-pillar composite is not
reachable without manufacturing participation, which the directive forbids and
which I have not done.

So, stated against the non-interchangeable statuses: the live pipeline is
**verified with genuine live data** end to end - open market, real broker
session, official C9, persisted decision, correct publication refusal, correct
frontend display. The live composite is **single-pillar** and that is an honest
reading of the configuration as it stands, not a failure of the pipeline.

## 9. What a larger reference series actually changed (22 observations)

Measured with the official engine over the isolated store, research
configuration C1+C2 (transient between-fit absence, `h_hawkes` = 375 bars = one
measured native cycle), 253 replayed sessions. This is the comparison the
whole recovery exercise exists to settle, so it is recorded before the deeper
walk rather than after.

| | 6 observations (earlier) | **22 observations (now)** |
|---|---|---|
| Hawkes masked in | 79 of 253 | **84 of 253** |
| ECDF ranks seen | 0.5, 1.0, 1.0, 0.0, 0.0, 0.0 | **0.5, 0.0, 0.0, 0.0, 0.25, 0.4, 0.5, 0.571, 0.25, 0.0, 0.0** |
| rank distribution | boundary only | {0.0: 5, 0.25: 2, 0.4: 1, 0.5: 2, 0.571: 1} |
| latest-session rank | 0.0 | 0.0 (11 obs in window) |
| implied `x_hawkes` | 0.0000189 | **0.000104** |

**The improvement is real but partial, and the distinction matters.** With six
observations every rank was at a boundary, so the pillar contributed nothing
but an artefact. With 22, genuine *interior* ranks appear (0.25, 0.4, 0.5,
0.571) - the transform now has resolution. But the **latest** session is still
rank 0.0, and that is a property of the data rather than of the estimator: the
branching ratio declines monotonically across the entire series
(0.2425 -> 0.2003), so the newest reading is the lowest on record, and an
11-point reference spanning five months can only express that as "the
minimum".

So "lowest contagion in five months" is what the pillar is currently saying,
and that is a weakly supported statement - not because the estimator is wrong,
but because the reference window is short and trended in one direction.

**This identifies exactly what would fix it, and it is not a threshold
change.** The reference series needs to extend *backwards*, through periods
whose branching ratio was higher, so a 2026 reading is no longer the minimum by
construction. That is what the deep dated walk over the re-seeded corpus is
for, and it is the one remaining lever that does not touch a threshold, an
equation or a cadence.

Latest session 2026-10-22, for the record:

| | as shipped | research C1+C2 |
|---|---|---|
| CSRS | 0.089988204337521 | **0.045046156120032** |
| mask | (0, 1, 0) | **(1, 1, 0)** |
| effective weights | (0, 1, 0) | **(0.5, 0.5, 0)** |
| variance | 0.016409647 | 0.012973967 |
| 95% interval | - | [-0.178200, 0.268293] |
| Shapley | (0, 0.0900, 0) | **(-0.022419, +0.067465, 0)** |
| publishable | False | False (warm-up gate) |

---

## FR14 micro-flags cannot reach a portfolio — one decision needed

Full evidence in `docs/FR14-PORTFOLIO-TAXONOMY.md`. Summary for the register,
because the open item is a methodological decision, not an engineering one.

**The defect.** `portfolio_overlay` (FR43) matches a holding's *sector string*
against the FR14 micro-flag keys. The flags are named in the detector's
vocabulary (`steel`, `aluminium`, `auto_components`, `pharmaceuticals`,
`solar`); portfolios carry NSE macro-sectors (`Metals & Mining`, `Healthcare`).
The overlap is empty, so `exposedPct` reads **0.0 with a live `steel` flag
raised and TATASTEEL held**. Arithmetically right, and the opposite of the
truth.

**Why the obvious fix is wrong.** Measured against NSE's published Nifty 500
constituent list, mapping NSE industry → detector would flag **174 symbols
where the detectors measure 22**:

| detector | basket | would flag | wrongly caught |
|---|---|---|---|
| steel | 4 | 20 | 16 |
| aluminium | 3 | 20 | 17 |
| auto_components | 5 | 40 | 36 |
| pharmaceuticals | 6 | 44 | 38 |
| solar | 4 | 70 | 68 |

`steel` and `aluminium` both sit entirely inside `Metals & Mining`, so an
industry-keyed map cannot tell them apart at all — it is non-functional, not
merely lossy. Hospitals (APOLLOHOSP) would absorb a drug-tariff signal; OEMs
(BAJAJ-AUTO, MARUTI) would absorb a component-supplier signal.

**Proposed, not applied — needs owner approval.** Match on **symbol basket
membership**, using the detectors' own definition (`TARIFF_SECTOR_BASKET` /
`sector_of` in `seraph/ingestion/hawkes_universe.py`). This invents no mapping.
On the 12-holding test portfolio it moves coverage from 0 holdings / 0.00% of
value to 2 holdings / 8.97%, and lets the live `steel` flag reach TATASTEEL.
Coverage stays narrow by design: 2,684 of 2,706 corpus symbols (99.2%) are in
no basket and must keep reporting as *unknown*, never *clear*.

Approving this approves the **linkage mechanism only**. The basket contents
still carry their own "needs team confirmation before results are reported"
caveat and want Dr. Satisha's sign-off before any FR14 exposure figure goes in
the report. Open ambiguities recorded there: HINDZINC (zinc) in the
`aluminium` basket; SUZLON and INOXWIND (wind) in `solar`; the OEM/supplier
line in `auto_components`.

**Applied in the meantime, no approval required.** `exposure_state()` returns
`display=None` in the `no_coverage` state, so no view can render a misleading
0%. The three states are `measured` / `partial` / `no_coverage`.

**Also applied:** `seraph/ingestion/nse_sectors.py` fills a *blank* sector on
imports from NSE's own constituent list — PDF and Kite holdings previously had
none and collapsed into a single 100% `unclassified` bucket. A declared sector
is never overwritten; disagreements are reported (the fixture said
`LT = CAPITAL GOODS`, NSE says `Construction` — a real fixture error the source
surfaced). This is F1 reference data and decides no flag.

## 10. The 5-minute grid-gap census, and why the historical walk produced nothing

A deep dated walk over the re-seeded corpus ran 50 minutes and produced **zero**
fits. The cause is not member coverage, which earlier sections chased, but
`grid_gaps`:

```python
grid_gaps = sum(a.date() == b.date() and b - a != timedelta(minutes=5)
                for a, b in zip(times, times[1:]))
...
if coverage['incomplete_members'] or coverage['grid_gaps']:
    return dict(fitted=False, reason='Incomplete common native-bar coverage')
```

Probing five candidates directly settles it. The last row is decisive:

| candidate | incomplete_members | grid_gaps | result |
|---|---|---|---|
| 2023-06-30 | 13 | 1 | refused |
| 2023-12-29 | 15 | 1 | refused |
| 2024-03-28 | 3 | 1 | refused |
| 2025-09-30 | 1 | 2 | refused |
| **2026-03-31** | **0** | **1** | **refused** |

Perfect member coverage, still refused. **This withdraws the "91 feasible fits"
and "141 projected" figures recorded earlier in this register: both counted
member coverage only and ignored `grid_gaps` entirely.**

### The census: five discontinuities in 21 years, none recoverable

Found with a window function over the distinct bar timestamps of
`intraday_bars` (19.76M rows, 2005-2026):

| session | gap (IST) | slots (75 normal) | symbols | classification |
|---|---|---|---|---|
| 2020-03-13 | 09:20 -> 10:20 | 64 | 23 | COVID circuit-breaker halt |
| 2020-03-23 | 09:55 -> 10:55 | 64 | 23 | COVID circuit-breaker halt |
| 2022-03-07 | 09:25 -> 09:35 | 74 | 164 | market-wide 5-minute void |
| 2024-03-02 | 09:55 -> 11:30 | **21** | 164 | Saturday DR `special_live` |
| 2024-05-18 | 09:55 -> 11:30 | **21** | 164 | Saturday DR `special_live` |

**Recovery was attempted and failed, at source.** 2022-03-07 was the only
plausible acquisition defect -- one bin absent on a thin open, with 116 symbols
at 09:25 and 152 at 09:35. Re-querying Kite read-only for the eight most liquid
NSE names returned, identically for all eight:

```
RELIANCE  6 candles  09:15 09:20 09:25 09:35 09:40 09:45
```

No 09:30 candle exists at source for any liquid name. The bin genuinely had no
trades. **Zero of the five gaps are recoverable; nothing was fabricated or
interpolated.**

Note 2024-03-02 and 2024-05-18 are **already declared** in
`seraph/market_calendar/sessions.py` as `kind="special_live"` with corroborating
observations -- `calendar.is_special()` returns True for both. They are 21-slot
Saturday disaster-recovery systems tests, not market sessions.
`NativeHistory.coverage()` simply never consults the calendar.

### `grid_gaps` is scientifically right, and the all-or-nothing rule is the issue

FR10/FR11 fit a discrete-time Hawkes process on a 5-minute lattice,
`lambda_t = mu*ToD(t) + alpha*sum_k phi^(k-1) N_(t-k)`. Fitting across an
interior hole would treat non-adjacent bins as adjacent and corrupt the lag
structure, so refusing is correct. What is questionable is only that **one hole
in a ~37,000-bin window rejects the entire window.**

### Measured value of each treatment

| treatment | sessions dropped | blocking | earliest window start | fits |
|---|---|---|---|---|
| T0 strict (production) | 0 | 5 | 2024-05-21 | **21** |
| T1 exclude declared special only | 2 | 3 | 2022-03-08 | **81** |
| **T2 = T1 + boundary at halts** | 2 | 0 | 2019-10-01 | **141** |
| T3 exclude every gap session | 5 | 0 | 2019-10-01 | **141** |

T0's 21 reproduces the 22 actually held, which validates the model. **T2 and T3
recover identical counts, but T3 discards the two COVID circuit-breaker days and
the 2022-03-07 void** -- the most extreme systemic-stress sessions in the corpus
-- from a contagion model's estimation window, for no additional fits. T2
strictly dominates.

Boundary treatment needs **no new mathematics**: `excitation_path` already
resets at declared boundaries (`if session_starts[i]: exc = 0.0`, reset to
`mu*ToD(t)` per AMENDMENT-03 section 4), so a gap boundary is one additional
`True` in an array the estimator already consumes. It is also the honest claim:
nothing is asserted about an interval in which the market was not trading.

### A hazard any implementation must avoid

`manifest.n_sessions = int(new_sess[lo:hi+1].sum())` -- the **same array** feeds
the estimator's `session_starts` and the 500-session counter. Marking gap
boundaries in it would inflate `n_sessions` and silently alter the declared FR10
horizon. A correct implementation keeps two arrays: `new_sess` (date changes,
for counting) and `new_segment` (for the estimator), with a test asserting
`n_sessions == 500`.

## 11. DEC-1, measured properly -- and two of my own numbers withdrawn

The FR28 rank is `F_hat(x) = (1/n) sum_s 1{X_s <= x}`. The quantity governing
its variance is the long-run variance of the **indicator** process
`I_s = 1{X_s <= x}`, not of the series `X`:

```
Var(F_hat(x)) = sigma2_LR / n,   sigma2_LR = sum_k Cov(I_s, I_{s+k})
```

estimated causally with a Bartlett/Newey-West kernel on the trailing window.
Measured on the archived 473-observation series, at the median, against the
binomial `p(1-p)/n`:

| bandwidth L | HAC SE | ratio vs binomial | honest n_eff |
|---|---|---|---|
| 1 | 0.03205 | 1.39 | 243 |
| 5 (Newey-West rule of thumb) | 0.05367 | 2.33 | 86.8 |
| 10 | 0.07055 | 3.07 | 50.2 |
| 30 | 0.10790 | 4.69 | 21.5 |
| **50** | 0.12421 | **5.40** | **16.2** |
| **75** | 0.12965 | **5.64** | **14.9** |
| 150 | 0.11374 | 4.95 | 19.3 |

The estimate plateaus at `L ~ 50-100`. The indicator's own autocorrelation says
why: lag-1 **+0.943**, lag-10 +0.708, lag-25 +0.419, **first non-positive at
lag 47**.

**Two earlier figures in this register are withdrawn.**

1. "a binomial SE understates the rank SE by ~sqrt(IAT) = 7.31x" applied the
   **series** IAT (53.38) to the **indicator**, which is not the right object.
   It over-stated the effect.
2. The Newey-West rule-of-thumb bandwidth `L = floor(4(n/100)^(2/9)) = 5`
   under-states it by a further ~2.3x, because it truncates a dependence that
   measurably runs to lag 47.

**The defensible figure is ~5.4x**, with honest `n_eff ~ 15-16` of 473 nominal
fits at the median rank.

**DEC-1 recommendation, now concrete.** Propagate
`raw_variance = sigma2_LR_hat / n` for the Hawkes rank, with `sigma2_LR_hat` a
Bartlett HAC estimate on the indicator sequence and the bandwidth chosen from
the data -- the first non-positive indicator autocorrelation lag, not the
n-based rule of thumb. It is causal, model-free, computable from the window
already held, and reduces exactly to `p(1-p)/n` when the indicator is serially
uncorrelated. It remains the owner's decision because today **no pillar
supplies any estimation variance at all** (0 of 777 vintages), so this changes
what C8 assimilates.

---

# Addendum: Hawkes normalisation verdict and the two-pillar shadow comparison

Directive-12 items 2-5. All figures measured, read-only, against
`warm-isolated.sqlite` (the isolated research store) and
`prototype_runs/live.sqlite` (authoritative replay, opened `mode=ro`).

## 1. The reconciled fit count

The targeted 2025-07-01 epoch rebuild was allowed to run to completion rather
than restarted. Counted directly from the store, not projected:

| | |
|---|---|
| fits before the stock pre-open registrations | 42 |
| fits after (walk finished 17:02:47) | **64** |
| span | 2025-07-23 .. 2026-10-22 |
| by year | 2025: 22, 2026: 42 |
| value range | 0.200089 .. 0.350328 (spread 0.150239) |

The walk exited cleanly and its self-report reconciles **exactly** with an
independent count of the store: `admitted_before: 42`, `fits_performed: 22`,
`admitted_after: 64`, `errors: []`. Remaining rejections over its 126 candidate
cadence points: **88 `refit_not_due`** (correct -- the five-session cadence) and
**16 `Incomplete common native-bar coverage`** (the residual HFCL/WEBELSOLAR/
INOXWIND blockers, unchanged).

`prototype_runs/native-hawkes-warmup-status.json` is **not** the reconciliation
source: it records a *plan-only* invocation from 12:48 (`note: plan only; pass
--execute to fit`, `fits: []`). The executing walk writes fits to the store, so
the store is the count of record.

## 2. Is rank 0 accurate, or an artefact? Both, in a specific sense

**Accurate about the statistic.** The latest fit is genuinely the minimum of its
own 60-observation reference, and the archived 473-observation series
independently puts its own latest value at rank 0.0042. Two differently-scaled
estimators agree that measured intraday contagion in late 2026 is at a historic
low. Nothing is forcing that reading.

**Uninformative about systemic risk**, which is what the CSRS claims to measure.
Two independent lines of evidence:

*Nonstationarity.* The reference window is dominated by trend, and recovering
more history made this **worse, not better**:

| reference size | Kendall tau | linear trend R^2 |
|---|---|---|
| 46 observations | -0.9246 | 0.8643 |
| 59 observations | -0.9335 | 0.9498 |
| **63 observations (final)** | **-0.9427** | **0.9667** |

Three measurements, one direction. The trend share rose monotonically as
genuine history was recovered -- 0.8643 -> 0.9498 -> **0.9667** -- and the
latest rank stayed at exactly 0.0000 throughout.

Every recovered 2025 fit (0.337-0.350) lies *above* the latest (0.2001), so each
one steepens the decline. **Extending the reference backwards cannot resolve the
pinning and provably aggravates it.** An ECDF percentile is a calibrated
transform only on an approximately stationary reference; at 95% trend it has
degenerated into a saturated trend detector.

*Construct validity.* On the project's own labelled epochs, using the archived
series (the only one spanning them), the measure elevates in **2 of 4**:

| epoch | break | mean n | percentile |
|---|---|---|---|
| ilfs_2018 | 2018-09-21 | 0.107248 | **75.6%** |
| covid_2020 | 2020-02-20 | 0.091112 | 33.8% |
| tightening_2022 | 2022-01-05 | 0.110601 | **84.2%** |
| tariff_2026 | 2026-02-01 | 0.081014 | 21.8% |

It sits **below median during COVID**. This corroborates FR13 v4's own text,
which already declines to call the branching ratio a forward alarm
("approximately no skill at 15m/30m/1h/2h horizons").

**CORRECTION to an earlier statement in this register.** I wrote that the series
declines monotonically so each new fit is the new minimum "by construction".
That is false: 27 of 60 fits had a causal rank above zero (up to 0.50 early on,
when the window held only a handful of observations). The accurate claim is
narrower and sufficient: **every 2026 fit ranks in the bottom 16% (mean 0.026)**,
35 of 63 at exactly zero, and the latest is the minimum. The value would have to
rise **+32.5%** to reach the median of its own reference.

## 3. Bounded normalisation options (item 3)

| option | latest rank | verdict |
|---|---|---|
| **A** ECDF on levels (current FR28) | 0.0000 | accurate about the statistic |
| **B** ECDF on trend residuals | 0.9310 | **rejected: changes the economic meaning** |
| **C** longer / stationary window | n/a | **rejected: the data does not exist** |
| **D** keep A, add a reference-validity gate | 0.0000 | **recommended; forces nothing** |

B is causal and needs no future data, and it is the reason this comparison was
worth running: it would report the **93rd** percentile where A reports the 0th,
from the same observations. That is not a tie-break between two estimates of one
quantity -- B answers "is contagion above its recent trajectory" and A answers
"is contagion high". Directive 12 protects the latter meaning, so B is rejected
despite being available and despite being the only option that produces a
non-degenerate number. C is unavailable because the native intraday corpus
begins 2019-10-01.

**D is the recommendation**: leave the transform alone and gate on whether the
reference is fit to rank against.

## 4. The reference-validity gate, jointly with DEC-1 and DEC-5 (item 4)

The gate must not reject a genuinely low reading. It is therefore defined on the
**window only** and never reads the current value. Tested on four windows:

| case | trend R^2 | rank | gate |
|---|---|---|---|
| real Hawkes window | 0.9667 | 0.0000 | WITHHOLD |
| stationary window, value = **its minimum** | 0.0438 | 0.0000 | **PASS** |
| stationary window, value = median | 0.0438 | 0.5000 | PASS |
| trending window, value = median | 0.9985 | 0.5000 | WITHHOLD |

Row 2 is the required property: a genuinely extreme-low reading in a stationary
window **passes**. Row 4 confirms the gate keys on the window, not the reading.

The three conditions measure different things and none substitutes for another:

| condition | question | on the current window |
|---|---|---|
| DEC-5 | is there **enough** history | now passes (64 of 50) |
| DEC-1 | how **precise** is the rank | reports it as *precise* |
| gate | is the reference **fit for ranking** | **fails at 97% trend** |

DEC-1 cannot catch this pathology and would actively mask it: its HAC variance
is *smallest* at the distribution edge because `p(1-p) -> 0`, so a trend-pinned
rank is reported as precisely estimated. Only the gate registers the problem.
This is why DEC-1 and DEC-5 must not be approved as a pair without it.

## 5. Two-pillar shadow comparison (item 5) -- the decisive result

The composite level is exactly computable without the Kalman covariance, because
`CSRS = sum_j xi_j (w_j^(m))^T x_hat` depends only on weights, mask and x_hat.
The active artefact `349a6874...` carries **uniform** per-regime weights and mask
profile `(T,T,F)`, so the masked renormalised weights are exactly `(0.5, 0.5)`,
and the stored RMT-only csrs *is* `x_rmt`. Variance and the FR29 interval need
`P` and are **not** reproduced here.

Over the 254 replay decisions carrying mask `(F,T,F)`, 2025-10-14 .. 2026-10-23:

| series | mean | max | >= amber (0.5) | >= red (0.75) |
|---|---|---|---|---|
| RMT-only (official) | 0.2499 | 0.9999 | **49** | **13** |
| RMT+Hawkes (shadow) | 0.1400 | 0.5831 | **6** | **0** |

Admitting Hawkes **lowers** the composite in **246 of 254 decisions (96.9%)**,
mean change **-0.1099**, and **eliminates all 13 red alerts and 43 of the 49
amber alerts**. Within +/-45 days of the tariff_2026 break it cuts the mean by
**-29.2%**.

These figures are stable: recomputed at 60 and again at the final 64 fits they
moved by less than 0.001, so the conclusion does not depend on the last few
fits landing.

So the pillar does not merely add little -- at the weights actually in the
artefact it would **suppress the warning system's entire top-end response**.
This is the independent confirmation of the negative Shapley (-0.022475)
measured earlier.

**The deeper finding is about the weights, not about Hawkes.** The artefact has
`"epochs": []` and uniform `w` -- it was **never calibrated**. Admitting any
second pillar at a 1/3 uniform weight is unjustified regardless of that pillar's
quality, because nothing established that weight.

## 6. Why item 5 cannot be completed as specified -- structural, not a backlog

A fit needs 500 sessions of complete basket coverage and the native intraday
corpus begins **2019-10-01**, so the earliest conceivable native fit is ~2021-10
and the earliest actual fit is **2025-07-23**.

| epoch | break | coverable by a native Hawkes fit |
|---|---|---|
| ilfs_2018 | 2018-09-21 | **no** -- predates the corpus |
| covid_2020 | 2020-02-20 | **no** -- predates any possible fit |
| tightening_2022 | 2022-01-05 | **no** -- predates any possible fit |
| tariff_2026 | 2026-02-01 | **yes** |

**One of four.** No further backfill creates intraday bars for 2018 or 2020. One
event yields one lead time, no false-warning rate and no missed-event rate, so
lead time, false-warning frequency and missed-event counts are **not estimable**
and are reported as not estimable rather than computed from n=1.

This also blocks the apparent fix. Calibrating the fusion weights needs labelled
epochs where both pillars have values -- the same single epoch. **Two-pillar
weights cannot be calibrated on n=1.**

The only route that reaches four epochs is to calibrate on the **archived**
series, whose ECDF rank is scale-free even though its level is not comparable
(archived n in 0.048-0.121 against native 0.167-0.259). That route rests on an
assumption that must be stated and tested, not assumed: that a rank within
archived history and a rank within native history denote the same market state
despite coming from differently-scaled estimators. And its likely outcome is
visible in advance -- a measure that elevates in 2 of 4 epochs and sits below
median during COVID will calibrate to a weight at or near zero.

## 7. Verdict

**NO-GO for official two-pillar scoring.** Three independent blockers, any one
of which is sufficient:

1. the reference window is **96.7%** trend, so the ECDF rank is not a
   calibrated percentile (item 2);
2. the fusion weights were never calibrated (`epochs: []`), so the 0.5/0.5 that
   admission would imply is arbitrary (item 5);
3. at those weights the pillar removes every red and 88% of amber alerts, and
   the statistic fails to elevate in half the labelled stress epochs (item 5).

Reaching the DEC-5 count of 50 was necessary and is now satisfied at **64**. It
was never sufficient, and the count was never the binding constraint.
