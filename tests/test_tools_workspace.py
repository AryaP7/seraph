# C12 — the Tools workspace is an interface, not a JSON prompt (FR43-FR49).
"""The redesign must not have changed what the tools compute.

The page asked people to paste a JSON array into a textarea, printed the
defensive playbook as `JSON.stringify` output, and rendered every tool as
one long document. All of that was presentation: the backend has always
taken a list of holdings. These tests hold the line that only the
presentation changed —

* the same four ops with the same argument shapes;
* the holdings table produces the list the textarea produced, and the
  textarea still exists for anyone who prefers it;
* an excluded model input cannot be stressed, and says why;
* no invented drawdown, price or sector reaches the screen;
* removing the module restores the original page exactly.
"""
import pathlib
import re

import pytest

from seraph.dashboard.redesign import tokens as T

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
TOOLS = (COMPONENT / "tools_ui.js").read_text(encoding="utf-8")
BRIDGE = (COMPONENT / "bridge.js").read_text(encoding="utf-8")
INDEX = (COMPONENT / "index.html").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# the backend is untouched
# --------------------------------------------------------------------------
#: op -> the element id whose click sends it. Unchanged by the redesign,
#: which is what lets both versions share one set of bindings.
OPS = {"portfolio": "portfolio-go", "shock": "shock-go",
       "policy": "policy-go", "action": "action-go"}


@pytest.mark.parametrize("op,control", sorted(OPS.items()))
def test_every_operation_still_has_its_control(op, control):
    assert f"bind('{control}','{op}'" in BRIDGE, (
        f"the {op} operation lost its binding")
    assert f'id="{control}"' in TOOLS, (
        f"the rebuilt page does not render the {control} control, so the "
        f"{op} operation became unreachable")


def test_the_shock_arguments_keep_their_shape():
    at = BRIDGE.index("bind('shock-go','shock'")
    args = BRIDGE[at:at + 220]
    for field in ("pillar:", "magnitude:", "horizon:"):
        assert field in args, f"the shock op lost {field}"


def test_the_holdings_payload_is_the_same_list_the_textarea_carried():
    at = TOOLS.index("function holdingsPayload()")
    body = TOOLS[at:TOOLS.index("\n  }", at)]
    assert "symbol:" in body and "value:" in body
    assert "sector" in body and "quantity" in body
    # Numbers must leave as numbers, not as the strings an input yields.
    assert "Number(r.value)" in body, (
        "market value must be sent as a number, as the JSON input was")


def test_the_json_input_is_kept_for_anyone_who_wants_it():
    assert 'id="holdings"' in TOOLS, "the advanced JSON input was removed"
    assert "Advanced import" in TOOLS
    assert 'id="tl-load-json"' in TOOLS, (
        "advanced import must load INTO the table, so there is one source "
        "of truth rather than two inputs that can disagree")


def test_the_portfolio_op_prefers_the_table_and_still_falls_back():
    at = BRIDGE.index("bind('portfolio-go','portfolio'")
    body = BRIDGE[at:at + 700]
    assert "SERAPH_TOOLS.holdings()" in body
    assert "JSON.parse(q('holdings').value)" in body, (
        "the original path must remain for when tools_ui.js is absent")


# --------------------------------------------------------------------------
# reversibility
# --------------------------------------------------------------------------
def test_the_original_page_survives_as_a_fallback():
    assert "function toolsLegacy()" in BRIDGE, (
        "the original implementation must remain reachable")
    at = BRIDGE.index("function tools(){")
    head = BRIDGE[at:at + 420]
    assert "window.SERAPH_TOOLS" in head and "return toolsLegacy();" in head
    assert "catch(e)" in head, (
        "a throw in the rebuilt page must fall through to the original, "
        "not take the console's TOOLS view down")


def test_the_module_is_loaded_before_the_bridge_uses_it():
    assert "tools_ui.js" in INDEX
    assert INDEX.index("tools_ui.js") < INDEX.index('src="bridge.js"')


# --------------------------------------------------------------------------
# honesty
# --------------------------------------------------------------------------
def test_an_excluded_model_input_cannot_be_stressed():
    """Silently returning an unchanged score would read as 'no effect'."""
    at = TOOLS.index("function stressTool(")
    body = TOOLS[at:TOOLS.index("function shockResult(", at)]
    assert "disabled" in body, (
        "an input that did not contribute must not be selectable")
    assert "not used for this observation" in body
    assert "stay excluded" in body, (
        "the page must say why an excluded input cannot move the score")


def test_availability_is_read_from_the_mask_not_assumed():
    at = TOOLS.index("function pillarAvailability(")
    body = TOOLS[at:TOOLS.index("function stressTool(", at)]
    assert "gauge.archived.mask" in body, (
        "availability must come from the run's own availability mask")
    assert "score_eligible" in body, "with the pillar's own flag as fallback"


def test_the_playbook_does_not_invent_an_expected_return():
    at = TOOLS.index("function playbookTool(")
    body = TOOLS[at:TOOLS.index("function policyTool(", at)]
    assert "Not established" in body
    assert "drawdownReductionPct" in body, (
        "the stored field must be read, not replaced")
    assert "no completed back-test" in body
    assert "Technical detail" in body, (
        "the raw record stays available behind a details element")


def test_the_simulated_score_is_labelled_as_hypothetical():
    at = TOOLS.index("function shockResult(")
    body = TOOLS[at:TOOLS.index("/* ---- playbook", at)]
    assert "hypothetical" in body.lower()
    assert "Observed score" in body and "Simulated score" in body, (
        "a before/after pair is what makes the hypothesis legible")


def test_symbol_and_sector_lookup_comes_from_the_exchange_list():
    """The one thing the editor fills in for the user, from NSE's own file."""
    assert "ref(data).symbols" in TOOLS
    from seraph.dashboard.redesign import workspace_payload as WP
    assert WP.NIFTY_CSV.name == "ind_nifty500list.csv"
    ref = WP._reference()
    if not ref.get("available"):
        pytest.skip(ref.get("reason", "the constituent list is absent"))
    assert len(ref["symbols"]) > 400
    assert ref["sectors"], "industries must come through for the sector list"
    sample = {r["symbol"]: r for r in ref["symbols"]}
    assert "RELIANCE" in sample
    assert sample["RELIANCE"]["sector"], "a listed symbol must carry a sector"


def test_an_unlisted_symbol_is_accepted_and_flagged_not_rejected():
    at = TOOLS.index("function holdingsSummary(")
    body = TOOLS[at:TOOLS.index("function slab(", at)]
    assert "unlisted" in body, (
        "a holding outside the NSE 500 must be counted and reported, not "
        "silently dropped or guessed at")


def test_no_default_browser_textarea_is_the_primary_input():
    """The textarea is the advanced path; the table is the page."""
    at = TOOLS.index("function portfolioTool(")
    body = TOOLS[at:TOOLS.index("/* ---- stress test", at)]
    table_at = body.index('<table class="tl-table">')
    adv_at = body.index("Advanced import")
    assert table_at < adv_at, (
        "the holdings table must come before the JSON input on the page")
