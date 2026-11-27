# Regression tests for Portfolio Intelligence (FR43 inputs and analysis).
"""Import carriers, validation, analysis and the integrity findings.

The fixture uses REAL NSE symbols with INVENTED ownership. Nothing here
invents a market price: prices come from `daily_prices` when the test needs
them, and the tests that do not need real prices use an explicit flat price
so the arithmetic is checkable by eye.
"""
from pathlib import Path

import pytest

from fixtures import test_portfolio as TP
from seraph.decision_support.portfolio import portfolio_overlay
from seraph.decision_support.portfolio_import import (
    ImportUnsupported,
    holdings_csv_from_pdf,
    holdings_csv_from_zerodha,
    tradingview_watchlist_symbols,
)
from seraph.decision_support.portfolio_quality import (
    analysable_rows,
    flag_coverage,
    inspect_rows,
    summary,
)
from seraph.decision_support.workspace import parse_holdings

FLAT = {h["symbol"]: 100.0 for h in TP.HOLDINGS}


def _accepted(body, name="t.csv"):
    return parse_holdings(body, source_name=name).accepted


def _norm(accepted):
    return sorted((a.symbol, round(float(a.value), 2)) for a in accepted)


# ==========================================================================
# the fixture is honest about what it is
# ==========================================================================
def test_the_fixture_marks_every_row_as_a_test_input():
    rows = TP.rows(FLAT)
    assert len(rows) == len(TP.HOLDINGS) >= 8
    for row in rows:
        assert TP.MARKER in row["note"], (
            "an invented holding must say so on every row")


def test_the_fixture_invents_no_price():
    """Values come from the supplied prices, never from the fixture."""
    doubled = {k: v * 2 for k, v in FLAT.items()}
    base = {r["symbol"]: r["value"] for r in TP.rows(FLAT)}
    after = {r["symbol"]: r["value"] for r in TP.rows(doubled)}
    for symbol, value in base.items():
        assert after[symbol] == pytest.approx(value * 2)


# ==========================================================================
# import carriers
# ==========================================================================
def test_csv_json_and_manual_entry_agree_exactly():
    """Every carrier ends at the same validator, so they must agree."""
    import csv
    import io

    csv_rows = _accepted(TP.to_csv(FLAT))
    json_rows = _accepted(TP.to_json(FLAT), "t.json")

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(TP.COLUMNS))
    writer.writeheader()
    for row in TP.to_manual_entries(FLAT):
        writer.writerow(row)
    manual_rows = _accepted(buffer.getvalue(), "manual")

    assert len(csv_rows) == len(TP.HOLDINGS)
    assert _norm(csv_rows) == _norm(json_rows) == _norm(manual_rows)


def test_pdf_import_recovers_every_holding_and_its_value():
    extracted = holdings_csv_from_pdf(TP.to_pdf(FLAT))
    assert extracted["rows"] == len(TP.HOLDINGS)
    rows = _accepted(extracted["csv"], "statement.pdf")
    assert _norm(rows) == _norm(_accepted(TP.to_csv(FLAT))), (
        "PDF import must agree with CSV on symbols and values")


def test_pdf_import_does_not_recover_sector():
    """A known limitation, pinned so it cannot be forgotten or overclaimed.

    A broker statement carries no sector column, so sector is lost and the
    holding groups under UNCLASSIFIED. The value is right; the
    classification is absent, and absent is what it must read as.
    """
    rows = _accepted(holdings_csv_from_pdf(TP.to_pdf(FLAT))["csv"], "s.pdf")
    assert all(r.sector in (None, "", "unclassified") for r in rows)


@pytest.mark.parametrize("blob", [b"", b"not a pdf", b"%PDF-1.4\ntruncated"])
def test_malformed_pdf_is_refused_not_guessed(blob):
    with pytest.raises(ImportUnsupported):
        holdings_csv_from_pdf(blob, seconds=8)


# ==========================================================================
# TradingView and Zerodha — what is real and what is not
# ==========================================================================
def test_tradingview_portfolio_url_is_reported_unsupported():
    """TradingView offers no public share URL for portfolios.

    Checked against their support documentation: portfolios are created by
    CSV/XLSX import, manual entry or from a watchlist, and there is no
    holdings export and no sharing feature.
    """
    from seraph.decision_support.portfolio_import import VERIFICATION

    assert VERIFICATION["portfolio_url"]["supported"] is False

    # The URL half WAS checked against live shared watchlists on 2026-10-26
    # (see test_external_portfolio_imports.py and the VERIFICATION record).
    # The symbol half was not: every NSE watchlist found had had its sharing
    # turned off and returned 404. Those two claims are recorded separately
    # precisely so verifying one cannot quietly promote the other.
    assert VERIFICATION["watchlist_url"]["verified"] is True
    assert VERIFICATION["nse_symbol_extraction"]["verified"] is False, (
        "NSE extraction has not been checked against a live NSE watchlist; "
        "saying otherwise would overclaim")


