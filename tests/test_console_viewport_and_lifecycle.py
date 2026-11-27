# C12 — the console fits a laptop and loads lazily (FR39-FR42).
"""Regressions for the second-pass defects, each pinned to its cause.

These are the specific things that were wrong, stated so they cannot come
back quietly:

* the shell was a four-row grid with nine children, so `main` and the view
  sections landed in implicit auto-rows, grew to content and were clipped by
  `overflow:hidden` with no way to scroll to them;
* the frame height was hardcoded at 1050px, which is 282px taller than a
  1366x768 laptop's whole browser window;
* a `min-height:980px` floor on the shell guaranteed overflow on every
  laptop before a single panel was drawn;
* the status banner ran to three wrapped lines on every page;
* the intelligence graph clamped displacement but not velocity, so nodes
  drifted off-canvas and the view went blank;
* the news channel was built eagerly inside `st.spinner`, blocking the whole
  application for ~26s on first load and on every unrelated workspace;
* the market tape was a hardcoded array of invented prices.

They are static checks over the shipped sources. The behaviour itself was
measured in a browser at 1366x768; what a test can hold is the structure
that keeps it true.
"""
import pathlib
import re

from seraph.dashboard.redesign import tokens as T

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
INDEX = (COMPONENT / "index.html").read_text(encoding="utf-8")
BRIDGE = (COMPONENT / "bridge.js").read_text(encoding="utf-8")
FORMAT = (COMPONENT / "format.js").read_text(encoding="utf-8")
APP = (COMPONENT.parent / "app.py").read_text(encoding="utf-8")
FEED = (COMPONENT / "workspaces" / "ws_feed.js").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# viewport
# --------------------------------------------------------------------------
def test_the_shell_is_a_column_not_a_four_row_grid():
    """Nine children into four explicit rows left five sizing to content."""
    rule = re.search(r"#shell\{([^}]*)\}", INDEX)
    assert rule, "the shell rule is gone"
    body = rule.group(1)
    assert "display:flex" in body and "flex-direction:column" in body, (
        "the shell must be a column; a fixed row template silently drops "
        "later children into implicit auto rows")
    assert "grid-template-rows" not in body


def test_no_rule_reimposes_a_fixed_height_floor_on_the_shell():
    """`min-height:980px` is taller than a 1366x768 browser's content area."""
    for rule in re.findall(r"#shell\{([^}]*)\}", INDEX):
        found = re.search(r"min-height:\s*(\d+)px", rule)
        assert not found, (
            f"#shell carries min-height:{found.group(1)}px, which forces "
            f"overflow on any viewport shorter than that")
    for rule in re.findall(r"(?<![\w-])main\{([^}]*)\}", INDEX):
        found = re.search(r"min-height:\s*(\d+)px", rule)
        assert not found, (
            f"main carries min-height:{found.group(1)}px; it must be able "
            f"to shrink and scroll")


def test_the_content_region_can_actually_scroll():
    """`min-height:0` is what lets a flex child scroll instead of growing."""
    rule = re.search(r"#shell>main,#shell>\.vw\{([^}]*)\}", INDEX)
    assert rule, "the content region has no sizing rule"
    assert "min-height:0" in rule.group(1)
    assert re.search(r"\.vw\{[^}]*overflow-y:auto", INDEX), (
        "a view that cannot scroll clips everything past the fold")


def test_the_frame_height_tracks_the_browser_viewport():
    """1050px was a constant. A laptop viewport is not."""
    assert "setFrameHeight',{height:1050}" not in BRIDGE, (
        "the hardcoded frame height is back")
    assert "function viewportHeight()" in BRIDGE
    assert "window.parent" in BRIDGE and "innerHeight" in BRIDGE
    # Sent only when it changed, or setting it would retrigger the resize
    # handler that set it.
    assert "if(h===lastFrameH)return;" in BRIDGE
    for call in re.findall(r"setFrameHeight',\{height:([^}]*)\}", BRIDGE):
        assert call.strip() == "h", (
            f"frame height sent as {call!r}; it must come from sizeFrame()")


# --------------------------------------------------------------------------
# the status strip
# --------------------------------------------------------------------------
def test_the_status_banner_is_a_single_line_strip():
    rule = re.search(r"#preview-banner\.status-strip\{([^}]*)\}", INDEX)
    assert rule, "the compact status strip is gone"
    body = rule.group(1)
    height = re.search(r"height:\s*(\d+)px", body)
    assert height and int(height.group(1)) <= 40, (
        "the status strip must stay compact; it is on every page")
    assert "white-space:nowrap" in body


def test_the_status_strip_is_not_pinned_over_the_content():
    """It sits in the flow. Nothing may fix it over the viewport."""
    for rule in re.findall(r"#preview-banner[^{]*\{([^}]*)\}", INDEX):
        assert "position:fixed" not in rule
        assert "position:sticky" not in rule
    for rule in re.findall(r"#status-panel[^{]*\{([^}]*)\}", INDEX):
        assert "position:fixed" not in rule
        assert "position:sticky" not in rule


