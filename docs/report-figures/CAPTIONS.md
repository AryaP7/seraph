# SERAPH -- figures for the project report

44 figures, captured 17 November 2026 from the running console (`launch_redesign.ps1`, 127.0.0.1:8520) against the archived 30 April 2020 decision, with the news channel live over 4,210 eligible events and the research database offline.

Each PNG is **3840x2160**: a 1920x1080 CSS viewport rendered at device scale 2 and captured through the DevTools protocol, so nothing is upscaled, cropped or resampled and the type stays sharp at full page width in print.

> **A note on the capture.** Streamlit dims any element whose rerun is
> in flight to `opacity: 0.33`. Over this console's near-black palette that
> reads as a dark sheet pulled across the page, and the 30-second news poll
> re-triggers it indefinitely. These figures were taken with that loading
> treatment overridden in the browser and with the news channel built
> first, so every frame is of an idle app at full contrast. Nothing in the
> application itself was changed for the capture.


## The console

**01-current-session.png**

CURRENT, the landing view and the only screen that speaks about now. A live composite of 0.090 was computed during the 30 Oct 2026 session and is withheld from publication, with the reason beside the number rather than in a footnote: the model is still warming up and 44 market bars were not available at the cutoff. Hawkes (0.1997) and RMT (0.2335) were scored; Hamilton declared a structural absence and is shown as absent, not as a zero.

**02-current-forecast.png**

CURRENT, lower half. One probability from one model at one point in time -- 7.27% against a calibrated threshold of 12.52% over a 15-session horizon, so NO WARNING -- with the UNVALIDATED banner directly under the number it qualifies. The publication gate then lists its own five reasons in plain words, and the role's news panel states why it has nothing to show instead of rendering blank.


## Risk map

**03-risk-map-india.png**

RISK MAP, INDIA layer: the console's primary visual surface, with the news channel live over 4,210 eligible events. A WebGL globe over real NSE geography carries the state-level sector proxy and the evidenced event markers; the left rail holds the signal stream and 28 registered power stations with their capacities, the right rail the inferred-mechanism readings. Note that the rail also reports its own failure -- the acquisition worker's last heartbeat is 17.4 days old and 22 of 22 sources are past their declared freshness policy -- rather than presenting stale data as current.

**04-risk-map-global.png**

RISK MAP, GLOBAL layer: the same globe at world scale with procedural cloud cover, and the same evidence drawn at the scale the events actually span. The four layer buttons above the canvas change what is drawn without leaving the view -- the globe that used to live in a separate command-centre workspace was folded in here, so there is one globe and not two.

**05-risk-map-assets.png**

RISK MAP, ASSETS layer: registered physical facilities drawn over their real locations as holograms, keyed by infrastructure type and operating status, with a documented event path arcing into Kalinganagar. The registry genuinely holds power stations and a single steel plant and nothing else, which is a coverage limit stated on screen rather than padded out with invented sites.

**06-risk-map-sources.png**

RISK MAP, SOURCES layer: acquisition geography. Countries are lit by how many stories their registered sources filed -- India 231, Washington D.C. 1,042, the United States 197, China 1. The lower panel lists the thirteen of eighteen sources that have no registered jurisdiction at all, covering 19,047 stories. They are listed and not placed: giving them a plausible capital would put geography on screen that the registry does not hold.


## Archived decision

**07-historical-decision.png**

HISTORICAL: the archived decision for 30 April 2020, selected by run and date at the top of the view. The composite reads 0.990 RED with a 95% interval of 0.739-1.000, and the panel beneath gives the five reasons this is a replay rather than a current reading. Beside it the score is drawn against official NIFTY 500 closes over 81 matched dates, with the 0.101 correlation labelled descriptive -- not a validation result and not an advance-warning claim.

**08-historical-contributions.png**

HISTORICAL: how that score was formed. Hawkes emitted 0.1054 but was not included; RMT emitted 0.2415 and was; Hamilton was not used at all, because regime support is unvalidated and the existing exclusion was preserved. The contribution bars on the left are signed and sum to the CSRS; the weights on the right are a normalised allocation and sum to one. Keeping both side by side is what makes the ablation falsifiable.

**09-historical-exposure.png**

HISTORICAL: the holdings overlay at that decision -- twelve instruments and eight sectors, each with its share of portfolio value and whether an FR14 micro-flag was available for it. None was, so coveredPct is 0.0 and uncoveredPct is 100.0: that share of the portfolio is neither flagged nor cleared, and the panel says so instead of reading as a clean bill of health.

