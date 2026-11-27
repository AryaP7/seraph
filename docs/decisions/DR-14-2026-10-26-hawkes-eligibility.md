# DR-14 — Hawkes D2/D4 eligibility: absence kind, and the D4 staleness scale

**Date:** 2026-10-26
**Raised by:** the multi-pillar CSRS completion work. Hawkes appeared in no
availability mask, in replay (10 of 253 sessions) or live (0), while the native
producer was registering genuine fits.
**Status:** §1 **decided and implemented** as a defect repair against DR-01 §4.
§2 is **open and needs the owner** — it is a deviation from a documented
ARCHITECTURE initialisation, so it is not mine to take.
**Supersedes:** nothing. All prior evidence preserved; no threshold, equation,
window, cadence or validation protocol is changed by §1, and §2 proposes none.

---

## 0. Two separate gates, and which one binds where

Hawkes was excluded by **two independent mechanisms**, and they bind in
different paths. Separating them is most of the work:

| gate | binds in | mechanism |
|---|---|---|
| absence **kind** | historical replay | `structural` clears the D2 bit unconditionally, *before* D4 is consulted |
| D4 **staleness scale** `h_bars[hawkes]` | **live** | a carried-forward `observed` fit saturates, and saturation clears the bit |

Measured, isolated store, 22 fits, 253 replayed sessions:

| configuration | Hawkes masked in |
|---|---|
| as shipped (`structural`, h = 1) | **10** of 253 |
| absence kind corrected (`transient`, h = 1) | **102** |
| both corrected (`transient`, h = 375) | **103** |

So in **replay** the absence kind is the whole story and `h_bars` is worth one
session. In **live** the opposite holds: production's newest Hawkes vintage is
a genuine computed fit at 2026-10-23T15:15 with no absence row after it, so
as-of selection picks it, its status is `observed`, and `h_bars` alone decides.

An earlier note in the decision register claimed neither correction worked
alone. That was wrong and is withdrawn: `_snapshot` clears the bit only for
`observed and saturated`, so a `transient` pillar stays in the mask whatever
D4 does — which is exactly what AGENTS.md §5 says transient means.

---

## 1. Decided — the absence KIND is read from the store, not asserted

**The question.** `scripts/run_daily.py` declared, for every session:

```python
absence="structural", reason="no_data_coverage",
detail=dict(reason="No fresh Hawkes estimate is supplied by this daily job. ...")
```

AGENTS.md §5 defines `structural` as "cannot exist for this period". The
declared reason is a fact about *this job*, not about existence — and
`seraph/pillars/hawkes/runtime.py`, the native producer, classifies the
identical condition as `absence='transient'`. Two producers disagreed about one
condition.

**This is audit finding A02 in a second code path.** DR-01 §4, adopted and
implemented, already states the rule and the consequence:

> "Absence type is declared, never inferred. … Guessing `structural` was audit
> finding A02: it dropped a temporarily unavailable pillar out of the D2 mask,
> defeating the `R → ∞` mechanism SPEC objective O6 relies on."

It is worth being precise about *why* the original was reasonable. The module's
own docstring recorded the premise: "`intraday_bars` is empty, and filling it
needs a Kite Connect subscription and a daily interactive login". Under that
premise no Hawkes score could exist and `structural` was correct. The premise
has since expired — `intraday_bars` holds 19.76M bars and the native producer
registers fits — so the classification cannot stay asserted.

**Decided.** The kind is decided from the store, per session:

- a **registered computed** Hawkes fit with `input_end` at or before the
  session ⇒ a score demonstrably exists and is merely not refreshed here
  ⇒ `transient` / `insufficient_history`, and D4 age-inflation handles it;
- otherwise ⇒ `structural` / `no_data_coverage`, unchanged.

`latest_native_fit(store, cutoff)` implements the test. An `origin='archived'`
snapshot does not count (it is not a current estimate), nor does a valueless
vintage, nor a fit dated *after* the session — that last one keeps the
classification point-in-time.

