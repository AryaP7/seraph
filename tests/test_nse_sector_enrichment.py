"""NSE industry enrichment, and the three-state exposure verdict.

Two things are under test, and the second is the one that matters for honesty:

1. `nse_sectors` fills a blank sector from NSE's published constituent list,
   never overwrites a declared one, and never guesses a symbol it does not
   know.
2. `exposure_state` refuses to hand a renderer a number when the number is not
   a measurement — the guard that stops `exposedPct: 0.0` reading as "nothing
   is exposed" when it means "nothing was looked at".
"""
from __future__ import annotations

import pytest

from seraph.decision_support.portfolio import portfolio_overlay
from seraph.decision_support.portfolio_quality import (
    EXPOSURE_STATES, detector_coverage, exposure_state)
from seraph.ingestion.nse_sectors import (
    BLANK_SECTORS, MIN_PLAUSIBLE_ROWS, SectorSourceUnavailable, classify,
    industry_map, parse_constituents)

# A constituent CSV in NSE's real layout, padded to clear the plausibility
# floor so the parser is exercised rather than the truncation guard.
HEADER = "Company Name,Industry,Symbol,Series,ISIN Code\n"
REAL_ROWS = (
    "Tata Steel Ltd.,Metals & Mining,TATASTEEL,EQ,INE081A01020\n"
    "Sun Pharmaceutical Industries Ltd.,Healthcare,SUNPHARMA,EQ,INE044A01036\n"
    "HDFC Bank Ltd.,Financial Services,HDFCBANK,EQ,INE040A01034\n"
    "Larsen & Toubro Ltd.,Construction,LT,EQ,INE018A01030\n"
)


def _padded(rows: str = REAL_ROWS, *, count: int = MIN_PLAUSIBLE_ROWS + 10) -> str:
    filler = "".join(
        f"Filler {i} Ltd.,Diversified,FILL{i},EQ,INE000X{i:05d}\n"
        for i in range(count))
    return HEADER + rows + filler


# --------------------------------------------------------------------------
# parsing
# --------------------------------------------------------------------------
def test_parses_nse_layout():
    got = parse_constituents(_padded())
    assert got["TATASTEEL"] == "Metals & Mining"
    assert got["SUNPHARMA"] == "Healthcare"
    assert got["LT"] == "Construction"


def test_missing_industry_column_is_refused_not_guessed():
    text = "Company Name,Symbol,Series\n" + "".join(
        f"F {i},F{i},EQ\n" for i in range(MIN_PLAUSIBLE_ROWS + 10))
    with pytest.raises(SectorSourceUnavailable) as exc:
        parse_constituents(text)
    assert "Industry" in str(exc.value)


def test_truncated_file_is_refused():
    # A short file parses cleanly and would classify almost nothing. Refusing
    # it is the point: silence is better than a mostly-empty mapping that
    # looks like a portfolio of unlisted names.
    with pytest.raises(SectorSourceUnavailable) as exc:
        parse_constituents(HEADER + REAL_ROWS)
    assert "truncated" in str(exc.value)


def test_symbols_are_upper_cased_and_blank_rows_dropped():
    text = (HEADER + "X Ltd.,Healthcare,sunpharma,EQ,INE1\n"
            "Y Ltd.,,NOIND,EQ,INE2\n" + "".join(
                f"F {i},Diversified,FILL{i},EQ,INE{i:05d}\n"
                for i in range(MIN_PLAUSIBLE_ROWS + 10)))
    got = parse_constituents(text)
    assert got["SUNPHARMA"] == "Healthcare"
    assert "NOIND" not in got          # no industry => not a classification


# --------------------------------------------------------------------------
# classify
# --------------------------------------------------------------------------
INDUSTRIES = {"TATASTEEL": "Metals & Mining", "SUNPHARMA": "Healthcare",
              "LT": "Construction"}


def test_blank_sector_is_filled():
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="")]
    got = classify(rows, industries=INDUSTRIES)
    assert got["rows"][0]["sector"] == "Metals & Mining"
    assert got["enriched"] == [dict(symbol="TATASTEEL", sector="Metals & Mining")]


