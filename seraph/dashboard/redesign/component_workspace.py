# C12 — Redesigned console: WORKSPACE as controls inside the console (T05/T08/T09).
"""Portfolios, scenarios and regulator cases, rendered into the console's nav.

Every control is declarative: it names its operation and its inputs through
`data-rd-*` attributes, and the browser binder sends it through the console's
own `request()`. So the permission rules stay where they already are —
`WORKFLOW_ROLES` and `dispatch` in the backend — and a control this screen
forgets to hide is still refused by the engine rather than performed.

Kept apart from `component_views.py` because it is the only view that writes.
"""
from __future__ import annotations

from . import components as C, data
from . import vocabulary as V
from .component_views import _section, esc


def workspace(bundle: dict, role: str, state: dict) -> str:
    if bundle.get("error"):
        return _section("Workspace unavailable", "durable workflows",
                        C.unavailable("durable workflows unavailable",
                                      str(bundle["error"])))
    blocks = [_section(
        "Workspace", "durable state, scoped to the selected decision",
        C.chips([C.chip("run", str(state.get("run_id") or "")[:16]),
                 C.chip("decision", str(state.get("date") or "")),
                 C.chip("role", role)]),
        note=str(bundle.get("identity_note") or ""))]
    blocks.append(_portfolios(bundle))
    blocks.append(_scenarios(bundle, role))
    blocks.append(_cases(bundle, role, state))
    return "".join(blocks)


def _portfolios(bundle: dict) -> str:
    portfolios = bundle.get("portfolios") or []
    held = bundle.get("holdings") or {}
    body = []

    if portfolios:
        options = "".join(
            '<option value="{pid}"{sel}>{name} · {short}</option>'.format(
                pid=esc(p["portfolio_id"]),
                sel=" selected" if p["portfolio_id"] == bundle.get("portfolio_id") else "",
                name=esc(p["name"]), short=esc(p["portfolio_id"][:12]))
            for p in portfolios)
        body.append('<label class="rd-metric-label">portfolio</label>'
                    '<select class="rd-select" data-rd-select="portfolio_id">'
                    + options + "</select>")
        rows = held.get("holdings") or []
        if rows:
            # `sector_ref` is a content hash of the reference data. It belongs
            # in the audit trail, not in nine repetitions down a column, so it
            # is stated once below the table instead.
            keys = [k for k in sorted({k for r in rows for k in r})
                    if k not in ("sector_ref", "sector_conflict")]
            body.append(C.table(
                keys, [[r.get(k) for k in keys] for r in rows],
                numeric_columns={k for k in keys
                                 if k in ("quantity", "value", "weight")}))
            body.append('<p class="rd-panel-note">total value '
                        '<span class="rd-num">'
                        + esc(held.get("total_value")) + "</span></p>")
            body.append(_sector_provenance(rows))
            body.append(_intelligence(bundle.get("analysis")))
        else:
            body.append(C.unavailable(
                "no holdings in force",
                str(held.get("note")
                    or "this portfolio has no snapshot in force")))
        body.append(
            '<p class="rd-unavail-label" style="margin-top:14px">'
            "upload holdings</p>"
            '<input type="file" id="rd-ws-file" accept=".csv,.json,.pdf"'
            ' class="rd-input"/>'
            '<input type="text" id="rd-ws-effective" class="rd-input" value="'
            + esc(bundle.get("now_ist", "")) + '" placeholder="effective at (IST)"/>'
            # The selected portfolio has to travel WITH the request. The
            # backend derives a default for rendering, but `dispatch` reads
            # the event, so a Preview that omits it is refused outright with
            # "portfolio_id is required" however a portfolio is selected.
            '<button class="rd-button" data-rd-op="ws_preview"'
            ' data-rd-file-body="rd-ws-file"'
            ' data-rd-const-portfolio_id="' + esc(bundle.get("portfolio_id") or "") + '"'
            ' data-rd-const-source_name="upload">Preview</button>'
            '<button class="rd-button" data-rd-op="ws_commit"'
            ' data-rd-file-body="rd-ws-file"'
            ' data-rd-field-effective_at="rd-ws-effective"'
            ' data-rd-const-portfolio_id="' + esc(bundle.get("portfolio_id") or "") + '"'
            ' data-rd-const-source_name="upload">Save snapshot</button>'
            '<p class="rd-panel-note">Preview reports accepted and rejected '
            "rows before anything is committed. A rejected row is shown with "
            "its reason, not counted and discarded.</p>")
        preview = bundle.get("preview")
        if preview:
            body.append(C.chips([
                C.chip("accepted", str(preview.get("accepted")), tone="ok"),
                C.chip("rejected", str(preview.get("rejected")),
                       tone="warn" if preview.get("rejected") else "")]))
            rejected = preview.get("rejected_rows") or []
            if rejected:
                keys = sorted({k for r in rejected for k in r})
                body.append(C.table(keys,
                                    [[r.get(k) for k in keys] for r in rejected]))
            # Quality findings the parser cannot make: it is pure, so it
            # cannot check a symbol against the price corpus, and it cannot
            # tell a holding worth nothing from one nobody priced.
            findings = preview.get("quality") or []
            if findings:
                body.append(
                    '<p class="rd-unavail-label" style="margin-top:12px">'
                    "import quality</p>"
                    + "".join(C.unavailable("check this before committing", f)
                              for f in findings))
            body.append(_sector_block(preview.get("sectors") or {}))
    else:
        body.append(C.unavailable(
            "no portfolio yet",
            "create one below; portfolios are durable and survive a restart"))

    body.append(_external_imports(bundle))
    body.append(
        '<p class="rd-unavail-label" style="margin-top:14px">new portfolio</p>'
        '<input type="text" id="rd-ws-new" class="rd-input" placeholder="portfolio name"/>'
        '<button class="rd-button" data-rd-op="ws_create"'
        ' data-rd-field-name="rd-ws-new">Create portfolio</button>')
    return _section("Portfolios", "T05 — durable holdings", "".join(body))


