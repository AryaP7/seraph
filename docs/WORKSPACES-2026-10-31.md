# Added workspaces — inventory, rollback, limitations

Three workspaces were added **around** the redesigned console on
2026-10-31: a Global Risk Command Centre, a Quantitative Research Lab and an
Intelligence Feed with an Intelligence Graph. This file exists for one
reason: so the next person can remove them completely, or know exactly what
they are looking at, without reading the diff.

Everything else about them is documented in the files themselves.

## State this was built on

| | |
|---|---|
| Branch | `seraph/engineering-completion` |
| HEAD at start | `d391dba4e147709aac4262abb47ce05ba0f317b8` — *"Checkpoint: a validated fallback point"* |
| Working tree at start | **dirty** — 39 modified, 30 untracked, from earlier sessions |
| Committed | **nothing.** No commit, no push, no branch created. |

The tree was already dirty, so this work was kept to files nobody else had
open and to clearly-marked hunks in three they did.

## Files added

```
seraph/dashboard/redesign/workspace_payload.py          read-only adapters
seraph/dashboard/redesign/console_component/workspaces/ ws.css + 4 JS modules
seraph/dashboard/redesign/console_component/format.js   vocabulary, client side
seraph/dashboard/redesign/vocabulary.py                 vocabulary, server side
seraph/dashboard/redesign/console_component/tools_ui.js rebuilt Tools workspace
scripts/build_research_atlas.py                         offline atlas builder
artefacts/research_atlas/                               the atlas it writes
tests/test_workspace_payload.py                         16 tests
tests/test_workspaces_isolation.py                      22 tests
tests/test_console_viewport_and_lifecycle.py            18 tests
tests/test_tools_workspace.py                           17 tests
tests/test_vocabulary.py                                26 tests
```

Deleting the three workspace paths removes the added workspaces.
`format.js` and `tools_ui.js` are separately removable: both are loaded by
one `<script>` tag each and both have a working fallback in `bridge.js`
(`jsonRaw`/`esc` and `toolsLegacy()` respectively).

## Existing files modified

Three files, seven hunks, every one marked `ADDED WORKSPACES`.

| File | Hunk | Why it could not be avoided |
|---|---|---|
| `console_component/index.html` | `<link>` to `workspaces/ws.css` | a stylesheet has to be referenced from the document |
| | `window.SERAPH_GEO = DATA` | the country outlines are already in this file; the alternative was a second 113 KB copy that can drift |
| | `<div id="sw-entries">` after `</header>` | the three entry buttons; put in a strip of their own, *not* in the fourteen-entry nav |
| | four `<script src="workspaces/...">` | loaded after `bridge.js` so the console is bound first |
| `console_component/bridge.js` | `try{ SERAPH_WS.data(data) }catch` | the one call into the workspaces; guarded so a defect cannot reach the console's render |
| | `SERAPH_WS.isOpen()` in the 30 s news poll | a rerun re-renders the component mid-presentation |
| `redesign/app.py` | `_workspaces()` + one guarded call + `composite` lifted to a local | one payload key, built behind one `try` |

## Second pass — what else changed in the console itself

The refinement round touched the console's own layout and language. Each
hunk is marked `VIEWPORT:`, `LANGUAGE:`, `LIFECYCLE:`, `MARKET TAPE:` or
`TOOLS:` in the source.

| Area | What was wrong | What it is now |
|---|---|---|
| Shell layout | `display:grid` with four explicit rows and **nine** children, so `main` and the four view sections sized to content and `overflow:hidden` clipped them. The METHOD view measured **11,777px inside a 1050px window** and `window.scrollTo` was a no-op. | `display:flex;flex-direction:column`; the one displayed region carries `min-height:0` and scrolls. |
| Frame height | hardcoded `setFrameHeight(1050)` | `viewportHeight()` reads `window.parent.innerHeight`, falls back twice, and only sends a changed value. |
| Size floors | `#shell{min-height:980px}`, `main{min-height:700px}` | removed; a 1366×768 browser has ~640px of content area. |
| Status banner | three wrapped lines, ~170px, on every page: run hash, two ISO timestamps, calendar state, feed string, worker heartbeat | a 30px strip — *"Historical replay · Data through 30 Apr 2020 · 6.5 years ago · Feeds disconnected"* — with everything else behind **System details**. |
| Structured values | `json()` was `<pre>` + `JSON.stringify` | a definition list; `jsonRaw` kept for technical-detail panels. |
| Field names and enums | rendered verbatim: `warmup_incomplete`, `not_a_session`, `NOT_PRODUCTION`, 64-char hashes, full ISO timestamps, file paths | `kv()` routes both sides through `format.js`. |
| News channel | built eagerly on first render inside `st.spinner`, ~26s, blocking the whole app — including when opening an unrelated workspace | `status:"not_built"` until a news surface asks; no page-level spinner; the 30s poll is scoped to SIGNAL FEED. |
| Market tape | a hardcoded array of eight invented index levels plus "1,019 desks" | real adjusted closes from `daily_prices`, stamped with the session, from `artefacts/research_atlas/market_tape.json`. |
| Intelligence graph | clamped displacement but not velocity (repulsion reached 260,000); depended on `requestAnimationFrame`, which fires **zero** times in this iframe | velocity clamped, bounded box, deterministic seeding, settles synchronously, fit-to-view, reset/zoom controls. |
| Tools | one long document of raw textareas, default buttons and `JSON.stringify` output | a tool rail with one open tool; holdings table with NSE symbol/sector lookup, CSV import and validation; stress test that refuses excluded inputs; playbook as a card. Ops unchanged. |
| `D2` / `FR28` / `FR14` on screen | architecture and requirement identifiers used as panel subtitles and chip labels | plain descriptions. The identifiers stay in docstrings, comments and the traceability table. **Zero** remain in rendered strings. |
| Withheld-reason list | `warmup_incomplete, bar:ADANIENT:not_known_at_cutoff, bar:ADANIGREEN:not_known_at_cutoff (+42 more)` | *"Model still warming up; 44 market bars were not available at the cutoff"* — grouped and counted, nothing dropped |
| Sector stress rows | four `<small>` runs that `innerText` joined with nothing between them: *"…mechanismsseverity minor · evidence medium"* | a card: headline, severity chip, identified exposure, then labelled fields; the "direction not established" caveat said once |
| Strategic Assets | `power_station · 2600 MW`, and a hardcoded list of **13 invented sites** carrying invented proceedings | the registry's real entries with operator, capacity and a source link, plus a stated coverage limit (27 generation sites + 1 plant, two operators) |
| Invented regulatory claims | `AD`, `ASSETS`, `NODES`, `SIGNALS` and `CRAWL` asserted named proceedings — "EU AD proceeding AD-712 · provisional duty 12-18% indicated", "USTR opens Section 301 review…", "RBI flags concentration risk…" | **68 fact-asserting strings blanked, two headline literals emptied.** Zero invented proceedings remain in code. |

