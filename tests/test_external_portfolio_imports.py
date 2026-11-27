"""TradingView and Zerodha imports: their gates, their limits, their routes.

These are the two integrations that read something outside SERAPH — a public
page and a real brokerage account. What is tested here is mostly refusal:
that a watchlist cannot become a portfolio, that a broker read cannot happen
without an explicit tick, and that both are reachable from the Workspace UI
rather than living as backend functions nobody can call.

Nothing here touches the network or a real Kite account. Live verification is
recorded in `portfolio_import.VERIFICATION` and the session report.
"""
from __future__ import annotations

import json
import re

import pytest

from seraph.dashboard.console_backend import WORKFLOW_ROLES
from seraph.decision_support.portfolio_import import (
    FETCH_MAX_BYTES, VERIFICATION, ImportUnsupported, holdings_csv_from_zerodha,
    http_fetch, tradingview_watchlist_symbols)

ROLES = ("retail", "institutional", "regulator")

# A fragment in the shape TradingView actually serves: symbols appear in the
# RAW HTML as EXCHANGE:SYMBOL, not in rendered text. Verified against
# https://www.tradingview.com/watchlists/349293337/ on 2026-10-26.
TV_HTML = (
    '<script>{"symbols":["NSE:RELIANCE","NSE:TATASTEEL","BSE:SUNPHARMA",'
    '"NSE:RELIANCE","NASDAQ:AAPL"]}</script>')


# --------------------------------------------------------------------------
# TradingView: a watchlist is not a portfolio
# --------------------------------------------------------------------------
def test_real_url_forms_are_accepted():
    # All three forms occur in the wild; the `in.` locale is how the NSE
    # watchlists were shared, and the bare host is what a copied link gives.
    for url in ("https://www.tradingview.com/watchlists/349293337/",
                "https://in.tradingview.com/watchlists/123274672/",
                "https://tradingview.com/watchlists/349293337"):
        got = tradingview_watchlist_symbols(url, fetch=lambda _: TV_HTML)
        assert got["symbols"], f"{url} parsed to nothing"


@pytest.mark.parametrize("url", [
    "https://www.tradingview.com/watchlists/abc123/",   # id must be numeric
    "https://www.tradingview.com/chart/NIFTY/xyz/",     # not a watchlist
    "https://example.com/watchlists/123/",              # not TradingView
    "",
])
def test_non_watchlist_urls_are_refused(url):
    with pytest.raises(ImportUnsupported):
        tradingview_watchlist_symbols(url, fetch=lambda _: TV_HTML)


def test_symbols_come_out_deduplicated_and_in_order():
    got = tradingview_watchlist_symbols(
        "https://www.tradingview.com/watchlists/349293337/",
        fetch=lambda _: TV_HTML)
    assert got["symbols"] == ["RELIANCE", "TATASTEEL", "SUNPHARMA"]


def test_foreign_listings_are_not_collected():
    # SERAPH is an NSE system. A US symbol on the page is not an error and is
    # not silently treated as an Indian one — it is simply not collected.
    got = tradingview_watchlist_symbols(
        "https://www.tradingview.com/watchlists/349293337/",
        fetch=lambda _: TV_HTML)
    assert "AAPL" not in got["symbols"]


def test_a_watchlist_never_claims_to_be_a_portfolio():
    """The invariant. A watchlist has no quantities, so it cannot be sized."""
    got = tradingview_watchlist_symbols(
        "https://www.tradingview.com/watchlists/349293337/",
        fetch=lambda _: TV_HTML)
    assert got["portfolio_ready"] is False
    assert "quantities" in got["reason"]
    # and nothing quantity-shaped is invented anywhere in the result
    assert not any(k in got for k in ("quantity", "value", "holdings", "csv"))


def test_parser_will_not_fetch_on_its_own():
    with pytest.raises(ImportUnsupported) as exc:
        tradingview_watchlist_symbols(
            "https://www.tradingview.com/watchlists/349293337/")
    assert "authorise" in str(exc.value)


def test_page_with_no_indian_symbols_returns_empty_not_an_error():
    got = tradingview_watchlist_symbols(
        "https://www.tradingview.com/watchlists/349293337/",
        fetch=lambda _: "<html>NASDAQ:AAPL NYSE:RHI</html>")
    assert got["symbols"] == []
    assert got["portfolio_ready"] is False


# --------------------------------------------------------------------------
# the authorised fetcher
# --------------------------------------------------------------------------
def test_fetcher_refuses_plain_http():
    with pytest.raises(ImportUnsupported):
        http_fetch("http://www.tradingview.com/watchlists/349293337/")


def test_fetcher_has_a_size_ceiling_declared():
    assert FETCH_MAX_BYTES <= 16_000_000


# --------------------------------------------------------------------------
# Zerodha: the account is not read without an explicit yes
# --------------------------------------------------------------------------
def test_zerodha_refuses_without_confirmation():
    with pytest.raises(ImportUnsupported) as exc:
        holdings_csv_from_zerodha()
    assert "confirmation" in str(exc.value)


def test_zerodha_default_is_refusal_not_a_read():
    """`confirm` defaults to False, so an accidental call reads nothing.

    Asserted on the signature as well as the behaviour: a later refactor that
    flipped the default would make every render of the page hit the broker.
    """
    import inspect
    sig = inspect.signature(holdings_csv_from_zerodha)
    assert sig.parameters["confirm"].default is False