def _intelligence(analysis: dict | None) -> str:
    """FR43 — what the SAVED portfolio is exposed to, and how concentrated.

    Three objects, kept apart on screen because they carry different
    standards of evidence:

    * **exposure** is a measurement against the FR14 micro-flags, and when
      those flags cover nothing this portfolio holds there is no exposure
      figure to print. `exposure_state` returns `display=None` in that case
      and this renders the headline instead of a 0% that would read as
      "nothing is exposed".
    * **concentration** is arithmetic on the values the user imported. It
      needs no flag, no model and no market view, so it is shown even when
      exposure cannot be measured — and it is labelled as descriptive, with
      no threshold applied, because "too concentrated" depends on a mandate
      this system does not hold.
    * **warnings** are the overlay's own `SeraphWarning`s, verbatim.
    """
    if not analysis:
        return ""
    if not analysis.get("available"):
        return _section(
            "Portfolio intelligence", "exposure and concentration",
            C.unavailable("this portfolio could not be analysed",
                          str(analysis.get("reason") or ""),
                          f"decision {analysis.get('decision') or '—'}"))

    overlay = analysis.get("overlay") or {}
    exposure = analysis.get("exposure") or {}
    conc = analysis.get("concentration") or {}
    body = []

    # ---- exposure, with the measurability question answered first
    measurable = exposure.get("display") is not None
    body.append(C.chips([
        C.chip("exposure", (f'{exposure["display"]:.2f}%' if measurable
                            else "not measured"),
               tone="warn" if measurable and exposure["display"] else
                    ("" if measurable else "bad")),
        C.chip("covered", f'{float(overlay.get("coveredPct") or 0.0):.1f}%'),
        C.chip("total value", f'{float(overlay.get("totalValue") or 0.0):,.2f}'),
        C.chip("decision", str(analysis.get("decision") or "—"))]))
    body.append(f'<p class="rd-reason">· '
                f'{esc(V.phrase(exposure.get("headline"), ""))}</p>')

    # ---- concentration
    if conc.get("available"):
        body.append('<p class="rd-unavail-label" style="margin-top:12px">'
                    "concentration</p>")
        body.append(C.table(
            ["measure", "value"],
            [["positions", conc.get("positions")],
             ["largest holding",
              f'{conc.get("topHoldingSymbol")} '
              f'{float(conc.get("topHoldingPct") or 0.0):.2f}%'],
             ["top 3 holdings", f'{float(conc.get("top3Pct") or 0.0):.2f}%'],
             ["top 5 holdings", f'{float(conc.get("top5Pct") or 0.0):.2f}%'],
             ["largest sector",
              f'{conc.get("topSectorId")} '
              f'{float(conc.get("topSectorPct") or 0.0):.2f}%'],
             ["HHI (value shares)", conc.get("hhi")],
             ["effective positions", conc.get("effectivePositions")]],
            numeric_columns={1}))
        body.append(f'<p class="rd-panel-note">{esc(conc.get("basis"))}</p>')
    else:
        body.append(C.unavailable("concentration not computed",
                                  str(conc.get("reason") or "")))

    # ---- sector risk: flag AND coverage, never one without the other
    sectors = overlay.get("bySector") or []
    if sectors:
        body.append('<p class="rd-unavail-label" style="margin-top:12px">'
                    "sector risk</p>")
        body.append(C.table(
            ["sector", "share %", "tariff-detector flag", "checked"],
            [[r.get("sectorId"), round(float(r.get("pct") or 0.0), 2),
              (r.get("flag") if r.get("covered") else None),
              "yes" if r.get("covered") else "no"] for r in sectors],
            numeric_columns={1}))
        body.append('<p class="rd-panel-note">A blank flag with '
                    '<b>checked: no</b> is a sector the tariff detectors could '
                    'not speak to at this decision. It is neither flagged '
                    'nor cleared.</p>')

    # ---- per-holding exposure
    holdings = overlay.get("byHolding") or []
    if holdings:
        body.append('<p class="rd-unavail-label" style="margin-top:12px">'
                    "exposure by holding</p>")
        body.append(C.table(
            ["symbol", "sector", "share %", "tariff-detector flag"],
            [[h.get("symbol"), h.get("sectorId"),
              round(float(h.get("exposurePct") or 0.0), 2),
              (h.get("flag") if h.get("covered") else None)]
             for h in holdings],
            numeric_columns={2}))

    # ---- the overlay's own warnings
    warnings = analysis.get("warnings") or []
    if warnings:
        body.append('<p class="rd-unavail-label" style="margin-top:12px">'
                    "warnings</p>")
        body.append("".join(
            C.unavailable(str(w.get("code") or "WARNING"),
                          str(w.get("message") or ""))
            for w in warnings))

    # Two clocks meet in this panel and only one of them is SERAPH's. The
    # flags are the ones available at the selected decision; the values are
    # whatever the import carried, and nothing in a holdings file states the
    # date its prices came from. Saying so is the difference between a dated
    # figure and an undated one presented as current.
    body.append(
        '<p class="rd-panel-note">Exposure is measured against the tariff-detector '
        "flags available at the decision named above. The values are the "
        "ones the import carried: a holdings file does not state when its "
        "prices were taken, so this panel cannot date them and does not "
        "claim they are current.</p>")

    note = analysis.get("note") or ""
    return _section("Portfolio intelligence",
                    "exposure, concentration and sector risk on the "
                    "snapshot in force", "".join(body), note=str(note))


