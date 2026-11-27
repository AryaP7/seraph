# SERAPH — demo brief

One page, for running the console in front of an audience.

## Start it

```powershell
$env:SERAPH_REDESIGN_ROLE = 'regulator'
.\launch_redesign.ps1 -NoNewsWorker -Port 8520
```

Then open <http://127.0.0.1:8520>.

`-NoNewsWorker` stops the acquisition worker fetching mid-demo. **No Kite
token is needed**: every screen reads stored data, and nothing in the viewing
path makes a broker call. A fresh token would change the age stamp on the live
decision and nothing else, because publication is gated on the standardizer,
not on the feed.

The role matters. In `retail`, PILLARS, FORECASTS and EVALUATION withhold
their contents by design, so a reload into retail looks like four broken
screens. The environment variable above makes `regulator` the landing role, and
it survives a reload.

## Run the walkthrough

Press **D**, or click **DEMO** in the header. It walks nine views on a timer,
captioning each one in the breadcrumb with a progress rail across the top.
**Esc** stops it, so does clicking DEMO again, and so does clicking any nav
entry — which hands control straight back to you mid-sentence.

The demo drives the same `show()` the nav does. There is no demo-only
rendering path, no substituted data and no bypassed gate, which is the point:
what the audience sees is the application.

The 30-second news poll stands down while the demo runs, so the page will not
dim for a rebuild in the middle of a sentence.

## The nine beats

| # | View | The line to land |
|---|---|---|
| 1 | CURRENT | A real live composite — and it is **withheld**, because Hawkes has 12 of the 252 observations the standardizer needs. |
| 2 | RISK MAP | Real NSE geography. Anything resting on simulated data is tagged FABRICATED PREVIEW, on screen, always. |
| 3 | CONSOLE | The composite against the NIFTY 500, with the availability mask showing which pillars are actually in it. |
| 4 | PILLARS | Hawkes, RMT, Hamilton — the fitted internals, not a summary. |
| 5 | SIGNAL FEED | The news channel. Deliberately a separate colour language; it never touches a pillar measurement. |
| 6 | EARLY WARNING | 7.27% against a calibrated 12.52% threshold. The UNVALIDATED banner sits under the number it qualifies. |
| 7 | EVALUATION | Pre-registered design, then the leave-one-pillar-out ablation. |
| 8 | HEALTH | What is stale and what is broken, stated rather than hidden. |
| 9 | METHOD | C2 → C9, the whole pipeline, with the run and date it was computed from. |

## What not to claim

The system's own screens say it has **no demonstrated predictive skill**, the
live composite is **withheld**, and the CSRS currently rests on **one of three
pillars**. Those are deliberate and they are load-bearing for the viva. The
demo is strong on engineering — ~9.75M intraday bars, a 2,773-test suite, a
3D globe over real geography, fourteen wired views, and a system that refuses
to publish when it is not entitled to. "It tells you when it does not know" is
the strongest line available. Selling it as a crash predictor is the one way
to lose the room in questions.

## If something goes wrong

- **Four screens look empty** — you are in retail. Click REGULATOR.
- **The page dims and says "Building the news channel"** — a rerun; it clears
  in a few seconds. It cannot happen while the demo is running.
- **A view looks stale** — the banner states the age. That is the honest
  answer, and it is the designed behaviour, not a fault to apologise for.
- **Classic is the fallback**: `.\launch_prototype.ps1`, port 8512. Unchanged.