class _FakeKite:
    """Stands in for the authenticated client. Records what was called."""

    def __init__(self, payload):
        self.payload, self.calls = payload, []

    def _get(self, path):
        self.calls.append(path)
        return self.payload


def test_zerodha_reads_only_the_holdings_endpoint():
    client = _FakeKite({"data": [
        {"tradingsymbol": "TATASTEEL", "quantity": 150,
         "last_price": 167.67, "average_price": 172.4}]})
    got = holdings_csv_from_zerodha(client=client, confirm=True)
    assert client.calls == ["/portfolio/holdings"]
    assert got["rows"] == 1
    assert "TATASTEEL" in got["csv"]


def test_zerodha_skips_rather_than_zeroes_an_unvalued_row():
    """A holding with no price must not reach the analysis valued at zero."""
    client = _FakeKite({"data": [
        {"tradingsymbol": "TATASTEEL", "quantity": 150, "last_price": 167.67},
        {"tradingsymbol": "NOPRICE", "quantity": 10, "last_price": None}]})
    got = holdings_csv_from_zerodha(client=client, confirm=True)
    assert got["rows"] == 1
    assert [s["symbol"] for s in got["skipped"]] == ["NOPRICE"]
    assert "NOPRICE" not in got["csv"]


def test_zerodha_reports_an_unreadable_response_rather_than_importing_nothing():
    with pytest.raises(ImportUnsupported) as exc:
        holdings_csv_from_zerodha(client=_FakeKite({"data": "not a list"}),
                                  confirm=True)
    assert "shape" in str(exc.value)


def test_zerodha_values_are_labelled_as_kites_own():
    client = _FakeKite({"data": [
        {"tradingsymbol": "TATASTEEL", "quantity": 150, "last_price": 167.67}]})
    note = holdings_csv_from_zerodha(client=client, confirm=True)["note"]
    assert "not a SERAPH valuation" in note
    assert "no sector" in note


# --------------------------------------------------------------------------
# both are reachable from the UI, not just from Python
# --------------------------------------------------------------------------
def test_both_ops_are_routed_and_available_to_every_role():
    for op in ("ws_tradingview", "ws_zerodha"):
        assert op in WORKFLOW_ROLES, f"{op} has no route to a user"
        assert set(WORKFLOW_ROLES[op]) == set(ROLES)


def test_workspace_renders_a_control_for_each_integration():
    from seraph.dashboard.redesign.component_workspace import _external_imports

    html = _external_imports({})
    ops = set(re.findall(r'data-rd-op="(\w+)"', html))
    assert {"ws_tradingview", "ws_zerodha"} <= ops

    # the URL field and the consent box are wired to the right argument names
    assert 'data-rd-field-url="rd-ws-tvurl"' in html
    assert 'data-rd-checked-confirm="rd-ws-zconfirm"' in html
    assert 'id="rd-ws-zconfirm"' in html and 'type="checkbox"' in html


def test_the_consent_box_sends_a_boolean_not_the_string_on():
    """`data-rd-checked-` exists because `data-rd-field-` would send "on".

    A checkbox's `.value` is "on" whether or not it is ticked, so reading the
    consent box through `data-rd-field-` would send a truthy string from an
    UNTICKED box and the backend would read a confirmation nobody gave.
    """
    from pathlib import Path
    js = Path("seraph/dashboard/redesign/console_component/"
              "redesign_views.js").read_text(encoding="utf-8")
    assert "data-rd-checked-" in js
    assert "box.checked" in js

    from seraph.dashboard.redesign.component_workspace import _external_imports
    html = _external_imports({})
    assert 'data-rd-field-confirm' not in html


def test_the_ui_states_the_watchlist_limit_and_the_unverified_status():
    from seraph.dashboard.redesign.component_workspace import _external_imports

    html = _external_imports({})
    assert "no quantities" in html          # not a portfolio
    assert "read-only" in html              # Zerodha scope
    assert "GET /portfolio/holdings" in html
    if not VERIFICATION["nse_symbol_extraction"]["verified"]:
        assert "unverified" in html.lower()


def test_found_symbols_are_offered_as_a_watchlist_not_as_holdings():
    from seraph.dashboard.redesign.component_workspace import _external_imports

    html = _external_imports(dict(tradingview=dict(
        symbols=["RELIANCE", "TATASTEEL"], portfolio_ready=False, reason="x")))
    assert 'data-rd-op="ws_watchlist_save"' in html
    # never offered to the holdings path
    assert 'data-rd-op="ws_commit"' not in html
    items = re.search(r'id="rd-ws-wlitems"[^>]*>(.*?)</textarea>', html)
    assert items and json.loads(items.group(1).replace("&quot;", '"')) == [
        "RELIANCE", "TATASTEEL"]


def test_verification_record_distinguishes_url_from_symbol_extraction():
    """The two halves reached different evidence; one number would overstate."""
    assert VERIFICATION["watchlist_url"]["verified"] is True
    assert VERIFICATION["nse_symbol_extraction"]["verified"] is False
    assert VERIFICATION["portfolio_url"]["supported"] is False
    assert VERIFICATION["quantities"]["supported"] is False
