# C12 — the added workspaces stay additive (FR39-FR42).
"""The architectural guarantee, enforced rather than asserted in a document.

The three added workspaces were built to one rule: **if every line of them
were deleted, the fourteen-view console would work exactly as it did
before.** That holds only while four things stay true, and each is a thing a
later edit could quietly break:

1. the workspace stylesheet cannot reach the console (every selector is
   namespaced);
2. the workspace modules never send an event or mutate the payload, so they
   cannot change what the console computes;
3. the console's single call into them is wrapped in a `try`, so a defect in
   a workspace cannot take the console's own render down;
4. the console's fourteen nav entries and its own files are untouched.

These are static checks over the shipped sources, which is the right shape
here: the behaviour was verified in a browser, and what a test can usefully
hold is the structure that keeps it true.
"""
import pathlib
import re

import pytest

from seraph.dashboard.redesign import tokens as T

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
WS = COMPONENT / "workspaces"
CSS = (WS / "ws.css").read_text(encoding="utf-8")
INDEX = (COMPONENT / "index.html").read_text(encoding="utf-8")
BRIDGE = (COMPONENT / "bridge.js").read_text(encoding="utf-8")
CORE = (WS / "ws_core.js").read_text(encoding="utf-8")
#: The three workspace modules. `ws_core.js` is the shell they register with
#: and is held to different rules, so it is not in this map.
MODULES = {p.name: p.read_text(encoding="utf-8")
           for p in sorted(WS.glob("ws_*.js")) if p.name != "ws_core.js"}

#: The three entry points the request names, and the module that serves each.
WORKSPACES = {"command": "ws_command.js", "lab": "ws_lab.js",
              "feed": "ws_feed.js"}


# --------------------------------------------------------------------------
# 1. the stylesheet cannot reach the console
# --------------------------------------------------------------------------
def _selectors(css: str):
    """Every selector in the file, with comments and at-rule bodies stripped."""
    body = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    for block in re.finditer(r"([^{}]+)\{", body):
        head = block.group(1).strip()
        if not head or head.startswith("@") or head.startswith("from")\
                or head.startswith("to") or re.match(r"^\d+%$", head):
            continue
        for sel in head.split(","):
            sel = sel.strip()
            if sel:
                yield sel


#: Roots a selector may legitimately start from. Everything else would be a
#: rule that applies to the console behind the overlay.
ALLOWED = ("#sw-", ".sw-", "html.sw-presenting")


def test_every_workspace_selector_is_namespaced():
    leaked = [s for s in _selectors(CSS)
              if not s.startswith(ALLOWED)]
    assert not leaked, (
        f"these selectors escape the workspace namespace and would restyle "
        f"the fourteen-view console: {leaked[:8]}")


def test_every_canvas_has_an_explicit_css_size():
    """A canvas is a REPLACED element, so `width:auto` resolves to its width
    attribute, not to its insets.

    Both paint loops set `canvas.width = clientWidth * devicePixelRatio`
    every frame. Without an explicit CSS size that is a feedback loop: each
    frame multiplies the element by the pixel ratio. The intelligence
    graph's canvas reached 22 million pixels across and went blank. The
    globe never did, because it had 100%/100% from the start.
    """
    for rule in ("sw-map-wrap canvas", "sw-graph canvas"):
        block = re.search(re.escape("." + rule) + r"\s*\{([^}]*)\}", CSS)
        assert block, f"no rule for .{rule}"
        body = block.group(1)
        assert re.search(r"\bwidth\s*:\s*100%", body), (
            f".{rule} must pin its CSS width, or the paint loop grows it "
            f"without bound")
        assert re.search(r"\bheight\s*:\s*100%", body), (
            f".{rule} must pin its CSS height for the same reason")


def test_both_paint_loops_size_their_canvas_through_the_clamped_helper():
    """One place decides how big a canvas may be."""
    for name in ("ws_command.js", "ws_feed.js"):
        src = MODULES[name]
        assert "U.fitCanvas(" in src, f"{name} sizes its canvas by hand"
        assert "canvas.width =" not in src, (
            f"{name} still assigns canvas.width directly")


def test_the_workspace_palette_is_taken_from_the_console_tokens():
    """One palette. The workspaces read the console's custom properties."""
    for prop in ("--rd-app", "--rd-accent", "--rd-border", "--rd-text"):
        assert prop in CSS, f"{prop} is not read; the workspaces would carry "\
            f"a second palette"
    # And the fallbacks beside them must be the tokens' own values, so a
    # component that fails to define a property still draws SERAPH's colours.
    assert T.ACCENT.lower() in CSS.lower()
    assert T.APP_BG.lower() in CSS.lower()