def test_a_watchlist_is_symbols_only_and_never_a_portfolio():
    got = tradingview_watchlist_symbols(
        "https://www.tradingview.com/watchlists/1/",
        fetch=lambda url: "NSE:RELIANCE NSE:TCS BSE:ITC NSE:RELIANCE")
    assert got["symbols"] == ["RELIANCE", "TCS", "ITC"], "and deduplicated"
    assert got["portfolio_ready"] is False, (
        "a watchlist carries no quantities, so it cannot be a portfolio")


@pytest.mark.parametrize("url", ["https://example.com/x",
                                 "https://www.tradingview.com/chart/A/",
                                 "not-a-url"])
def test_a_non_watchlist_url_is_refused(url):
    with pytest.raises(ImportUnsupported):
        tradingview_watchlist_symbols(url, fetch=lambda u: "")


def test_the_network_read_must_be_supplied_by_the_caller():
    """A parser must not decide on its own to call a third party."""
    with pytest.raises(ImportUnsupported):
        tradingview_watchlist_symbols(
            "https://www.tradingview.com/watchlists/1/")


def test_zerodha_holdings_import_refuses_rather_than_stubs():
    with pytest.raises(ImportUnsupported):
        holdings_csv_from_zerodha()


# ==========================================================================
# validation
# ==========================================================================
@pytest.mark.parametrize("body,reason", [
    ("symbol,quantity,value\nRELIANCE,10,abc\n", "not a number"),
    ("symbol,quantity,value\nRELIANCE,-5,100\n", "negative"),
    ("symbol,quantity,value\nRELIANCE,nan,100\n", "finite"),
    ('{"holdings": [ {"symbol"', "JSON"),
    ("", "header"),
])
def test_malformed_input_is_rejected_with_an_actionable_reason(body, reason):
    preview = parse_holdings(body, source_name="bad")
    assert preview.rejected, f"{body!r} should have been rejected"
    assert any(reason.lower() in r.reason.lower() for r in preview.rejected), (
        f"the rejection should mention {reason!r}: "
        f"{[r.reason for r in preview.rejected]}")


def test_a_duplicate_symbol_is_collapsed_not_double_counted():
    rows = _accepted("symbol,quantity,value\nRELIANCE,10,1000\n"
                     "RELIANCE,5,500\n")
    assert len(rows) == 1


# ==========================================================================
# the two integrity defects
# ==========================================================================
def test_an_unpriced_holding_is_withheld_not_valued_at_zero():
    """`to_holding()` coerces a missing value to 0.0; `analysable_rows`
    must not pass that zero into the analysis as if it were measured."""
    prices = dict(FLAT)
    del prices["MARUTI"]
    accepted = _accepted(TP.to_csv(prices))

    coerced = [h for h in (a.to_holding() for a in accepted)
               if h["symbol"] == "MARUTI"]
    assert coerced and coerced[0]["value"] == 0.0, (
        "this pins the existing coercion; if it changes, this test should "
        "be revisited rather than silently passing")

    split = analysable_rows(accepted)
    assert "MARUTI" not in {r["symbol"] for r in split["rows"]}
    assert "MARUTI" in {w["symbol"] for w in split["withheld"]}
    assert split["withheld"][0]["reason"]


def test_an_unknown_symbol_is_reported_when_a_corpus_is_supplied():
    accepted = _accepted("symbol,quantity,value\nNOTAREALSYMBOL,10,1000\n")
    findings = inspect_rows(accepted, priced={"RELIANCE", "TCS"})
    assert findings["unknown"] == ["NOTAREALSYMBOL"]
    assert any("not in the price corpus" in line for line in summary(findings))


def test_an_unchecked_corpus_is_declared_rather_than_passing_silently():
    findings = inspect_rows(_accepted(TP.to_csv(FLAT)), priced=None)
    assert findings["checked_symbols"] is False
    assert any("not checked" in line for line in summary(findings))


def test_sector_enrichment_fills_only_what_it_is_given():
    rows = _accepted(holdings_csv_from_pdf(TP.to_pdf(FLAT))["csv"], "s.pdf")
    split = analysable_rows(rows, sectors={"RELIANCE": "ENERGY"})
    by_symbol = {r["symbol"]: r for r in split["rows"]}
    assert by_symbol["RELIANCE"]["sector"] == "ENERGY"
    assert by_symbol["RELIANCE"]["sector_source"] == "symbol sector map"
    assert by_symbol["TCS"]["sector"] == "unclassified", (
        "a symbol absent from the map must stay unclassified, not guessed")


# ==========================================================================
# the FR14 taxonomy mismatch
# ==========================================================================
def test_the_flag_taxonomy_does_not_address_nse_macro_sectors():
    """The reason `exposedPct` is 0.0 even when flags exist.

    FR14 emits `steel`, `aluminium`, `solar`…; a portfolio is classified in
    NSE macro-sectors. The two never match, so no holding can be flagged.
    """
    holdings = [a.to_holding() for a in _accepted(TP.to_csv(FLAT))]
    coverage = flag_coverage(holdings, {"steel": "amber"})
    assert coverage["flags_present"] is True
    assert coverage["overlap"] == []
    assert coverage["addressable"] is False
    assert "NOT that they were checked and found clear" in coverage["reason"]