def test_the_detail_is_moved_behind_a_control_not_deleted():
    """Every fact the banner carried is still reachable in one click."""
    assert "function statusDetailRows()" in BRIDGE
    for field in ("Observation timestamp", "Data feed", "Run reference",
                  "Market", "Role"):
        assert field in BRIDGE, f"{field} was dropped rather than moved"
    assert "System details" in BRIDGE


# --------------------------------------------------------------------------
# the vocabulary
# --------------------------------------------------------------------------
def test_structured_values_do_not_render_as_raw_json_by_default():
    assert "const json=x=>{const f=F();return f?f.details(x):jsonRaw(x);};" \
        in BRIDGE, "json() must render a definition list, not a <pre>"
    assert "const jsonRaw=" in BRIDGE, (
        "the raw form must remain available for technical-detail panels")


def test_every_key_and_value_passes_through_the_vocabulary():
    at = BRIDGE.index("const kv=(k,v)=>")
    kv = BRIDGE[at:BRIDGE.index("const card=", at)]
    assert "f.label(k)" in kv, "field names bypass the vocabulary"
    assert "f.value(v,k)" in kv, "values bypass the vocabulary"


def test_the_vocabulary_covers_the_terms_that_were_on_screen():
    for raw in ("warmup_incomplete", "not_known_at_cutoff", "power_station",
                "input_dependency", "industrial_materials", "not_production",
                "not_a_session"):
        assert raw in FORMAT, f"{raw} has no plain-language form"


def test_the_vocabulary_leaves_prose_alone():
    """A conservative machine-token test; a false positive mangles a
    sentence somebody wrote deliberately."""
    assert "function looksMachine(s)" in FORMAT
    body = FORMAT[FORMAT.index("function looksMachine(s)"):]
    body = body[:body.index("\n  }") + 4]
    assert 'indexOf(" ") >= 0' in body, (
        "a string containing spaces is prose and must pass through")


# --------------------------------------------------------------------------
# the intelligence graph
# --------------------------------------------------------------------------
def test_the_graph_clamps_velocity_not_only_displacement():
    """Unclamped velocity is what sent the graph off-canvas and white."""
    assert "V_MAX" in FEED and "BOUND" in FEED and "MIN_D" in FEED
    assert "n.vx = U.clamp(n.vx, -V_MAX, V_MAX);" in FEED
    assert "n.x = U.clamp(n.x + n.vx, -BOUND, BOUND);" in FEED


def test_the_graph_does_not_depend_on_requestanimationframe():
    """rAF was measured firing zero times inside the component's iframe."""
    assert "function settleNow()" in FEED
    # Calls, not the word: the module explains in comments why it does not
    # use rAF, and those sentences are the reason it stays correct.
    code = re.sub(r"/\*.*?\*/", "", FEED, flags=re.S)
    assert "requestAnimationFrame(" not in code, (
        "the graph must settle synchronously; an animation loop that never "
        "ticks leaves a correctly-sized, entirely blank canvas")


def test_the_graph_has_a_reset_view_control_and_releases_its_observer():
    assert 'id="sw-greset"' in FEED
    assert "function fitToView()" in FEED
    assert "GRAPH.cleanup" in FEED, (
        "the resize observer must be released when the graph is left")


# --------------------------------------------------------------------------
# news lifecycle
# --------------------------------------------------------------------------
def test_the_news_channel_is_not_built_eagerly():
    """It was built on first render inside a page-blocking spinner."""
    assert 'status="not_built"' in APP
    build = APP[APP.index("refresh_news = s.pop"):]
    build = build[:build.index("selection = dict(")]
    assert "st.spinner" not in build, (
        "a page-level spinner dims the whole application for a branch that "
        "only the news surfaces display")
    assert "elif refresh_news:" in build, (
        "the branch must be built only when something asked for it")


def test_only_a_news_surface_asks_for_the_build():
    assert "function ensureNews()" in BRIDGE
    assert "window.SERAPH_NEWS_ENSURE=ensureNews;" in BRIDGE
    assert "if(view==='feed'){ensureNews();" in BRIDGE
    assert "SERAPH_NEWS_ENSURE" in FEED, (
        "the Intelligence Feed workspace is the other news surface")


# --------------------------------------------------------------------------
# the market tape
# --------------------------------------------------------------------------
def test_the_market_tape_is_not_a_hardcoded_array():
    assert "function renderTape()" in BRIDGE
    assert "data.workspaces.tape" in BRIDGE
    # The invented quotes that used to be shown on every page, checked
    # against code rather than prose: the comment that records what was
    # removed necessarily names them.
    code = re.sub(r"/\*.*?\*/|<!--.*?-->", "", INDEX + BRIDGE, flags=re.S)
    for invented in ("24,812.30", "52,406.85", "38,902.60", "1,019 desks"):
        assert invented not in code, (
            f"{invented} is a fabricated market value and is still in the "
            f"shipped source")
    assert re.search(r"var TICKER\s*=\s*\[\s*\]", INDEX), (
        "the hardcoded ticker array must stay empty")


def test_an_unbuilt_tape_says_so_rather_than_falling_back():
    tape = BRIDGE[BRIDGE.index("function renderTape()"):]
    tape = tape[:tape.index("\n}")]
    assert "Market tape unavailable" in tape, (
        "a missing tape must be reported, never replaced with invented "
        "prices")