@pytest.mark.parametrize("sentinel", sorted(BLANK_SECTORS))
def test_every_absence_marker_counts_as_blank(sentinel):
    # `to_holding()` substitutes "unclassified" for a missing sector, so a
    # holding that has been through it arrives carrying the word. Treating
    # that as a declared sector would enrich nothing and report everything as
    # a conflict.
    rows = [dict(symbol="TATASTEEL", value=100.0, sector=sentinel)]
    got = classify(rows, industries=INDUSTRIES)
    assert got["rows"][0]["sector"] == "Metals & Mining"
    assert not got["conflicts"]


def test_declared_sector_is_never_overwritten():
    rows = [dict(symbol="LT", value=100.0, sector="CAPITAL GOODS")]
    got = classify(rows, industries=INDUSTRIES)
    assert got["rows"][0]["sector"] == "CAPITAL GOODS"   # as imported
    assert got["enriched"] == []
    assert got["conflicts"] == [
        dict(symbol="LT", declared="CAPITAL GOODS", nse="Construction")]


def test_agreement_is_not_a_conflict():
    rows = [dict(symbol="LT", value=100.0, sector="construction")]
    got = classify(rows, industries=INDUSTRIES)
    assert got["conflicts"] == []


def test_unknown_symbol_is_reported_not_guessed():
    rows = [dict(symbol="NOTLISTED", value=100.0, sector="")]
    got = classify(rows, industries=INDUSTRIES)
    assert got["rows"][0]["sector"] == ""        # still blank
    assert got["unmatched"] == ["NOTLISTED"]
    assert got["enriched"] == []


def test_input_rows_are_not_mutated():
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="")]
    classify(rows, industries=INDUSTRIES)
    assert rows[0]["sector"] == ""


def test_unavailable_source_leaves_rows_alone_and_says_why(tmp_path):
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="")]
    got = classify(rows, cache_dir=tmp_path, allow_network=False)
    assert got["available"] is False
    assert got["rows"][0]["sector"] == ""
    assert got["detail"]                       # a reason, not a silent empty


def test_cache_only_load_does_not_invent_a_mapping(tmp_path):
    loaded = industry_map(cache_dir=tmp_path, allow_network=False)
    assert loaded["available"] is False
    assert loaded["industries"] == {}
    assert loaded["count"] == 0
    assert "unclassified" in loaded["detail"]


def test_warm_cache_is_read_without_network(tmp_path):
    (tmp_path / "ind_nifty500list.csv").write_text(_padded(), encoding="utf-8")
    loaded = industry_map(cache_dir=tmp_path, allow_network=False)
    assert loaded["available"] is True
    assert loaded["industries"]["TATASTEEL"] == "Metals & Mining"


# --------------------------------------------------------------------------
# enrichment actually changes the FR43 breakdown
# --------------------------------------------------------------------------
def test_enrichment_splits_the_single_unclassified_bucket():
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="unclassified"),
            dict(symbol="SUNPHARMA", value=300.0, sector="unclassified")]

    before = portfolio_overlay(rows, {})
    assert [s["sectorId"] for s in before.value["bySector"]] == ["unclassified"]

    after = portfolio_overlay(classify(rows, industries=INDUSTRIES)["rows"], {})
    got = {s["sectorId"]: s["pct"] for s in after.value["bySector"]}
    assert got == pytest.approx({"Healthcare": 75.0, "Metals & Mining": 25.0})


# --------------------------------------------------------------------------
# the three-state exposure verdict
# --------------------------------------------------------------------------
def test_no_coverage_refuses_to_offer_a_number():
    # The guard. exposedPct is 0.0 and uncovered is 100% — the detector said
    # nothing about this book. A view that renders `display` cannot print 0%.
    state = exposure_state({"exposedPct": 0.0, "uncoveredPct": 100.0,
                            "coveredPct": 0.0})
    assert state["state"] == "no_coverage"
    assert state["display"] is None
    assert state["measurable"] is False
    assert "not an exposure of zero" in state["headline"]
    assert state["exposedPct_raw"] == 0.0        # the raw figure is still there


def test_measured_zero_is_offered_as_a_number():
    # Genuinely checked and clear. This 0.0 IS a measurement and must show.
    state = exposure_state({"exposedPct": 0.0, "uncoveredPct": 0.0,
                            "coveredPct": 100.0})
    assert state["state"] == "measured"
    assert state["display"] == 0.0
    assert state["measurable"] is True