**Self-limiting by construction.** On a store with no native fit this
reproduces the previous behaviour exactly, so the archived-era replays and the
existing closeout contracts do not move. `tests/test_closeout_input_contracts.py`
still asserts all-`structural` on an empty store and still passes.

**Effect.** D2: the bit stays set between fits. D4: the carried-forward state
ages as designed. **Publication: no effect at all** — `MIN_WINDOW_OBS` stays
252 and every session remains withheld, which is the point. This cannot cause
an unsupported score to be published.

**Magnitude, stated plainly.** 92 of 253 replayed sessions change their CSRS.
That is large because the defect was large, not because the repair is
aggressive. If the owner disagrees with the classification, reverting is one
conditional in `run_daily.py`.

**Pinned by** `tests/test_hawkes_absence_kind.py` (8 tests), including that the
kind drives the D2 bit end to end and that the warm-up threshold is untouched.

**Rejected alternative.** Writing *no* vintage when the job has no estimate.
DR-01 §3 ("the previous vintage stands") would then select the real fit as
`observed`, which is arguably richer — but it loses the audit record that the
job ran without an estimate, and it makes `h_bars` load-bearing in replay too.
Keeping an explicit declared absence is what the native producer does.

---

## 2. OPEN — `h_bars[hawkes]`: which cadence is Hawkes's staleness scale?

**This one needs the owner, because ARCHITECTURE states the current value.**

### The documented rule

`docs/ARCHITECTURE.md` §745: `h_p` is "initialised to the pillar's **native
update cadence** — Hawkes 5 min, RMT 1 trading day, Hamilton 1 trading day",
and `DEFAULT_H_BARS = (1.0, 75.0, 75.0)` implements exactly that. Per AGENTS.md
§1 the docs win, so this is a deviation to be asked about, not taken.

### The mathematics, measured not asserted

D4: `R(Δ) = R₀ + (R_max − R₀)(1 − e^{−Δ/h})`, `R_max = 100·R₀`, saturation at
`0.95·R_max`. Inverting gives a scale-free threshold:

```
Δ_sat = h · ln(1 / (1 − 0.95·(1 − 1/100))) = 2.9856819377 · h
```

independent of `R₀`. The Hawkes refit cadence is 5 sessions = 375 bars.

| h (bars) | Δ_sat (bars) | = sessions | % of Hawkes's own refit cycle |
|---|---|---|---|
| **1** (shipped) | 2.99 | 0.040 | **0.80%** |
| 5 | 14.93 | 0.199 | 3.98% |
| 75 | 223.93 | 2.99 | 59.71% |
| **375** | 1119.63 | 14.93 | **298.57%** |

RMT, at h = 75 against a 1-session cadence, gets **298.57%** of its own cycle.
Hawkes at h = 1 gets **0.80%** — a factor of **375** less proportional
tolerance than the pillar it is averaged with.

**The measured live consequence.** At the 2026-10-26 10:05 live decision the
carried-forward fit was **13.02 trading bars** old:

| h | R(13.02) | saturated (R ≥ 1.9) | D2 bit |
|---|---|---|---|
| **1** | **1.999996** | **yes** | **CLEARED** |
| 75 | 0.335546 | no | kept |
| 375 | 0.087566 | no | kept |

So `h_bars[hawkes] = 1` is precisely and solely why Hawkes is absent from the
live mask. Note the freshest fit that can physically exist — 15:15 at the
continuous-session close — is already excluded at a 15:30 decision, by 3.00
bars against a 2.9857-bar threshold.

### Why the documented value may rest on a category error

There are two different freshness notions, and `h_p` can only encode one:

1. **the emitted observation's refresh rate** — `DECLARED_CADENCE["hawkes"] =
   "bar_close"`, i.e. 5 minutes; and
2. **the fitted model's age** — the branching ratio `n/(1−n)` is a parameter of
   a 500-session MLE refit **every 5 sessions**.

The emitted value is case 2: it is a property of the fit and **does not change
bar to bar**. Between refits the same number is re-emitted. So "native update
cadence" for Hawkes is arguably 5 sessions, and "5 min" describes how often the
pillar is *polled*, not how fast its information decays.

The pillar's own persistence supports that reading. Measured on the archived
473-observation series at its native 5-session spacing: **lag-1 autocorrelation
0.9754**. The statistic retains 97.5% of its correlation across one full refit
cycle, so declaring it stale after 2.99 *bars* (14.9 minutes) is inconsistent
with its measured behaviour.

### Options

| | value | Δ_sat | effect | risk |
|---|---|---|---|---|
| **A** | `h_hawkes = 375` (refit cadence) | 14.93 sessions | proportionally identical to RMT; eligible across its whole cycle | admits a fit up to 5 sessions old at modest inflation; justified by lag-1 acf 0.9754, but it *is* a tolerance for staleness |
| **B** | `h_hawkes = 75` (1 session, as RMT/Hamilton) | 2.99 sessions | eligible for ~60% of each cycle | Hawkes drops out in the last ~2 sessions of every refit cycle — an intermittent pillar, which makes the composite's basis change session to session |
| **C** | keep `h_hawkes = 1` | 2.99 bars | status quo | Hawkes can never contribute live; the composite is permanently RMT-only, and the three-pillar objective is unreachable by construction |
| **D** | MLE-fit `h_p` | — | SPEC's OQ10/D4 resolution already says `h_p`, `R_max/R₀` and `Q_proc` "remain MLE-fitted" | the honest long-run answer; needs a fitting protocol that does not exist yet |

**Recommendation: A, as an interim, with D as the standing target.** A is the
only option under which Hawkes is eligible across its own refit cycle, it makes
the two pillars proportionally symmetric rather than privileging RMT by 375×,
and it is a faithful reading of ARCHITECTURE's own stated principle once
"native update cadence" is taken to mean the cadence at which the emitted
quantity is actually recomputed. It should be recorded as a deviation from the
ARCHITECTURE line and revisited when D4's parameters are fitted per OQ10.

**What A does *not* do.** It does not change the publication gate, the window,
the refit cadence, the model, or `MIN_WINDOW_OBS`. A live composite admitting
Hawkes under A would still be **withheld** for warm-up. It changes which
pillars are *measured*, not what may be *published*.

---

## 3. What is still blocked after both

Even with §1 applied and §2 approved, the Hawkes contribution is **not yet
scientifically validated**, and the reason is normalisation, not eligibility:

- the FR28 reference requirement is **unreachable**: against the real NSE
  calendar, every five-year window in 21 years holds 246–249 possible fits at
  cadence 5, best **249**, against `MIN_WINDOW_OBS = 252`. 252 fits at cadence
  5 needs 1,260 sessions = **5.08 calendar years**, i.e. more than the window
  itself. This is a unit error — 252 is a per-year *trading-day* count used as
  a per-window *observation* count. One trading year of Hawkes observations is
  **247.80 / 5 ≈ 49.6**, not 252;
- the reference series is **low-information by design**: consecutive fits share
  495/500 = 99.0% of their input, integrated autocorrelation time is **53.38**,
  so 473 nominal observations carry the information of **8.86**. Even reaching
  252 would give an effective sample size near **4.7**. Only **2.48**
  non-overlapping fits fit in a five-year window;
- consequently any uncertainty propagated for this pillar must be
  **dependence-aware**; a binomial `p(1−p)/n` would understate the rank SE by
  **7.31×**.

These are recorded separately in `docs/DECISION-REGISTER-2026-10-26.md`. They
gate **publication**, never the D2 mask, so they do not block §1 or §2 — but
they do mean a Hawkes-bearing composite must stay withheld until the reference
requirement is restated in a cadence-aware form the owner approves.