**10-historical-flow-timeline.png**

HISTORICAL, foot of the view. Market flow could not be read at all -- the flow store refused the connection, and no example values are substituted in its place. Below it the decision timeline draws every decision date in the selected run, distinguishing a session that carried no CSRS (hollow, not zero) from one that did, and a date with no official benchmark return from one with a benchmark.


## Forecast and evaluation

**11-early-warning.png**

EARLY WARNING. The forecast, its calibrated threshold and its horizon, then the five pillar features measured at that close, then the realised history: Brier 0.0633, AUC 0.638, a 6.83% base rate and 1.01 false episodes per year against budget. The banner records that AMENDMENT-03 measured Pillar 1 at approximately no skill at every intraday horizon and reclassified it as a contagion diagnostic.

**12-evaluation-design.png**

EVALUATION: the pre-registered design, committed once and content-hashed, with 26 configurations declared and the record intact. 152 of 152 cells are unavailable and every one is retained with its reason. The banner states that Tables A, B and C answer different questions -- A is the full pillar set, B the two folds where Hawkes exists, C the six where RMT and Hamilton span the labelled period -- and so must not be collapsed into a single ranking.

**13-evaluation-absences.png**

EVALUATION, foot of the view: every unavailable cell summed by reason -- 126 folds with an insufficient test sample, 20 with a structural pillar absence, 6 with insufficient training data. Each is kept in the record with its reason rather than dropped, which is what lets a reader check the ablation instead of taking it on trust.


## Operations

**14-health.png**

HEALTH: what is stale and what is broken, stated rather than hidden. The worst check is failing, the daily job's fresh-data step failed, and each source carries its own error text down to the DNS failure behind the US Federal Register poll. A check with no data reads as never_succeeded, never_run -- silence is not health.

**15-health-jobs.png**

HEALTH, lower half: every source's current coverage state and the timestamp of its last success, then the market jobs panel. Registered, executed and acquired are kept as three separate facts, because a job can be registered and never run, and a run can succeed and bring back no data.


## Tools

**16-tools-portfolio.png**

TOOLS, Portfolio exposure: the holdings editor with three positions entered. Symbols and sectors come from NSE's own Nifty 500 constituent list, so typing a symbol fills its sector and records where that classification came from; CSV import and a JSON path are offered and neither is required. SERAPH reports what the holdings are exposed to. It does not price them and does not value them.

**17-stress-covid.png**

TOOLS: the same three holdings replayed through the COVID-19 crash, 14 January to 23 March 2020. They fell 42.3% against the NIFTY 500's 38.0% -- 4.2 points behind the index, with all three priced through the window. The trough is marked and each holding's share of the move is ranked beneath. Computed entirely offline from thirty years of NSE daily closes held in the repository: no database, no network.

**18-stress-gfc.png**

TOOLS: the same holdings through the 2008 global financial crisis -- 47.3% down over 38 sessions. The NIFTY 500 index series in the repository begins in 2012, so this window has no benchmark. The panel reads 'Not available -- no index series' and draws no dashed line, rather than silently substituting a different index to fill the gap.

**19-stress-simulator.png**

TOOLS, Stress test simulator: a hypothetical shock applied to one model input, never stored as an observation. Hawkes and Hamilton did not contribute to the selected observation, so they are disabled and the reason is given -- a shock applied to an excluded input cannot change the score, and that is a property of the model rather than a limitation of the page.

**20-defensive-playbook.png**

TOOLS, Defensive playbook: the stored defensive suggestion presented with its validation status rather than with a promise. Expected drawdown reduction reads 'Not established' because no completed back-test exists, and validation reads 'Not yet validated'. The system does not print a return it has not measured.

**21-institutional-flow.png**

TOOLS, Institutional flow. With the research database down the flow store cannot be read at all, and the panel says exactly that -- the connection was refused and no example values are substituted. This is the absence rule working: a quantity that does not exist never renders as a zero.

**22-policy-path.png**

TOOLS, Policy path scenario: an explicit hypothetical regime path, one row per step, run through the same fusion arithmetic as a real observation. The page warns in advance that equal or excluded weights may leave the score unchanged, and that an unchanged score is a correct result rather than a failure.

**23-action-journal.png**