def _sector_provenance(rows: list) -> str:
    """Where the saved sectors came from, and where NSE disagrees.

    A sector nobody classified and one NSE verified look identical in a table
    cell. This says which is which for the snapshot actually in force, so the
    distinction survives the save rather than living only in the preview.
    """
    if not rows:
        return ""
    supplied = [r for r in rows if r.get("sector_source") == "supplied"]
    enriched = [r for r in rows if r.get("sector_source") == "nse"]
    unknown = [r for r in rows if not r.get("sector_source")]
    conflicts = [r for r in rows if r.get("sector_conflict")]
    refs = sorted({str(r.get("sector_ref")) for r in rows
                   if r.get("sector_ref")})

    out = ['<p class="rd-unavail-label" style="margin-top:12px">'
           "sector provenance</p>"]
    out.append(C.chips([
        C.chip("as imported", str(len(supplied)),
               tone="ok" if supplied else ""),
        C.chip("classified from NSE", str(len(enriched)),
               tone="ok" if enriched else ""),
        C.chip("unclassified", str(len(unknown)),
               tone="warn" if unknown else ""),
        C.chip("disputed", str(len(conflicts)),
               tone="warn" if conflicts else "")]))

    if conflicts:
        out.append(C.table(
            ["symbol", "as imported", "NSE says"],
            [[r.get("symbol"), r.get("sector"), r.get("sector_conflict")]
             for r in conflicts]))
        out.append('<p class="rd-panel-note">the sector in the file was kept '
                   "and saved. NSE's reading is recorded beside it, not "
                   "applied — the disagreement is yours to settle.</p>")
    if unknown:
        out.append('<p class="rd-panel-note">'
                   + esc(", ".join(sorted(str(r.get("symbol"))
                                          for r in unknown)[:12]))
                   + " carry no sector: neither the file nor NSE's published "
                     "list classified them. That is unknown, not clear.</p>")
    if refs:
        out.append('<p class="rd-panel-note">reference data: '
                   '<span class="rd-num">' + esc(", ".join(refs))
                   + "</span></p>")
    return "".join(out)