def test_partial_coverage_reports_both_shares():
    state = exposure_state({"exposedPct": 10.0, "uncoveredPct": 60.0,
                            "coveredPct": 40.0})
    assert state["state"] == "partial"
    assert state["display"] == 10.0
    assert "40.0%" in state["headline"] and "60.0%" in state["headline"]


def test_state_is_always_one_of_the_declared_three():
    for uncovered in (0.0, 0.5, 50.0, 99.5, 100.0):
        state = exposure_state({"exposedPct": 1.0, "uncoveredPct": uncovered,
                                "coveredPct": 100.0 - uncovered})
        assert state["state"] in EXPOSURE_STATES


def test_uncovered_is_derived_when_absent():
    state = exposure_state({"exposedPct": 0.0, "coveredPct": 0.0})
    assert state["state"] == "no_coverage"


# --------------------------------------------------------------------------
# detector coverage is diagnostic only
# --------------------------------------------------------------------------
def test_detector_coverage_uses_basket_membership():
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="Metals & Mining"),
            dict(symbol="HDFCBANK", value=900.0, sector="Financial Services")]
    cov = detector_coverage(rows)
    assert cov["available"] is True
    assert [r["symbol"] for r in cov["within"]] == ["TATASTEEL"]
    assert cov["within"][0]["detector"] == "steel"
    assert cov["outside"] == ["HDFCBANK"]
    assert cov["withinPct"] == pytest.approx(10.0)
    assert cov["outsidePct"] == pytest.approx(90.0)


def test_detector_coverage_never_claims_to_be_applied():
    # The flag path still matches on sector name. If this ever flips, the
    # methodological change in docs/FR14-PORTFOLIO-TAXONOMY.md §4 has been
    # made and this test should be the thing that notices.
    cov = detector_coverage([dict(symbol="TATASTEEL", value=1.0, sector="x")])
    assert cov["applied"] is False
    assert "confirmation" in cov["caveat"]


def test_detector_coverage_does_not_size_an_unvalued_holding():
    rows = [dict(symbol="TATASTEEL", value=None, sector="Metals & Mining"),
            dict(symbol="SUNPHARMA", value=50.0, sector="Healthcare")]
    cov = detector_coverage(rows)
    assert cov["unvalued"] == ["TATASTEEL"]
    # Sized shares are of the value that could be sized, so the one priced
    # holding is 100% of it — not 50% of a book half of which has no value.
    assert cov["withinPct"] == pytest.approx(100.0)


def test_exposure_state_carries_the_symbol_level_reading():
    rows = [dict(symbol="TATASTEEL", value=100.0, sector="Metals & Mining"),
            dict(symbol="HDFCBANK", value=900.0, sector="Financial Services")]
    cov = detector_coverage(rows)
    state = exposure_state({"exposedPct": 0.0, "uncoveredPct": 100.0}, cov)
    assert state["within_detector_symbols"] == ["TATASTEEL"]
    assert state["outside_detector_count"] == 1


# --------------------------------------------------------------------------
# the import controls must carry the selected portfolio
# --------------------------------------------------------------------------
def test_import_buttons_send_the_selected_portfolio_id():
    """Regression: Preview and Save omitted `portfolio_id` and were refused.

    The backend derives a portfolio for *rendering*, but `dispatch` reads the
    event, so a control that does not send one is refused with "portfolio_id
    is required" however a portfolio is selected on screen. Every existing
    test passed the id explicitly and so could not see this — only clicking
    the real button did.
    """
    from seraph.dashboard.redesign.component_workspace import _portfolios

    html = _portfolios(dict(
        portfolios=[dict(portfolio_id="pf_abc123", name="Book")],
        portfolio_id="pf_abc123", now_ist="2026-10-26T11:00:00+05:30"))

    for op in ("ws_preview", "ws_commit"):
        button = [b for b in html.split("<button") if f'data-rd-op="{op}"' in b]
        assert button, f"no {op} control rendered"
        assert 'data-rd-const-portfolio_id="pf_abc123"' in button[0], (
            f"{op} does not send the selected portfolio_id and will be refused")