## Rollback

```bash
# 1. the new code
rm -rf seraph/dashboard/redesign/console_component/workspaces \
       artefacts/research_atlas
rm seraph/dashboard/redesign/workspace_payload.py \
   scripts/build_research_atlas.py \
   tests/test_workspace_payload.py tests/test_workspaces_isolation.py

# 2. the second-pass files, each with a fallback already in bridge.js
rm seraph/dashboard/redesign/console_component/format.js \
   seraph/dashboard/redesign/console_component/tools_ui.js \
   tests/test_console_viewport_and_lifecycle.py tests/test_tools_workspace.py

# 3. every hunk in an existing file, findable by one grep
grep -rnE "ADDED WORKSPACES|VIEWPORT:|LANGUAGE:|LIFECYCLE:|MARKET TAPE|TOOLS:" \
  seraph/dashboard/redesign/
```

Remove each marked block, re-inline `CS.composite_status(...)` in
`V.current(...)`, and the console is byte-identical to its pre-sprint state.
Nothing was migrated, no schema changed, and no stored data was written, so
there is nothing else to restore.

**Classic is untouched.** `launch_prototype.ps1` on port 8512 was not opened
during this sprint.

## What is real on these surfaces

Worth knowing before demonstrating them, because several are deliberately
unflattering.

* **Spectra are computed, not read.** `rmt_output` holds 0 rows in this
  installation, so `build_research_atlas.py` recomputes each spectrum with
  C6's own `_correlation` and `mp_bounds` over `universe_snapshots`
  membership and `daily_prices`. 4.86 M price rows, 5,410 sessions, 1,111
  symbols, T = 1000.
* **The 2008 trough is not in the atlas and is not approximated.**
  `daily_prices` begins 2005-01-03 and the window is 1000 sessions, so the
  first window that closes is 2009-01-09. The GFC entry spans the collapse
  and says so.
* **`hamilton_output`'s regime columns are unpopulated.** 5,156 rows: the
  covariates (AR_t, BAS_t, RV) are all distinct and real; ξ is exactly
  (1, 0, 0) and `p_hat_22`, `p_hat_33`, `lsd_t`, both half-lives and the
  uncertainty are exactly 0 on **every** row. The Lab reports this instead
  of plotting a market that was calm through March 2020. The archived 2020
  replay does carry a real posterior and is shown separately.
* **Clusters are the acquisition layer's syndication groups**, not a
  semantic model. 19,840 stories, 4,324 groups, 22 sources.
* **Entity links are string matches** against a 58-entity curated registry,
  52 of which appear in the corpus. A ticker-shaped alias must match the
  headline's own capitalisation and any other single word must be ≥ 5
  characters — without that rule `OIL` claimed every headline containing
  "Oil".
* **`stories.corrects` is a supersession pointer, not an erratum.** Reading
  it as a correction labelled 123 of 140 clusters "corrected".
* **Geography is source jurisdiction and story counts.** SERAPH measures no
  geographic risk, so none is drawn. 9 of 22 sources have a registered
  jurisdiction; the other 13 (16,381 stories, NSE among them) are listed as
  unplaced rather than assigned a plausible capital.
* **Display rights are enforced in the adapter.** A source that permits
  fetching and processing but not display contributes headline, link,
  timestamps and hash only, and the panel says so.
* **The CSRS gauge renders absence as absence.** A withheld composite is
  never drawn as 0.0.

## Known limitations

* The Intelligence Graph carries 34 of the filtered clusters,
  entity-bearing first. That is a selection for legibility and the panel
  states it.
* The correlation surface is **rank-one** — `λ₁ ν₁ ν₁ᵀ` over the 22 largest
  loadings. The full matrix is not carried in the payload and is not
  reconstructed.
* Ω_t and V_t are not drawn in the Lab: both are differences between
  adjacent sessions and the atlas stores strided windows. The console's
  PILLARS view has them per session.
* The atlas is built by hand. A console on a machine where
  `build_research_atlas.py` has not run shows the Lab reporting that, not an
  empty chart.
* Below about 900 px wide the Command Centre's overlay panels overlap. The
  layout was verified at 1920×1080 and 2560×1440.
* Presentation mode asks the host for a taller frame via
  `window.parent.innerHeight`. Where that probe is refused it falls back to
  the console's own 1050 px rather than guessing.