def _external_imports(bundle: dict) -> str:
    """TradingView and Zerodha, with each one's real limits on screen.

    Both existed as backend functions with no route to a user. They are put
    here rather than beside the file upload because neither produces the same
    kind of thing a file does: TradingView yields a watchlist (no quantities),
    and Zerodha reads a real brokerage account and so is gated behind an
    explicit tick.
    """
    from seraph.decision_support.portfolio_import import VERIFICATION

    out = ['<p class="rd-unavail-label" style="margin-top:18px">'
           "import from elsewhere</p>"]

    # ---------------------------------------------------- TradingView
    nse = VERIFICATION["nse_symbol_extraction"]
    out.append(
        '<p class="rd-panel-note"><strong>TradingView shared watchlist</strong>'
        " — paste a public share link. This produces a <em>watchlist</em>, "
        "not a portfolio: TradingView watchlists carry symbols and no "
        "quantities, and TradingView has no public share URL for portfolios "
        "at all. Nothing is valued and nothing is sized.</p>"
        '<input type="text" id="rd-ws-tvurl" class="rd-input"'
        ' placeholder="https://www.tradingview.com/watchlists/123456789/"/>'
        '<button class="rd-button" data-rd-op="ws_tradingview"'
        ' data-rd-field-url="rd-ws-tvurl">Read watchlist</button>')
    if not nse.get("verified"):
        out.append(C.unavailable(
            "NSE symbol extraction is unverified",
            str(nse.get("finding") or "")))

    result = bundle.get("tradingview") or {}
    if result:
        symbols = list(result.get("symbols") or ())
        out.append(C.chips([
            C.chip("symbols found", str(len(symbols)),
                   tone="ok" if symbols else "warn"),
            C.chip("portfolio ready", "no", tone="warn")]))
        if symbols:
            out.append('<p class="rd-panel-note"><span class="rd-num">'
                       + esc(", ".join(symbols[:40]))
                       + ("…" if len(symbols) > 40 else "") + "</span></p>"
                       '<input type="text" id="rd-ws-wlname" class="rd-input"'
                       ' placeholder="watchlist name"/>'
                       '<button class="rd-button" data-rd-op="ws_watchlist_save"'
                       ' data-rd-field-name="rd-ws-wlname"'
                       ' data-rd-json-items="rd-ws-wlitems">Save as watchlist'
                       "</button>"
                       '<textarea id="rd-ws-wlitems" style="display:none">'
                       + esc(__import__("json").dumps(symbols))
                       + "</textarea>")
        else:
            out.append(C.unavailable(
                "no NSE or BSE symbols on that page",
                str(result.get("reason") or "")
                + " The page was read; it carried no NSE/BSE-prefixed symbol, "
                  "which is what a watchlist of non-Indian listings looks "
                  "like here."))

    # --------------------------------------------------------- Zerodha
    out.append(
        '<p class="rd-panel-note" style="margin-top:16px">'
        "<strong>Zerodha holdings</strong> — read-only. This calls "
        "<code>GET /portfolio/holdings</code> on your real Kite account and "
        "nothing else: no order is placed, modified or cancelled, and the "
        "client exposes no method that could. Values arrive as Kite's own "
        "quantity x last_price, not a SERAPH valuation, and Kite carries no "
        "sector. The result goes through the ordinary preview before "
        "anything is saved.</p>"
        '<label class="rd-panel-note" style="display:block">'
        '<input type="checkbox" id="rd-ws-zconfirm"/> '
        "I authorise SERAPH to read my real Zerodha holdings now</label>"
        '<button class="rd-button" data-rd-op="ws_zerodha"'
        ' data-rd-checked-confirm="rd-ws-zconfirm">Import holdings</button>')

    zerodha = bundle.get("zerodha") or {}
    if zerodha:
        out.append(C.chips([
            C.chip("rows", str(zerodha.get("rows") or 0),
                   tone="ok" if zerodha.get("rows") else "warn"),
            C.chip("skipped", str(len(zerodha.get("skipped") or ())),
                   tone="warn" if zerodha.get("skipped") else "")]))
        out.append('<p class="rd-panel-note">'
                   + esc(str(zerodha.get("note") or "")) + "</p>")
        skipped = list(zerodha.get("skipped") or ())
        if skipped:
            keys = sorted({k for r in skipped for k in r})
            out.append(C.table(keys, [[r.get(k) for k in keys]
                                      for r in skipped]))
    return "".join(out)