TOOLS, Action journal: the supervisory annotation trail against this historical alert, recorded under the run and decision in force. Recording an annotation executes no trade and trips no circuit breaker, and the page says so before anything is typed.


## Workspace

**24-workspace-portfolios.png**

WORKSPACE: durable state scoped to the selected decision. The portfolio shown was imported from a broker PDF; twelve of twelve holdings were classified from the NSE reference list and the sector provenance counters say so -- twelve classified, zero unclassified, zero disputed, with the reference file and date named underneath.

**25-workspace-exposure.png**

WORKSPACE: the same holdings overlaid on the selected market decision, by sector and by instrument. Every tariff-detector flag is blank, so a PARTIAL_COVERAGE warning records that 100.0% of portfolio value sits in sectors the detectors could not speak to. The note beneath states that the import carried no price dates, so the panel does not claim these values are current.

**26-workspace-cases.png**

WORKSPACE: scenarios and the regulator case lifecycle. A scenario cannot be saved without a justification, because an unlabelled hypothetical cannot be told apart from a measurement later; evidence is pinned by run id and decision date; and a recorded decision carries a required rationale.


## Quantitative Research Lab

**27-lab-spectrum.png**

QUANTITATIVE RESEARCH LAB, Spectrum. The empirical eigenvalue density of the 487x487 correlation matrix at 30 Oct 2026 against the Marchenko-Pastur law, evaluated at that window's own aspect ratio q = 2.053 rather than at a nominal value. The leading eigenvalue is 113.71 and carries 23.35% of the trace; twelve eigenvalues lie beyond the upper edge of 2.883. Beside it: the rescaled tail, the leading eigenvector's largest components against the equal-weight benchmark, and the NSE industry composition of the market mode.

**28-lab-definitions.png**

RESEARCH LAB: the definitions in force, printed on the page rather than left to the write-up -- the Marchenko-Pastur support, the exceedance fraction F_t, collapse velocity, rotation speed and the participation ratio. Each is the code as implemented in seraph/pillars/rmt/engine.py, including the comment recording that Omega_t is computed only on common support, because across a rebalance the full 500-dimensional inner product is undefined rather than merely noisy.

**29-lab-evolution.png**

RESEARCH LAB, Spectral evolution: the leading mode's share of total variance across 882 windows from January 2009 to October 2026, each computed from its own 1000-session window with q recomputed per window. The share ranges 19.6%-35.5%, and the cross-section moves far less as one thing after 2012 than through the crisis-era windows. Below: the exceedance fraction F_t, and the count of eigenvalues above the edge drawn against the moving edge itself, so the count cannot be mistaken for an artefact of a shifting threshold.

**30-lab-correlation.png**

RESEARCH LAB, Correlation structure. Left: the market-mode contribution for the 22 largest loadings, labelled as a rank-one surface and not as the correlation matrix, because the payload carries the leading eigenvector and eigenvalue and that is all that can honestly be drawn from it. Right: where the variance sits -- 442 of 487 eigenvalues inside the Marchenko-Pastur band, 33 below, 12 above, a 34.658% signal mass of which the leading mode alone is 23.35%.

**31-lab-regime-dynamics.png**

RESEARCH LAB, Regime dynamics: an honest negative result. hamilton_output holds 5,156 rows spanning 2005-2026 whose covariates are real and all distinct -- 1,028 distinct absorption-ratio values, 904 distinct spread estimates -- while every one of its nine regime columns holds a single constant across all 5,156 rows. A filtered calm probability of exactly 1.000 on every session from 2005 to 2026, October 2008 and March 2020 included, is what an unwritten column looks like when it is read. The page reports the table as unpopulated rather than drawing a market that was never calm.

**32-lab-self-excitation.png**

RESEARCH LAB, Self-excitation. hawkes_output holds zero rows in the research database, so there is no history to plot and the page draws none. It separates the two gates that are usually confused: publication is gated on the standardiser having 252 warm-up observations and this installation has 12; mask inclusion is gated on D4 staleness. The archived replay does carry a fitted branching ratio of 0.0953 -- well below one, so the process is stationary and weakly self-exciting rather than a cascade -- and the 252-observation requirement is stated as unchanged, not reinterpreted.

**33-lab-provenance.png**