# --------------------------------------------------------------------------
# 2. the modules are read-only on the payload
# --------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(MODULES))
def test_a_workspace_never_sends_an_event_or_sets_a_component_value(name):
    """Read-only, structurally. A workspace that could post a value back
    could change what the console computes on the next rerun."""
    src = MODULES[name]
    for forbidden in ("setComponentValue", "send(", "request("):
        assert forbidden not in src, (
            f"{name} contains {forbidden!r}: the added workspaces consume the "
            f"payload and must not drive the console's backend")


@pytest.mark.parametrize("name", sorted(MODULES))
def test_a_workspace_never_assigns_into_the_payload(name):
    """`ws.lab = ...` would mutate the object the console is still holding."""
    src = MODULES[name]
    bad = re.findall(r"\b(?:ws|data|payload)\.[A-Za-z_]+\s*=(?!=)", src)
    assert not bad, f"{name} writes into the payload: {bad[:5]}"


def test_each_workspace_registers_itself_under_its_own_id():
    for ws_id, module in WORKSPACES.items():
        assert module in MODULES, f"{module} is missing"
        assert f'id: "{ws_id}"' in MODULES[module], (
            f"{module} does not register as {ws_id!r}, so its entry button "
            f"would report the module as unavailable")


def test_a_module_that_fails_to_load_cannot_break_the_console():
    """Each workspace is a self-contained IIFE that bails without the shell.

    `ws_core.js` is excluded because it *defines* the shell; it is held to
    the separate rule below.
    """
    for name, src in MODULES.items():
        assert "if (!window.SERAPH_WS) return;" in src, (
            f"{name} must stand down when the shell is absent")
        assert src.lstrip().startswith("/*") or src.lstrip().startswith("("), (
            f"{name} must not leak symbols into the component's scope")


def test_the_shell_renders_a_failure_rather_than_propagating_one():
    """A workspace that throws paints its own error and stops there."""
    at = CORE.index("def.render(body, ws,".replace("def.", "def.")) \
        if "def.render(body, ws," in CORE else CORE.index("def.render(")
    window = CORE[max(0, at - 400):at + 700]
    assert "try {" in window and "catch (err)" in window, (
        "the shell must render each workspace inside a try")
    assert "sw-fail" in window, (
        "a thrown workspace must paint a visible failure, not a blank pane")


# --------------------------------------------------------------------------
# 3. the console's one call is guarded
# --------------------------------------------------------------------------
def test_the_console_hands_over_the_payload_inside_a_try():
    at = BRIDGE.find("SERAPH_WS.data(data)")
    assert at > 0, "the console no longer hands the payload to the workspaces"
    window = BRIDGE[max(0, at - 240):at + 240]
    assert "try{" in window and "catch" in window, (
        "the hand-off must be guarded; an unguarded throw here would land in "
        "the console's own render handler, after the fourteen views have "
        "just been built")


def test_the_console_only_reads_from_the_workspaces():
    """The console may ask the workspaces what they are showing and hand
    them the payload. It must not drive them."""
    calls = set(re.findall(r"SERAPH_WS\.(\w+)\(", BRIDGE))
    assert calls <= {"data", "isOpen"}, (
        f"the console calls {sorted(calls - {'data', 'isOpen'})} on the "
        f"workspaces; only handing over the payload and asking what is open "
        f"are allowed")
    assert "data" in calls and "isOpen" in calls


def _poll_body() -> str:
    """The 30-second news poll's body.

    Anchored on its own `setInterval`, not on the first occurrence of
    `request('news_project'` — `ensureNews()` contains that string too and
    is defined earlier in the file, so searching for it found the wrong
    function the moment the lifecycle work landed.
    """
    at = BRIDGE.index("window.setInterval(()=>{")
    end = BRIDGE.index("},30000)", at)
    return BRIDGE[at:end]


def test_the_news_poll_only_runs_on_a_visible_news_surface():
    """A rerun re-renders the component. Doing that for a branch nothing on
    screen is showing — or behind an open workspace overlay — is work the
    user pays for and cannot see. The poll is scoped, not removed."""
    body = _poll_body()
    assert "demoAt>=0" in body, "the guided demo's own guard must survive"
    assert "SERAPH_WS.isOpen()" in body, (
        "an open workspace must stand the poll down")
    assert "active==='feed'" in body, (
        "the poll must be scoped to the surface that displays the branch")
    assert "request('news_project'" in body, "the poll itself must remain"
    assert "},30000)" in BRIDGE, "the 30-second cadence must remain"