def _sector_block(sectors: dict) -> str:
    """Sector classification for this import, and FR14 detector scope.

    Three separate statements, kept separate because they answer different
    questions: what NSE's list added, where it disagrees with the file, and how
    much of the book the FR14 detectors are even defined over. The last one is
    labelled as scope, not exposure — see `docs/FR14-PORTFOLIO-TAXONOMY.md`.
    """
    if not sectors:
        return ""
    out = ['<p class="rd-unavail-label" style="margin-top:14px">'
           "sector classification</p>"]

    if not sectors.get("available"):
        out.append(C.unavailable(
            "holdings stay unclassified",
            str(sectors.get("detail")
                or "NSE's instrument classification could not be read")))
        return "".join(out)

    enriched = int(sectors.get("enriched") or 0)
    unmatched = list(sectors.get("unmatched") or ())
    conflicts = list(sectors.get("conflicts") or ())
    out.append(C.chips([
        C.chip("classified from NSE", str(enriched), tone="ok" if enriched else ""),
        C.chip("not in NSE list", str(len(unmatched)),
               tone="warn" if unmatched else ""),
        C.chip("disputed", str(len(conflicts)), tone="warn" if conflicts else "")]))

    if unmatched:
        out.append('<p class="rd-panel-note">outside NSE\'s published '
                   "constituent list, so left unclassified rather than "
                   "guessed: <span class=\"rd-num\">"
                   + esc(", ".join(unmatched[:12]))
                   + ("…" if len(unmatched) > 12 else "") + "</span></p>")
    if conflicts:
        out.append(C.table(
            ["symbol", "as imported", "NSE says"],
            [[c.get("symbol"), c.get("declared"), c.get("nse")]
             for c in conflicts]))
        out.append('<p class="rd-panel-note">the sector in the file was kept. '
                   "NSE's reading is shown beside it rather than applied — "
                   "overwriting what a statement said would rewrite your "
                   "data to settle a disagreement you can see.</p>")

    detector = sectors.get("detector") or {}
    if detector:
        within = list(detector.get("within") or ())
        pct = detector.get("withinPct")
        out.append('<p class="rd-unavail-label" style="margin-top:14px">'
                   "tariff-detector scope</p>")
        if within:
            out.append(C.chips([
                C.chip("in detector scope", str(len(within)), tone="ok"),
                C.chip("outside", str(detector.get("outside_count") or 0)),
                C.chip("of value", "—" if pct is None else f"{pct:.2f}%")]))
            out.append('<p class="rd-panel-note">'
                       + esc(", ".join(within))
                       + " sit in a tariff basket the detectors cover. This is the share the "
                         "detectors could speak about — <strong>not</strong> an "
                         "exposure reading.</p>")
        else:
            out.append(C.unavailable(
                "no holding is in tariff-detector scope",
                "the five tariff detectors are defined over 22 named symbols "
                "and none of them is held here. An exposure of 0% would mean "
                "the detectors were never looking, not that this book is "
                "clear, so no exposure figure is shown"))
        if not detector.get("applied", True):
            out.append('<p class="rd-panel-note">Scope is diagnostic: the flag '
                       "path still matches on sector name, so this changes no "
                       "flag. "
                       + esc(V.phrase(detector.get("caveat"), "")) + "</p>")
    return "".join(out)


