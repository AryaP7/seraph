"""End-to-end Portfolio Intelligence test against the acquired corpus.

Drives the REAL console dispatch (`console_backend._workflow`) with the
browser-shaped events `redesign_views.js` sends, over an isolated workspace
store, using prices read from `daily_prices`. Nothing here invents a price,
a score or a warning.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import traceback
import pathlib
from pathlib import Path

OUT = Path(sys.argv[1])
WORKDIR = OUT.parent / "ws"
WORKDIR.mkdir(parents=True, exist_ok=True)
os.environ["SERAPH_WORKSPACE_DIR"] = str(WORKDIR)

from fixtures import test_portfolio as TP            # noqa: E402
from seraph.dashboard import console_backend as CB   # noqa: E402
from seraph.dashboard import workspace_service as svc  # noqa: E402

report: dict = {}
POINT = {"date": "2026-10-26", "run_id": "e2e", "evaluation_timestamp": None}


def step(name):
    def wrap(fn):
        print(f"\n=== {name} ===", flush=True)
        try:
            value = fn()
            report[name] = dict(ok=True, value=value)
            print(json.dumps(value, default=str, indent=1)[:4000], flush=True)
            return value
        except Exception as exc:                              # noqa: BLE001
            report[name] = dict(ok=False, error=f"{type(exc).__name__}: {exc}",
                                trace=traceback.format_exc()[-2000:])
            print(f"FAILED {type(exc).__name__}: {exc}", flush=True)
            traceback.print_exc()
            return None
    return wrap


# ---------------------------------------------------------------- prices
def read_prices():
    import asyncio
    import asyncpg
    from seraph.store.bootstrap import DEFAULT_DSN

    symbols = [h["symbol"] for h in TP.HOLDINGS]

    async def go():
        conn = await asyncpg.connect(DEFAULT_DSN, timeout=10)
        try:
            day = await conn.fetchval("SELECT MAX(date) FROM daily_prices")
            rows = await conn.fetch(
                "SELECT symbol, close FROM daily_prices WHERE date=$1 "
                "AND symbol = ANY($2::text[])", day, symbols)
            universe = await conn.fetchval(
                "SELECT COUNT(DISTINCT symbol) FROM daily_prices WHERE date=$1", day)
            return day, {r["symbol"]: float(r["close"]) for r in rows}, universe
        finally:
            await conn.close()
    return asyncio.run(go())


PRICES: dict = {}
MARKET_DATE = None


@step("01_market_data")
def _market():
    global PRICES, MARKET_DATE
    day, prices, universe = read_prices()
    MARKET_DATE = str(day)
    PRICES = prices
    POINT["evaluation_timestamp"] = f"{MARKET_DATE}T15:30:00+05:30"
    missing = [h["symbol"] for h in TP.HOLDINGS if h["symbol"] not in prices]
    return dict(latest_session=MARKET_DATE, symbols_priced=len(prices),
                symbols_in_session=universe, unpriced=missing,
                prices=prices, source="daily_prices (acquired corpus)")


# ------------------------------------------------------------- dispatch
def call(op, role="retail", **event):
    return CB._workflow(POINT, role, dict(op=op, **event))


def make_portfolio(name):
    return call("ws_create", name=name)["value"]["portfolio_id"]


FIRST_IMPORT_AT = "2026-10-26T10:00:00+05:30"
MUTATION_AT = "2026-10-26T15:45:00+05:30"
BACKDATED_AT = "2026-10-26T09:00:00+05:30"


def import_body(pid, body, source_name, effective_at=FIRST_IMPORT_AT):
    preview = call("ws_preview", portfolio_id=pid, body=body,
                   source_name=source_name)["value"]
    commit = call("ws_commit", portfolio_id=pid, body=body,
                  source_name=source_name, effective_at=effective_at)
    return preview, commit


def normalised(pid):
    """Stored holdings in two forms.

    `positions` is symbol/value/quantity -- what every carrier must agree on.
    `with_sector` adds the sector, which a PDF statement genuinely does not
    carry (the text has no sector column), so the two are reported apart
    rather than counted as a disagreement about the holdings themselves.
    """
    held = call("ws_holdings", portfolio_id=pid)["value"]
    rows = held["holdings"]
    return dict(
        positions=sorted((r["symbol"], round(float(r["value"]), 2),
                          int(r["quantity"])) for r in rows),
        with_sector=sorted((r["symbol"], round(float(r["value"]), 2),
                            int(r["quantity"]), r.get("sector") or "")
                           for r in rows)), held


IMPORTED: dict = {}


@step("02_import_csv")
def _csv():
    pid = make_portfolio("E2E CSV")
    body = TP.to_csv(PRICES)
    preview, commit = import_body(pid, body, "fictional_holdings.csv")
    rows, held = normalised(pid)
    IMPORTED["csv"] = (pid, rows)
    return dict(portfolio_id=pid, accepted=preview["accepted"],
                rejected=preview["rejected"],
                total_value=preview.get("total_value"),
                snapshot=commit["value"].get("snapshot_id"),
                holdings=rows)


@step("03_import_pdf")
def _pdf():
    pid = make_portfolio("E2E PDF")
    raw = TP.to_pdf(PRICES)
    body = "data:application/pdf;base64," + base64.b64encode(raw).decode()
    preview, commit = import_body(pid, body, "statement.pdf")
    rows, held = normalised(pid)
    IMPORTED["pdf"] = (pid, rows)
    return dict(portfolio_id=pid, pdf_bytes=len(raw),
                accepted=preview["accepted"],
                rejected=preview["rejected"],
                total_value=preview.get("total_value"),
                snapshot=commit["value"].get("snapshot_id"), holdings=rows)


@step("04_import_json")
def _json():
    pid = make_portfolio("E2E JSON")
    body = TP.to_json(PRICES)
    preview, commit = import_body(pid, body, "holdings.json")
    rows, held = normalised(pid)
    IMPORTED["json"] = (pid, rows)
    return dict(portfolio_id=pid, accepted=preview["accepted"],
                holdings=rows)


@step("05_import_manual")
def _manual():
    """Manual entry: the form's rows, serialised the way the console sends."""
    import csv
    import io
    pid = make_portfolio("E2E MANUAL")
    entries = TP.to_manual_entries(PRICES)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(TP.COLUMNS))
    writer.writeheader()
    for row in entries:
        writer.writerow(row)
    body = buf.getvalue()
    preview, commit = import_body(pid, body, "manual-entry")
    rows, held = normalised(pid)
    IMPORTED["manual"] = (pid, rows)
    return dict(portfolio_id=pid, entries=len(entries),
                accepted=preview["accepted"], holdings=rows)