def test_overlapping_taxonomies_are_reported_as_addressable():
    holdings = [dict(symbol="X", value=1.0, quantity=1, sector="steel")]
    coverage = flag_coverage(holdings, {"steel": "amber"})
    assert coverage["addressable"] is True
    assert coverage["overlap"] == ["steel"]


# ==========================================================================
# analysis
# ==========================================================================
def test_the_engine_sizes_the_portfolio_and_responds_to_change():
    holdings = [a.to_holding() for a in _accepted(TP.to_csv(FLAT))]
    flags = {"FINANCIAL SERVICES": "amber"}

    base = portfolio_overlay(holdings, flags)
    assert base.status == "ok"
    before = base.value

    mutated = [dict(h) for h in holdings]
    for row in mutated:
        if row["symbol"] == "HDFCBANK":
            row["value"] *= 3
    after = portfolio_overlay(mutated, flags).value

    assert after["totalValue"] > before["totalValue"]
    assert after["exposedPct"] > before["exposedPct"], (
        "tripling a flagged-sector holding must raise exposure")
    top = max(after["byHolding"], key=lambda h: h["exposurePct"])
    assert top["symbol"] == "HDFCBANK"


def test_removing_a_holding_removes_its_sector_from_the_breakdown():
    holdings = [a.to_holding() for a in _accepted(TP.to_csv(FLAT))]
    without = [h for h in holdings if h["symbol"] != "TATASTEEL"]
    sectors = {s["sectorId"] for s in portfolio_overlay(without, {}).value["bySector"]}
    assert "METALS & MINING" not in sectors


@pytest.mark.parametrize("rows", [[], None, [{"symbol": "X"}]])
def test_the_engine_refuses_unusable_input(rows):
    assert portfolio_overlay(rows, {}).status == "error"


def test_uncovered_share_is_reported_when_nothing_can_be_flagged():
    holdings = [a.to_holding() for a in _accepted(TP.to_csv(FLAT))]
    result = portfolio_overlay(holdings, {})
    assert result.value["uncoveredPct"] == pytest.approx(100.0)
    assert result.warnings, (
        "a portfolio nothing could be flagged against must warn, or a 0% "
        "exposure reads as a clean bill of health")


# ==========================================================================
# Zerodha read-only holdings import
# ==========================================================================
class _StubKite:
    """Stands in for the authenticated client. The real one is never called
    in tests: pulling somebody's actual positions is not a test fixture."""

    def __init__(self, data):
        self.data = data
        self.paths = []

    def _get(self, path):
        self.paths.append(path)
        return {"data": self.data}


def test_zerodha_import_refuses_without_explicit_confirmation():
    """It reads real financial positions, so it must be asked for."""
    with pytest.raises(ImportUnsupported) as excinfo:
        holdings_csv_from_zerodha(client=_StubKite([]))
    assert "confirmation" in str(excinfo.value).lower()


def test_zerodha_import_is_read_only():
    """Only the holdings endpoint is touched; nothing can place an order."""
    stub = _StubKite([{"tradingsymbol": "RELIANCE", "quantity": 10,
                       "last_price": 1190.0}])
    holdings_csv_from_zerodha(client=stub, confirm=True)
    assert stub.paths == ["/portfolio/holdings"]


def test_zerodha_holdings_reach_the_same_validator():
    stub = _StubKite([
        {"tradingsymbol": "RELIANCE", "quantity": 10, "last_price": 1190.0},
        {"tradingsymbol": "TCS", "quantity": 5, "last_price": 2530.0},
    ])
    got = holdings_csv_from_zerodha(client=stub, confirm=True)
    rows = _accepted(got["csv"], "kite")
    assert _norm(rows) == [("RELIANCE", 11900.0), ("TCS", 12650.0)]


@pytest.mark.parametrize("row,reason", [
    ({"tradingsymbol": "X", "quantity": None, "last_price": 10.0}, "quantity"),
    ({"tradingsymbol": "X", "quantity": 1, "last_price": None}, "last_price"),
    ({"tradingsymbol": "", "quantity": 1, "last_price": 1.0}, "tradingsymbol"),
    ({"tradingsymbol": "X", "quantity": "abc", "last_price": 1.0}, "numeric"),
])
def test_an_unusable_zerodha_row_is_skipped_not_zeroed(row, reason):
    got = holdings_csv_from_zerodha(client=_StubKite([row]), confirm=True)
    assert got["rows"] == 0
    assert got["skipped"] and reason in got["skipped"][0]["reason"]


def test_an_unreadable_zerodha_response_imports_nothing():
    class Broken:
        def _get(self, path):
            return {"data": "not a list"}

    with pytest.raises(ImportUnsupported):
        holdings_csv_from_zerodha(client=Broken(), confirm=True)