def _scenarios(bundle: dict, role: str) -> str:
    if role == "retail":
        return _section("Scenarios", "institutional or regulator", C.unavailable(
            "scenarios are an institutional or regulator tool",
            "the backend's WORKFLOW_ROLES table decides this, not this "
            "screen, and it refuses the operation for retail. Switch role, "
            "top left"))
    scenarios = bundle.get("scenarios") or []
    selected = esc(bundle.get("scenario_id") or "")
    body = []
    if scenarios:
        options = "".join(
            '<option value="{sid}"{sel}>{name} · r{rev}</option>'.format(
                sid=esc(s["scenario_id"]),
                sel=" selected" if s["scenario_id"] == bundle.get("scenario_id") else "",
                name=esc(s["name"]), rev=esc(s.get("assumption_version")))
            for s in scenarios)
        body.append(
            '<label class="rd-metric-label">scenario</label>'
            '<select class="rd-select" data-rd-select="scenario_id">'
            + options + "</select>"
            '<button class="rd-button" data-rd-op="sc_run"'
            ' data-rd-const-scenario_id="' + selected + '">Run</button>')
        execution = bundle.get("scenario_execution")
        if execution:
            body.append(C.table(
                ["field", "value"],
                [[k, str(v)[:120]] for k, v in execution.items()
                 if not isinstance(v, (dict, list))]))
        else:
            body.append(C.unavailable(
                "this scenario has not been run",
                "no execution is stored for it yet; Run records one"))
    else:
        body.append(C.unavailable(
            "no scenario saved yet",
            "save one below; a scenario is a labelled hypothetical and is "
            "stored with its assumptions"))

    pillars = "".join('<option value="{p}">{p}</option>'.format(p=esc(p))
                      for p in data.PILLAR_ORDER)
    body.append(
        '<p class="rd-unavail-label" style="margin-top:14px">'
        "save a rank-shock scenario</p>"
        '<input type="text" id="rd-sc-name" class="rd-input" placeholder="name"/>'
        '<select id="rd-sc-pillar" class="rd-select">' + pillars + "</select>"
        '<input type="number" id="rd-sc-delta" class="rd-input" step="0.05" value="0.1"/>'
        '<input type="number" id="rd-sc-horizon" class="rd-input" value="5"/>'
        '<input type="text" id="rd-sc-why" class="rd-input" placeholder="justification (required)"/>'
        '<button class="rd-button" data-rd-op="rd_scenario_save"'
        ' data-rd-field-name="rd-sc-name" data-rd-field-pillar="rd-sc-pillar"'
        ' data-rd-number-delta="rd-sc-delta"'
        ' data-rd-number-horizon="rd-sc-horizon"'
        ' data-rd-field-justification="rd-sc-why">Save scenario</button>'
        '<p class="rd-panel-note">A justification is required: an unlabelled '
        "hypothetical cannot be told apart from a measurement later.</p>")
    return _section("Scenarios", "T08 — labelled hypotheticals", "".join(body))