@step("06_methods_agree")
def _agree():
    keys = sorted(IMPORTED)
    if not keys:
        return dict(methods=[], all_identical=False)
    base = IMPORTED[keys[0]][1]
    positions = {k: IMPORTED[k][1]["positions"] == base["positions"]
                 for k in keys}
    sectors = {k: IMPORTED[k][1]["with_sector"] == base["with_sector"]
               for k in keys}
    sector_values = {k: sorted({r[3] for r in IMPORTED[k][1]["with_sector"]})
                     for k in keys}
    return dict(methods=keys,
                positions_identical=positions,
                all_positions_identical=all(positions.values()),
                sectors_identical=sectors,
                sectors_present=sector_values,
                rows=len(base["positions"]),
                note=("symbol/quantity/value must match across every "
                      "carrier; sector is compared separately because a PDF "
                      "statement carries no sector column"))


# ------------------------------------------------------------- analysis
@step("07_sector_flags")
def _flags():
    measured = CB.sector_analysis(POINT["evaluation_timestamp"])
    return dict(available=measured.get("available"),
                reason=measured.get("reason"),
                sectors=measured.get("sectors"),
                flags=measured.get("flags"),
                mode=measured.get("analysis_mode"))


def analyse(pid, role="retail"):
    measured = CB.sector_analysis(POINT["evaluation_timestamp"])
    return svc.active_portfolio(
        dict(portfolio_id=pid, role=role, basis="current"), role,
        at=POINT["evaluation_timestamp"], flags=measured.get("flags") or {})


@step("08_analysis_engine")
def _analysis():
    pid = IMPORTED["csv"][0]
    out = analyse(pid)
    overlay = out["overlay"] or {}
    from seraph.decision_support.portfolio_quality import (
        concentration, exposure_state)
    return dict(portfolio_id=pid, context=out["context"],
                exposedPct=overlay.get("exposedPct"),
                coveredPct=overlay.get("coveredPct"),
                uncoveredPct=overlay.get("uncoveredPct"),
                totalValue=overlay.get("totalValue"),
                bySector=overlay.get("bySector"),
                byHolding=overlay.get("byHolding"),
                exposure_state=exposure_state(overlay),
                concentration=concentration(overlay),
                warnings=out.get("warnings"))


