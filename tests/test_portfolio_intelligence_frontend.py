# C11/C12 — the saved portfolio's analysis, and its route to the screen.
"""The defect these pin: holdings could be imported and never analysed.

`WORKSPACE` could create a portfolio, import CSV/JSON/PDF rows, store them
durably and render them in a table. What it never did was call the exposure
overlay on those saved rows. `portfolio_overlay` was reachable only through
the console's `portfolio` op, which takes holdings pasted as a JSON list —
so a user who imported a statement saw their positions and never saw what
they were exposed to, and `exposedPct`, `bySector` and `byHolding` appeared
in no view at all (a repo-wide search for `exposedPct` outside tests found
only the two modules that compute it).

Three things are pinned here, because each one broke the chain on its own:

1. `portfolio_quality.concentration` — the half of the analysis that does
   **not** depend on FR14 coverage, so a portfolio whose exposure cannot be
   measured still gets a real answer.
2. `workspace_service.active_portfolio` — it computed the overlay and then
   dropped its warnings on the floor; `PARTIAL_COVERAGE` is the warning that
   says a 0% exposure means "nothing was looked at".
3. `component_workspace._intelligence` — the renderer, asserted on its
   markup, and specifically asserted **not** to print a 0% when the figure
   is not a measurement.

The fixture is `fixtures/test_portfolio`: real NSE symbols, invented
quantities, and a flat price so every share here is checkable by eye.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from fixtures import test_portfolio as TP
from seraph.decision_support.portfolio import portfolio_overlay
from seraph.decision_support.portfolio_quality import (
    concentration,
    exposure_state,
)
from seraph.decision_support.workspace import parse_holdings

FLAT = {h["symbol"]: 100.0 for h in TP.HOLDINGS}
APP = Path(__file__).resolve().parents[1] / "seraph/dashboard/redesign/app.py"


def _overlay(flags=None, prices=None):
    rows = [r for r in TP.rows(prices or FLAT)]
    result = portfolio_overlay(
        [{k: r[k] for k in ("symbol", "value", "quantity", "sector")}
         for r in rows], flags or {})
    assert result.status == "ok", getattr(result, "error", None)
    return result


# ==========================================================================
# 1. concentration — arithmetic on supplied value, independent of FR14
# ==========================================================================
def test_concentration_is_reported_with_no_flags_at_all():
    """The case this exists for: no coverage, so exposure is unmeasurable."""
    overlay = _overlay(flags={}).value
    assert exposure_state(overlay)["display"] is None, (
        "precondition: with no flags there is no exposure figure")

    conc = concentration(overlay)
    assert conc["available"] is True, (
        "concentration must survive the no-coverage case — it consults no flag")
    assert conc["positions"] == len(TP.HOLDINGS)


def test_concentration_shares_are_the_overlay_shares():
    overlay = _overlay().value
    conc = concentration(overlay)
    biggest = max(overlay["byHolding"], key=lambda h: h["exposurePct"])
    assert conc["topHoldingSymbol"] == biggest["symbol"]
    assert conc["topHoldingPct"] == pytest.approx(biggest["exposurePct"], abs=1e-4)
    top3 = sorted((h["exposurePct"] for h in overlay["byHolding"]),
                  reverse=True)[:3]
    assert conc["top3Pct"] == pytest.approx(sum(top3), abs=1e-4)


def test_hhi_and_effective_positions_agree_with_an_equal_weight_case():
    """Four equal positions: HHI = 4·(0.25²) = 0.25, effective = 4."""
    overlay = dict(
        byHolding=[dict(symbol=s, sectorId="X", exposurePct=25.0)
                   for s in ("A", "B", "C", "D")],
        bySector=[dict(sectorId="X", pct=100.0)])
    conc = concentration(overlay)
    assert conc["hhi"] == pytest.approx(0.25)
    assert conc["effectivePositions"] == pytest.approx(4.0)


def test_concentration_names_the_largest_sector():
    conc = concentration(_overlay().value)
    # The fixture over-weights financials on purpose.
    assert conc["topSectorId"] == "FINANCIAL SERVICES"
    assert conc["topSectorPct"] > 40.0


def test_concentration_applies_no_threshold_and_returns_no_verdict():
    """A judgement needs a mandate this system does not hold."""
    conc = concentration(_overlay().value)
    forbidden = {"verdict", "breach", "limit", "ok", "pass", "fail",
                 "concentrated", "severity"}
    assert not (forbidden & set(conc)), (
        f"concentration must not grade the portfolio: {sorted(forbidden & set(conc))}")
    assert "no threshold applied" in conc["basis"]


def test_concentration_reports_rather_than_invents_when_there_is_nothing():
    for empty in (None, {}, dict(byHolding=[], bySector=[])):
        conc = concentration(empty)
        assert conc["available"] is False
        assert conc["reason"]


# ==========================================================================
# 2. active_portfolio — the overlay's warnings must reach the caller
# ==========================================================================
def test_the_overlay_emits_partial_coverage_when_nothing_is_flagged():
    """The warning the service was dropping."""
    result = _overlay(flags={})
    codes = [w.code for w in result.warnings]
    assert "PARTIAL_COVERAGE" in codes, (
        "an uncovered portfolio must warn; without this the service has "
        "nothing to carry")


def test_the_service_carries_warnings_exposure_and_concentration():
    """Static assertion on the service, so no store or identity is needed."""
    source = (Path(__file__).resolve().parents[1]
              / "seraph/dashboard/workspace_service.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "active_portfolio")
    returned = ast.unparse(fn)
    for key in ("warnings=", "exposure=", "concentration=", "error="):
        assert key in returned, (
            f"active_portfolio must return {key!r}; a view cannot show what "
            f"the service does not hand it")
    assert "getattr(result, 'warnings'" in returned or "result.warnings" in returned


def test_the_app_resolves_the_saved_portfolio_for_the_workspace_view():
    """`_workspace_bundle` must be given the decision point and the flags.

    Called without them it can only list holdings, which is exactly the
    state this change fixes.
    """
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    bundle = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef)
                  and n.name == "_workspace_bundle")
    kwonly = [a.arg for a in bundle.args.kwonlyargs]
    assert "point" in kwonly and "flags" in kwonly
    assert "_portfolio_analysis" in ast.unparse(bundle)

    helper = next((n for n in ast.walk(tree)
                   if isinstance(n, ast.FunctionDef)
                   and n.name == "_portfolio_analysis"), None)
    assert helper is not None, "the analysis helper is gone"
    body = ast.unparse(helper)
    assert "active_portfolio" in body
    # It runs while a view is being built: it must not raise through it.
    assert "except" in body and "available=False" in body

    # And the call site must actually pass them.
    calls = [ast.unparse(n) for n in ast.walk(tree)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", "") == "_workspace_bundle"]
    assert calls, "nothing calls _workspace_bundle"
    assert any("point=point" in c and "flags=" in c for c in calls), calls


# ==========================================================================
# 3. the renderer — and the 0% it must never print
# ==========================================================================
def _rendered(flags=None):
    from seraph.dashboard.redesign import component_workspace as W

    result = _overlay(flags=flags)
    overlay = result.value
    analysis = dict(
        available=True, overlay=overlay,
        exposure=exposure_state(overlay),
        concentration=concentration(overlay),
        warnings=[dict(code=w.code, message=w.message,
                       context=dict(w.context or {})) for w in result.warnings],
        context=dict(portfolio_id="pf_test", snapshot_id="snp_test"),
        note="test", decision="2026-10-26T15:30:00+05:30",
        flagged_sectors=sorted(flags or {}))
    return W._intelligence(analysis), analysis


def test_the_panel_renders_exposure_concentration_and_sector_risk():
    markup, analysis = _rendered()
    for fragment in ("Portfolio intelligence", "concentration", "sector risk",
                     "exposure by holding", "effective positions"):
        assert fragment in markup, f"{fragment!r} is missing from the panel"
    assert analysis["concentration"]["topHoldingSymbol"] in markup


def test_an_unmeasurable_exposure_is_never_rendered_as_zero_percent():
    """The inversion `exposure_state` exists to prevent, asserted on markup."""
    markup, analysis = _rendered(flags={})
    assert analysis["exposure"]["display"] is None
    assert "not measured" in markup
    assert "0.00%" not in markup, (
        "a portfolio nothing covered must not show a 0.00% exposure figure")
    assert "This is not an exposure of zero" in markup


def test_a_measured_exposure_is_rendered_as_a_figure():
    markup, analysis = _rendered(flags={"FINANCIAL SERVICES": "amber",
                                        "INFORMATION TECHNOLOGY": "none",
                                        "HEALTHCARE": "none",
                                        "FAST MOVING CONSUMER GOODS": "none",
                                        "AUTOMOBILE AND AUTO COMPONENTS": "none",
                                        "CAPITAL GOODS": "none",
                                        "OIL GAS & CONSUMABLE FUELS": "none",
                                        "METALS & MINING": "none"})
    assert analysis["exposure"]["display"] is not None
    assert f'{analysis["exposure"]["display"]:.2f}%' in markup
    assert "not measured" not in markup


def test_an_uncovered_sector_shows_no_flag_and_says_it_was_not_checked():
    """`flag: none` on an unchecked sector reads as cleared. It must not."""
    markup, _ = _rendered(flags={})
    assert "checked" in markup
    assert "neither flagged" in markup
    assert ">none<" not in markup, (
        "an unchecked sector must not render a 'none' flag — that is the "
        "value FR14 emits for a sector it could not measure")


def test_the_panel_does_not_claim_the_values_are_current():
    """Two clocks meet here and only the flags' clock is SERAPH's.

    The flags are dated by the selected decision; the values came out of an
    import, and a holdings file does not say when its prices were taken. A
    panel that printed both without saying so would be presenting an undated
    figure as a current one.
    """
    markup, _ = _rendered(flags={})
    assert "cannot date them" in markup
    assert "does not" in markup and "current" in markup


def test_the_overlay_warning_reaches_the_screen():
    markup, _ = _rendered(flags={})
    assert "PARTIAL_COVERAGE" in markup


def test_the_panel_states_why_when_the_portfolio_cannot_be_analysed():
    from seraph.dashboard.redesign import component_workspace as W

    markup = W._intelligence(dict(available=False, reason="no snapshot in force",
                                  decision="2026-10-26T15:30:00+05:30"))
    assert "could not be analysed" in markup
    assert "no snapshot in force" in markup


def test_no_analysis_renders_nothing_rather_than_an_empty_panel():
    from seraph.dashboard.redesign import component_workspace as W

    assert W._intelligence(None) == ""


def test_the_workspace_view_includes_the_panel_for_a_held_portfolio():
    """End of the chain: the view itself, not just the block function."""
    from seraph.dashboard.redesign import component_workspace as W

    _, analysis = _rendered(flags={})
    rows = [dict(symbol=r["symbol"], quantity=r["quantity"], value=r["value"],
                 sector=r["sector"], sector_source="file", sector_ref=None,
                 sector_conflict=None)
            for r in TP.rows(FLAT)]
    markup = W.workspace(dict(
        identity_note="t", portfolios=[dict(portfolio_id="pf_test", name="T")],
        portfolio_id="pf_test",
        holdings=dict(holdings=rows, total_value=sum(r["value"] for r in rows),
                      basis="current", snapshot_id="snp_test"),
        analysis=analysis, scenarios=[], scenario_id=None, cases=[],
        case_id=None, preview=None, tradingview=None, zerodha=None,
        now_ist="2026-10-26T15:30:00+05:30"),
        "retail", dict(run_id="r", date="2026-10-26"))
    assert "Portfolio intelligence" in markup
    assert "PARTIAL_COVERAGE" in markup


# ==========================================================================
# the import carriers still agree once the analysis is attached
# ==========================================================================
def test_every_carrier_produces_the_same_positions_and_so_the_same_shares():
    """CSV, JSON, manual entry and PDF must analyse identically.

    Sector is excluded: a PDF statement has no sector column, and the rows
    are enriched from NSE reference data instead. The positions — symbol,
    quantity, value — are what the shares are computed from and they must
    match exactly.
    """
    import csv
    import io

    bodies = {"csv": TP.to_csv(FLAT), "json": TP.to_json(FLAT)}
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(TP.COLUMNS))
    writer.writeheader()
    for row in TP.to_manual_entries(FLAT):
        writer.writerow(row)
    bodies["manual"] = buffer.getvalue()

    from seraph.decision_support.portfolio_import import holdings_csv_from_pdf
    bodies["pdf"] = holdings_csv_from_pdf(TP.to_pdf(FLAT))["csv"]

    shares = {}
    for name, body in bodies.items():
        accepted = parse_holdings(body, source_name=f"{name}.csv").accepted
        result = portfolio_overlay(
            [dict(symbol=a.symbol, value=a.value, quantity=a.quantity,
                  sector="X") for a in accepted], {})
        assert result.status == "ok", (name, getattr(result, "error", None))
        shares[name] = sorted(
            (h["symbol"], round(h["exposurePct"], 6))
            for h in result.value["byHolding"])

    base = shares["csv"]
    for name, rows in shares.items():
        assert rows == base, f"{name} analyses to different shares than CSV"