RESEARCH LAB, Provenance: what every figure in this workspace was read from. 4,860,239 price rows over 5,410 trading days and 1,111 symbols, 43 universe snapshots, 5,156 Hamilton rows, a 1000-session window, built in 63.8 seconds. rmt_output holds zero rows in this installation, so every spectrum here is recomputed with the C6 engine's own _correlation and mp_bounds over universe_snapshots membership rather than read back from stored pillar output.


## SERAPH Intelligence Feed

**34-feed-events.png**

SERAPH INTELLIGENCE FEED, Events: 20,711 acquired stories grouped into the acquisition layer's own 4,394 syndication clusters, of which 96 are carried here. Each card gives the headline, an evidence grade derived from how many independent sources filed, the date, the filer and the registry entities involved. The left rail filters by source class, record state and what surfaced the cluster, and explains that ranking by corroboration alone would fill the feed with a single source class.

**35-feed-corroborated.png**

INTELLIGENCE FEED: a corroborated cluster opened -- a US countervailing-duty review on an Indian pigment export, 3 independent sources, 17 filings, 6 of 6 carried sources permitting body display, 2 registered jurisdictions, filings spanning 5,584 minutes. The assessment reports observed facts and nothing beyond them. There is no numeric systemic-impact score because SERAPH estimates none, the topic list is the source registry's own rather than a classifier reading the headline, and the panel states that a temporal coincidence between a filing and a market measurement is not causation.

**36-intelligence-graph.png**

INTELLIGENCE FEED, Intelligence Graph: 85 nodes and 226 edges -- event clusters, sources, registry entities, jurisdictions, sectors and the leading market mode drawn as one network. Every edge carries the relationship that produced it (reported by, name match in headline, registered in, loads on v1) and no edge is drawn without one. Node classes can be switched off individually in the left rail.

**37-graph-node-open.png**

INTELLIGENCE GRAPH: one node opened -- the National Stock Exchange of India as a source, 17,151 stories, display REFUSED, redistribution refused, rights not reviewed at this granularity. Its 121 connections are listed one by one with the relationship that produced each, and the rest of the network dims. This is the single surface that joins the news layer to market structure, and the joins it draws are name matches and registrations, never inferred influence.

**38-feed-entities.png**

INTELLIGENCE FEED, Entities: 52 of 58 curated registry entities found across 20,711 acquired headlines, 382 name occurrences in all, 30 of the 52 carrying an NSE symbol. The matching method is stated plainly -- a string match on a registry name or alias, no reference resolution, and a ticker-shaped alias must match capitalisation so that 'OIL' does not claim every headline containing the word. The right column shows the three entities whose NSE symbol is also among the 25 largest leading-eigenvector loadings, labelled structural and explicitly not causal.

**39-feed-collection.png**

INTELLIGENCE FEED, Collection: filings seen per calendar day and how many distinct sources contributed, over ten collection days with at least one filing. This measures SERAPH's own reach, not the amount of news in the world, and the footnote says so: a day with fewer sources is a collection gap, which is HEALTH's business rather than a quiet market.

**40-feed-source-register.png**

INTELLIGENCE FEED, Source register: all 22 registered sources with class, jurisdiction, polling interval and declared topic coverage, against the two facts that govern reuse -- rights reviewed, 0 of 22, and display permitted, 7 of 22. A source that refuses display contributes headline, link, timestamps and hash only, and the register says which is which rather than leaving it to be assumed.


## Demonstration

**41-presentation-mode.png**

Presentation mode: the same workspace with larger type, development chrome hidden and the viewport maximised for a projector. It is entered with P and left with Escape, and it preserves the role, the open view and the current selection rather than restarting the session.

**42-guided-demo.png**

The guided demo running, step 1 of 7, with the step's own caption in the bar and the header control switched to STOP. The walkthrough drives the console's own show() and the same payload -- it is not a second rendering path and it substitutes no data, which is the only reason a demo is evidence of anything. Any nav click, or Escape, hands control straight back.

**43-role-institutional.png**

The same console scoped to the INSTITUTIONAL role, showing the product-by-country exposure register: 27 documented pairs, all 27 unsized. Every row is a documented exposure relationship with its own evidence and validity window; size reads 'Size not established' rather than a number, and a pair that is absent means no documented route in this registry, not a finding that no exposure exists.

**44-role-retail.png**

The same console scoped to the RETAIL role, which folds the model interiors away and keeps the plain reading, the forecast and the warning. Nothing is recomputed for a role: the detail a retail reader is not shown is still there, one role switch away.