@step("09_quality_and_warnings")
def _quality():
    from seraph.decision_support.portfolio_quality import (
        analysable_rows, flag_coverage, inspect_rows, summary)
    from seraph.decision_support.workspace import parse_holdings

    body = TP.to_csv(PRICES)
    accepted = parse_holdings(body, source_name="e2e.csv").accepted
    priced = None
    try:
        import asyncio
        import asyncpg
        from seraph.store.bootstrap import DEFAULT_DSN

        async def go():
            conn = await asyncpg.connect(DEFAULT_DSN, timeout=10)
            try:
                # The column is a DATE; passing the string form of it is
                # what made this check silently unavailable, which in turn
                # let an unlisted symbol pass as verified.
                day = await conn.fetchval("SELECT MAX(date) FROM daily_prices")
                rows = await conn.fetch(
                    "SELECT symbol FROM daily_prices WHERE date=$1", day)
                return {r["symbol"] for r in rows}
            finally:
                await conn.close()
        priced = asyncio.run(go())
    except Exception as exc:                                  # noqa: BLE001
        priced = None
        print(f"corpus check unavailable: {exc}")

    findings = inspect_rows(accepted, priced=priced)
    # the same check against a symbol the corpus does not list
    bogus = parse_holdings("symbol,quantity,value\nNOTAREALSYMBOL,10,1000\n",
                           source_name="unknown.csv").accepted
    unknown_findings = inspect_rows(bogus, priced=priced)
    measured = CB.sector_analysis(POINT["evaluation_timestamp"])
    split = analysable_rows(accepted)
    rows = split["rows"]
    return dict(summary=summary(findings), findings=findings,
                unsupported_security=dict(
                    findings=unknown_findings,
                    summary=summary(unknown_findings)),
                coverage=flag_coverage(rows, measured.get("flags") or {}),
                analysable=len(rows), withheld=split["withheld"],
                accepted=len(accepted),
                corpus_checked=priced is not None,
                corpus_symbols=(len(priced) if priced is not None else None))


@step("10_change_reruns")
def _change():
    """Change holdings, re-import, and compare the analysis."""
    import csv
    import io

    from seraph.decision_support.portfolio_quality import concentration
    pid = IMPORTED["csv"][0]
    before = analyse(pid)["overlay"] or {}

    rows = TP.rows(PRICES)
    changed = []
    for row in rows:
        row = dict(row)
        if row["symbol"] == "HDFCBANK":          # the largest financial: drop it
            continue
        if row["symbol"] == "MARUTI":            # 40 -> 400 shares
            row["quantity"] = 400
            close = PRICES.get("MARUTI")
            row["value"] = round(close * 400, 2) if close else None
        changed.append(row)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(TP.COLUMNS))
    writer.writeheader()
    for row in changed:
        writer.writerow({k: ("" if row.get(k) is None else row[k])
                         for k in TP.COLUMNS})
    body = buf.getvalue()
    call("ws_preview", portfolio_id=pid, body=body, source_name="changed.csv")

    # First at an EARLIER effective time than the snapshot already in force.
    # Snapshots are append-only and `current_holdings` takes the latest
    # effective_at, so this must leave the analysis untouched -- and it is
    # worth asserting, because a user who back-dates an edit would otherwise
    # see nothing happen and conclude the engine ignored them.
    call("ws_commit", portfolio_id=pid, body=body, source_name="changed.csv",
         effective_at=BACKDATED_AT,
         note="E2E mutation back-dated: must NOT become current")
    backdated = analyse(pid)["overlay"] or {}

    # Then at a later one, which is what an edit normally is.
    call("ws_commit", portfolio_id=pid, body=body, source_name="changed.csv",
         effective_at=MUTATION_AT,
         note="E2E mutation: HDFCBANK sold, MARUTI 40->400")
    after = analyse(pid)["overlay"] or {}

    def sectors_of(overlay):
        return {s["sectorId"]: round(s["pct"], 4)
                for s in (overlay.get("bySector") or [])}

    return dict(
        backdated_commit_ignored=dict(
            total=backdated.get("totalValue"),
            holdings=len(backdated.get("byHolding") or []),
            unchanged=(backdated.get("totalValue") == before.get("totalValue")
                       and len(backdated.get("byHolding") or [])
                       == len(before.get("byHolding") or [])),
            why=("committed at 09:00 IST while the 10:00 IST snapshot was "
                 "already in force; current_holdings takes the latest "
                 "effective_at that is not in the future")),
        before=dict(total=before.get("totalValue"),
                    exposedPct=before.get("exposedPct"),
                    holdings=len(before.get("byHolding") or []),
                    sectors=sectors_of(before)),
        after=dict(total=after.get("totalValue"),
                   exposedPct=after.get("exposedPct"),
                   holdings=len(after.get("byHolding") or []),
                   sectors=sectors_of(after)),
        changed=dict(
            total=before.get("totalValue") != after.get("totalValue"),
            holding_count=len(before.get("byHolding") or []) != len(after.get("byHolding") or []),
            sector_mix=sectors_of(before) != sectors_of(after)),
        concentration_before=concentration(before),
        concentration_after=concentration(after),
        snapshots=call("ws_snapshots", portfolio_id=pid)["value"])


