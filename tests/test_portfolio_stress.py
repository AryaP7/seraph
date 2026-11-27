# C12 — Historical portfolio stress (FR43 presentation support).
"""A backtest that says it is one, built from files in this repository.

Two things this surface could get wrong, and the tests that stop them:

1. **Claiming more than a backtest.** It replays what instruments did
   between two past dates. SERAPH has no demonstrated predictive skill,
   so every path from the artefact to the screen must carry that and the
   panel must say it in its own title, not a footnote.

2. **Quietly flattering the portfolio.** An instrument with no price in
   the window — a company that listed after it — must be excluded and
   counted, never carried at a flat 1.0, which would dilute a fall and
   make every portfolio look more robust than it was.

The builder is also checked for being genuinely offline: it reads the
vendored CSVs and must not acquire a database or network dependency,
because the whole point is that this works with everything switched off.
"""
import json
import pathlib
import re

import pytest

from seraph.dashboard.redesign import tokens as T
from seraph.dashboard.redesign import workspace_payload as WP

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
TOOLS = (COMPONENT / "tools_ui.js").read_text(encoding="utf-8")
BUILDER = (pathlib.Path(WP.ROOT) / "scripts"
           / "build_portfolio_stress.py").read_text(encoding="utf-8")

_HAS_ARTEFACT = WP.STRESS_FILE.exists()
needs_artefact = pytest.mark.skipif(
    not _HAS_ARTEFACT, reason="run scripts/build_portfolio_stress.py first")


# --------------------------------------------------------------------------
# the builder stays offline
# --------------------------------------------------------------------------
def test_the_builder_needs_no_database_and_no_network():
    """The console must be demonstrable with everything switched off."""
    for forbidden in ("asyncpg", "psycopg", "requests", "httpx", "urllib",
                      "resolve_dsn", "socket"):
        assert forbidden not in BUILDER, (
            f"the stress builder imports {forbidden}; it must read only the "
            f"price files in this repository")
    assert "eod2_data" in BUILDER
    assert "ind_nifty500list.csv" in BUILDER


def test_the_builder_drops_non_equity_rows_and_bad_prices():
    body = BUILDER[BUILDER.index("def read_closes("):]
    body = body[:body.index("\ndef ")]
    assert '!= "EQ"' in body, "non-equity series must not be read as prices"
    assert "close > 0" in body, "a non-positive close is a defect, not a price"


# --------------------------------------------------------------------------
# the artefact
# --------------------------------------------------------------------------
@needs_artefact
def test_the_artefact_carries_its_own_caveat():
    body = json.loads(WP.STRESS_FILE.read_text(encoding="utf-8"))
    caveat = (body.get("provenance") or {}).get("caveat", "")
    assert "Not a forecast" in caveat
    assert "predictive skill" in caveat
    assert (body["provenance"]["source"]
            == "vendor/eod2/src/eod2_data/daily/*.csv")


@needs_artefact
def test_every_window_is_a_real_span_with_stated_coverage():
    out = WP._stress()
    assert out["available"] is True
    assert len(out["windows"]) >= 4
    for win in out["windows"]:
        assert win["start"] < win["end"], win["key"]
        assert win["sessions"] >= 5
        assert 0 < win["covered"] <= win["of"], (
            f"{win['key']} reports {win['covered']} of {win['of']} priced")
        assert win["note"], "a window must say what happened in it"
        # Paths are basis points indexed to the first session.
        for symbol, path in list(win["paths"].items())[:5]:
            assert len(path) == win["sessions"], symbol
            assert path[0] == 10000, (
                f"{symbol} is not indexed to its first session")


@needs_artefact
def test_a_window_without_a_benchmark_says_so_rather_than_substituting():
    """The index series begins 2012, so 2008 has no line to compare to."""
    out = WP._stress()
    for win in out["windows"]:
        bench = win["benchmark"]
        if bench.get("path"):
            assert bench["total_return"] is not None
            assert not bench.get("unavailable")
        else:
            assert bench.get("unavailable"), (
                f"{win['key']} has no benchmark path and no reason given")
            assert "2012" in bench["unavailable"]
            assert bench["total_return"] is None


@needs_artefact
def test_the_covid_window_matches_the_known_fall():
    """A sanity anchor: the NIFTY 500 fell about 38% into 23 March 2020."""
    out = WP._stress()
    covid = [w for w in out["windows"] if w["key"] == "covid-2020"]
    assert covid, "the COVID window is missing"
    move = covid[0]["benchmark"]["total_return"]
    assert -0.45 < move < -0.30, (
        f"the benchmark moved {move:.1%} through the COVID window, which "
        f"does not match the record")


@needs_artefact
def test_a_missing_artefact_is_reported_not_faked(monkeypatch, tmp_path):
    monkeypatch.setattr(WP, "STRESS_FILE", tmp_path / "absent.json")
    out = WP._stress()
    assert out["available"] is False
    assert "build_portfolio_stress" in out["reason"]
    assert "needs no database" in out["reason"]


# --------------------------------------------------------------------------
# the surface
# --------------------------------------------------------------------------
def test_an_unpriced_holding_is_excluded_and_counted_never_flat():
    """Carrying it at 1.0 would dilute the fall and flatter the portfolio."""
    body = TOOLS[TOOLS.index("function runStress("):]
    body = body[:body.index("\n  /* An area chart")]
    assert "missing.push(" in body
    assert "if (!path) {" in body, "an unpriced holding must not be weighted"
    # The weighted sum only ever runs over `priced`.
    assert "for (var j = 0; j < priced.length; j++)" in body


def _joined(source: str) -> str:
    """JS string concatenation collapsed, so a phrase split across a line
    break is matched as the reader will see it rather than as it is typed.

    Handles both `"a " + "b"` and `'a ' + "b"`, which is how the panel's
    prose happens to wrap.
    """
    return re.sub(r"""['"]\s*\+\s*['"]""", "", source)


def test_the_panel_titles_itself_as_history_not_prediction():
    assert "How these holdings behaved in past stress" in TOOLS
    caveat = TOOLS[TOOLS.index("var caveat ="):]
    caveat = _joined(caveat[:caveat.index("var gaps")])
    assert "This is a record, not a forecast." in caveat
    assert "no demonstrated predictive skill" in caveat


def test_the_excluded_holdings_are_named_on_screen():
    gaps = TOOLS[TOOLS.index("var gaps ="):]
    gaps = gaps[:gaps.index("return head")]
    assert "excluded rather than counted as flat" in gaps
    assert "listed after" in gaps, (
        "the reason a holding has no price must be given")


def test_the_weighting_uses_basis_points_consistently():
    """A path of 10000 is unchanged; reading it as 1.0 would be a 10,000x
    error that still produces a plausible-looking chart."""
    body = TOOLS[TOOLS.index("function runStress("):]
    body = body[:body.index("\n  /* An area chart")]
    assert "/ 10000" in body
    assert "p.path[p.path.length - 1] / 10000 - 1" in body


def test_the_stress_panel_is_computed_without_a_round_trip():
    """Entering a holding and seeing the answer must not wait on a rerun."""
    for forbidden in ("request(", "setComponentValue"):
        body = TOOLS[TOOLS.index("function stressPanel("):]
        body = body[:body.index("/* ---- stress test")]
        assert forbidden not in body, (
            f"the stress panel calls {forbidden}; it is computed from the "
            f"payload already in the client")