def _cases(bundle: dict, role: str, state: dict) -> str:
    if role != "regulator":
        return _section("Regulator cases", "regulator only", C.unavailable(
            "case management is a regulator tool",
            "the backend refuses these operations for this role. "
            "Switch role, top left"))
    cases = bundle.get("cases") or []
    body = []
    if cases:
        options = "".join(
            '<option value="{cid}"{sel}>{title} · {status} · v{ver}</option>'.format(
                cid=esc(c["case_id"]),
                sel=" selected" if c["case_id"] == bundle.get("case_id") else "",
                title=esc(c["title"][:40]), status=esc(c["status"]),
                ver=esc(c["version"]))
            for c in cases)
        current = next((c for c in cases
                        if c["case_id"] == bundle.get("case_id")), cases[0])
        case_id, version = esc(current["case_id"]), esc(current["version"])
        body.append(
            '<label class="rd-metric-label">case</label>'
            '<select class="rd-select" data-rd-select="case_id">'
            + options + "</select>"
            '<p class="rd-unavail-label" style="margin-top:14px">'
            "attach pinned evidence</p>"
            '<input type="text" id="rd-ev-ref" class="rd-input" value="'
            + esc(state.get("run_id")) + ":" + esc(state.get("date")) + '"/>'
            '<input type="text" id="rd-ev-rev" class="rd-input" value="1"/>'
            '<button class="rd-button" data-rd-op="rd_case_evidence"'
            ' data-rd-const-case_id="' + case_id + '"'
            ' data-rd-const-expected_version="' + version + '"'
            ' data-rd-field-ref_id="rd-ev-ref"'
            ' data-rd-field-revision="rd-ev-rev"'
            ' data-rd-const-kind="run_point">Attach</button>'
            '<p class="rd-unavail-label" style="margin-top:14px">'
            "record a decision</p>"
            '<input type="text" id="rd-dc-outcome" class="rd-input" value="soft_warning"/>'
            '<input type="text" id="rd-dc-why" class="rd-input" placeholder="rationale (required)"/>'
            '<button class="rd-button" data-rd-op="case_decision"'
            ' data-rd-const-case_id="' + case_id + '"'
            ' data-rd-const-expected_version="' + version + '"'
            ' data-rd-field-outcome="rd-dc-outcome"'
            ' data-rd-field-rationale="rd-dc-why"'
            ' data-rd-field-action_category="rd-dc-outcome">Record</button>')
    else:
        body.append(C.unavailable("no case open",
                                  "open one below against the selected alert"))
    body.append(
        '<p class="rd-unavail-label" style="margin-top:14px">'
        "open a case on this alert</p>"
        '<input type="text" id="rd-case-title" class="rd-input" placeholder="title"/>'
        '<button class="rd-button" data-rd-op="case_open"'
        ' data-rd-field-title="rd-case-title"'
        ' data-rd-const-priority="medium">Open case</button>')
    return _section("Regulator cases", "case lifecycle", "".join(body))