# --------------------------------------------------------- failure cases
@step("11_failure_cases")
def _failures():
    out = {}
    pid = make_portfolio("E2E FAILURES")

    def expect(label, fn):
        try:
            value = fn()
            out[label] = dict(raised=False, value=str(value)[:400])
        except Exception as exc:                              # noqa: BLE001
            out[label] = dict(raised=True, error=f"{type(exc).__name__}: {exc}"[:400])

    expect("missing_price", lambda: call(
        "ws_preview", portfolio_id=pid,
        body="symbol,quantity,value\nRELIANCE,10,\n", source_name="nopx.csv"))
    expect("unsupported_security", lambda: call(
        "ws_preview", portfolio_id=pid,
        body="symbol,quantity,value\nNOTAREALSYMBOL,10,1000\n",
        source_name="unknown.csv"))
    expect("malformed_csv", lambda: call(
        "ws_preview", portfolio_id=pid, body="this is not a holdings file",
        source_name="junk.csv"))
    expect("corrupt_pdf", lambda: call(
        "ws_preview", portfolio_id=pid,
        body="data:application/pdf;base64," + base64.b64encode(
            b"%PDF-1.4 truncated").decode(), source_name="corrupt.pdf"))
    expect("scanned_pdf_no_text", lambda: call(
        "ws_preview", portfolio_id=pid,
        body="data:application/pdf;base64," + base64.b64encode(
            TP._text_pdf(["SCAN WITH NO HOLDING LINES"])).decode(),
        source_name="scanned.pdf"))
    expect("empty_upload", lambda: call(
        "ws_preview", portfolio_id=pid, body="   ", source_name="empty.csv"))
    expect("oversized_upload", lambda: call(
        "ws_preview", portfolio_id=pid, body="x" * 4_000_001,
        source_name="huge.csv"))
    expect("permission_other_role", lambda: svc.active_portfolio(
        dict(portfolio_id=IMPORTED["csv"][0], role="retail", basis="current"),
        "institutional", at=POINT["evaluation_timestamp"], flags={}))
    expect("stale_request", lambda: CB.dispatch(
        None, POINT, "retail", dict(op="ws_portfolios", run_id="wrong",
                                    date="1999-01-01")))
    expect("duplicate_snapshot_time", lambda: call(
        "ws_commit", portfolio_id=IMPORTED["csv"][0], body=TP.to_csv(PRICES),
        source_name="dup.csv", effective_at=FIRST_IMPORT_AT))
    expect("zerodha_unconfirmed", lambda: call("ws_zerodha", confirm=False))
    expect("tradingview_portfolio_url", lambda: call(
        "ws_tradingview", url="https://www.tradingview.com/portfolio/abc/"))
    return out


# ------------------------------------------------- external integrations
@step("12_tradingview_live")
def _tv():
    from seraph.decision_support.portfolio_import import VERIFICATION
    url = "https://www.tradingview.com/watchlists/349293337/"
    try:
        found = call("ws_tradingview", url=url)["value"]
        return dict(url=url, reachable=True, symbols=len(found["symbols"]),
                    first=found["symbols"][:12],
                    portfolio_ready=found["portfolio_ready"],
                    reason=found["reason"],
                    verification=VERIFICATION["nse_symbol_extraction"])
    except Exception as exc:                                  # noqa: BLE001
        return dict(url=url, reachable=False,
                    error=f"{type(exc).__name__}: {exc}"[:500],
                    verification=VERIFICATION)


@step("13_zerodha_live")
def _zerodha():
    try:
        value = call("ws_zerodha", confirm=True)["value"]
        return dict(reached_broker=True, rows=value.get("rows"),
                    skipped=value.get("skipped"), note=value.get("note"))
    except Exception as exc:                                  # noqa: BLE001
        return dict(reached_broker=False,
                    blocker=f"{type(exc).__name__}: {exc}"[:600])