# --------------------------------------------------------------------------
# 4. the console itself is untouched
# --------------------------------------------------------------------------
#: The fourteen views, in the order the console's nav declares them.
CONSOLE_VIEWS = ["current", "map", "overview", "console", "feed", "pillars",
                 "exposure", "forecasts", "warning", "workspace", "evaluation",
                 "health", "tools", "method"]


def test_the_fourteen_console_views_are_intact():
    nav = re.search(r"<nav>(.*?)</nav>", INDEX, re.S)
    assert nav, "the console nav is gone"
    found = re.findall(r'data-view="([a-z]+)"', nav.group(1))
    assert found == CONSOLE_VIEWS, (
        f"the console's own navigation changed: {found}")


def test_the_entry_points_are_a_strip_of_their_own():
    """Not three more entries crowded into a fourteen-entry nav."""
    nav = re.search(r"<nav>(.*?)</nav>", INDEX, re.S).group(1)
    for ws_id in WORKSPACES:
        assert f'data-ws="{ws_id}"' not in nav, (
            "a workspace entry was put inside the console nav")
    bar = re.search(r'<div id="sw-entries">(.*?)</div>', INDEX, re.S)
    assert bar, "the workspace entry bar is missing"
    #  was retired as an entry when its globe became RISK MAP's
    # SOURCES mode: two globes behind two buttons was the duplication the
    # navigation audit found. The module still registers, so the workspace
    # is still reachable; what went is the second button.
    for ws_id in ("lab", "feed"):
        assert f'data-ws="{ws_id}"' in bar.group(1)
    assert 'data-ws="command"' not in bar.group(1), (
        "the command entry is back; RISK MAP already carries that globe")
    assert 'data-mode="sources"' in INDEX, (
        "the acquisition globe must be reachable as a RISK MAP mode")


def test_the_modules_load_after_the_console_is_bound():
    """Order matters: the shell must exist before a module registers, and
    the console must be bound before either runs."""
    order = [INDEX.index(f'workspaces/{n}') for n in
             ("ws_core.js", "ws_command.js", "ws_lab.js", "ws_feed.js")]
    assert order == sorted(order), "ws_core.js must load first"
    assert INDEX.index("bridge.js") < order[0], (
        "the workspace modules must load after bridge.js")


#: A coordinate ring, as the console's embedded polygons are written:
#: `[[33.9,-0.95],[37.7,-3.1],...`. The word "coordinates" is a UI label
#: and means nothing here, so the shape of the data is what is checked.
_RING = re.compile(r"\[\[\s*-?\d+\.\d+\s*,\s*-?\d+\.\d+\s*\]")


def test_the_geography_is_shared_rather_than_duplicated():
    """One set of polygons. A second copy would be 113 KB that can drift."""
    assert "window.SERAPH_GEO=DATA" in INDEX, (
        "the console no longer publishes its outlines")
    assert "SERAPH_GEO" in MODULES["ws_command.js"], (
        "the command centre must read the console's polygons, not its own")
    for name, src in MODULES.items():
        assert not _RING.search(src), (
            f"{name} appears to embed its own coordinate rings")


def test_classic_is_not_referenced_by_any_of_this():
    """Classic is the unchanged fallback and nothing here may reach it."""
    for name, src in MODULES.items():
        assert "prototype_app" not in src, name
    from seraph.dashboard.redesign import workspace_payload as wp_module
    source = pathlib.Path(wp_module.__file__).read_text(encoding="utf-8")
    assert "prototype_app" not in source
    # The adapter opens every store read-only, by URI.
    assert "mode=ro" in source
    assert "sqlite3.connect(f\"file:" in source


def test_the_adapter_is_imported_from_exactly_one_place():
    """One guarded call site in the host, and no other importer."""
    app = (pathlib.Path(T.__file__).parent / "app.py").read_text(
        encoding="utf-8")
    imports = re.findall(r"^\s*from .* import workspace_payload\b"
                         r"|^\s*import .*workspace_payload\b",
                         app, re.M)
    assert len(imports) == 1, (
        f"the adapter should be imported exactly once, inside the cached "
        f"helper; found {imports}")
    assert "payload[\"workspaces\"]" in app
    body = app[app.index("payload[\"workspaces\"] = _workspaces"):]
    assert "except Exception" in body[:900], (
        "the one call site must be guarded, so an adapter failure costs the "
        "three buttons and not the console")