@step("14_csrs_and_flag_blockers")
def _csrs():
    """Is CSRS available, and if not, what exactly blocks it?

    Portfolio analysis does not consume CSRS -- the overlay needs FR14
    sector micro-flags, which is a different artefact -- so both are
    reported, each with its own blocker, rather than one standing in for
    the other.
    """
    from seraph.dashboard.redesign import current_session as CS
    from seraph.dashboard.redesign import data as D

    out = {}
    try:
        paths = D.store_paths()
        session = CS.latest_session(str(paths["live"]))
        status = CS.composite_status(session, paths["live"])
        out["csrs"] = dict(
            available=bool(status.get("available")),
            value=status.get("value"),
            ci=[status.get("ci_lower"), status.get("ci_upper")],
            mask=status.get("mask"), stream=status.get("stream"),
            as_of=status.get("as_of"), computed_at=status.get("computed_at"),
            publication_state=status.get("publication_state"),
            publishable=status.get("publishable"),
            publication_reasons=(status.get("publication_reasons") or [])[:4],
            blocker=(None if status.get("publishable") else
                     "scored but withheld; see publication_reasons"))
    except Exception as exc:                                  # noqa: BLE001
        out["csrs"] = dict(available=False,
                           blocker=f"{type(exc).__name__}: {exc}"[:400])

    measured = CB.sector_analysis(POINT["evaluation_timestamp"])
    reasons = {}
    for sector in measured.get("sectors") or ():
        reasons.setdefault(str(sector.get("reason")), []).append(
            sector.get("sector"))
    out["fr14_sector_flags"] = dict(
        available=bool(measured.get("available")),
        flags=measured.get("flags") or {},
        baskets=len(measured.get("sectors") or ()),
        blocker_by_reason={k: v for k, v in reasons.items()},
        consequence=("with no micro-flag, exposedPct is not a measurement; "
                     "exposure_state reports no_coverage and the frontend "
                     "prints the headline instead of a 0%"))
    return out


@step("15_frontend_render")
def _render():
    """Render the REAL Workspace view HTML for the imported portfolio.

    This is the frontend's own code path: `app._portfolio_analysis` resolves
    the saved snapshot exactly as the running console does, and
    `component_workspace.workspace` produces the markup the console displays.
    The assertions are on the rendered HTML, so a panel that silently
    stopped rendering would fail here rather than look fine in a dict.
    """
    from seraph.dashboard.redesign import app as APP
    from seraph.dashboard.redesign import component_workspace as W

    pid = IMPORTED["csv"][0]
    measured = CB.sector_analysis(POINT["evaluation_timestamp"])
    analysis = APP._portfolio_analysis(pid, "retail", POINT,
                                       measured.get("flags"))
    held = call("ws_holdings", portfolio_id=pid)["value"]
    bundle = dict(identity_note="e2e", portfolios=[dict(
        portfolio_id=pid, name="E2E CSV")], portfolio_id=pid, holdings=held,
        analysis=analysis, scenarios=[], scenario_id=None, cases=[],
        case_id=None, preview=None, tradingview=None, zerodha=None,
        now_ist=POINT["evaluation_timestamp"])
    markup = W.workspace(bundle, "retail",
                         dict(run_id="e2e", date=MARKET_DATE))

    out = pathlib.Path(OUT).with_name("workspace_render.html")
    out.write_text(markup, encoding="utf-8")

    checks = {
        "intelligence_panel": "Portfolio intelligence" in markup,
        "concentration_table": "effective positions" in markup,
        "sector_risk_table": "sector risk" in markup,
        "exposure_by_holding": "exposure by holding" in markup,
        "headline_present": bool(analysis.get("exposure", {}).get("headline")
                                 and analysis["exposure"]["headline"][:40] in markup),
        "largest_holding_shown": (analysis.get("concentration", {})
                                  .get("topHoldingSymbol", "zzz") in markup),
        "no_misleading_zero": "not measured" in markup
                              or analysis["exposure"]["display"] is not None,
        "warnings_rendered": (not analysis.get("warnings")
                              or analysis["warnings"][0]["code"] in markup),
    }
    return dict(html_bytes=len(markup), written=str(out), checks=checks,
                all_checks_pass=all(checks.values()),
                analysis_available=analysis.get("available"),
                exposure_headline=(analysis.get("exposure") or {}).get("headline"),
                concentration=analysis.get("concentration"),
                warnings=analysis.get("warnings"))


OUT.write_text(json.dumps(dict(market_date=MARKET_DATE, steps=report),
                          default=str, indent=1), encoding="utf-8")
print(f"\n\nwrote {OUT}")
failed = [k for k, v in report.items() if not v.get("ok")]
print("FAILED STEPS:", failed or "none")
