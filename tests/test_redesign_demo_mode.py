# C12 — the guided demo walks the real console (FR39-FR42).
"""The demo must not become a second rendering path.

Its whole value in front of an audience is that it is the ordinary console
being driven: same `show()`, same payload, same publication gate. If it ever
grew its own renderer, or substituted data, a demo would stop being evidence
of anything. These are static checks over the component source — the
behaviour itself was verified in a browser — and they exist to catch the
control being deleted or the driver quietly acquiring a data path of its own.
"""
import pathlib
import re

from seraph.dashboard.redesign import tokens as T

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
BRIDGE = (COMPONENT / "bridge.js").read_text(encoding="utf-8")
INDEX = (COMPONENT / "index.html").read_text(encoding="utf-8")

#: Every view the guided sequence visits must be a real nav destination.
SEQUENCE = re.findall(r"\['([a-z]+)',\s*\d+,\s*'", BRIDGE)


def _nav_views() -> set:
    return set(re.findall(r'data-view="([a-z]+)"', INDEX))


def test_the_demo_control_exists():
    assert 'id="demo-btn"' in INDEX, "the DEMO control is gone from the header"
    assert "function demoStart()" in BRIDGE
    assert "function demoStop()" in BRIDGE


def test_the_sequence_is_not_empty_and_visits_real_views():
    assert len(SEQUENCE) >= 5, f"a {len(SEQUENCE)}-step demo is not a walkthrough"
    unknown = set(SEQUENCE) - _nav_views()
    assert not unknown, (
        f"the demo visits {sorted(unknown)}, which no nav entry can reach; a "
        f"demo must only show states a visitor could reach themselves")


def test_the_demo_drives_the_same_renderer_as_the_nav():
    """It calls `show()`. It does not own a renderer or touch the payload."""
    driver = BRIDGE[BRIDGE.index("function demoShow()"):]
    driver = driver[:driver.index("function demoStart()")]
    assert "show(view)" in driver, "the demo must drive the nav's own show()"
    for forbidden in ("data=", "request(", "fetch(", "innerHTML=card"):
        assert forbidden not in driver, (
            f"the demo driver contains {forbidden!r}: it must not fetch, "
            f"mutate the payload or render anything of its own")


def test_stopping_is_always_available():
    """Escape, and the control itself. A demo you cannot stop is a trap."""
    assert "e.key==='Escape'" in BRIDGE
    assert "demoStop()" in BRIDGE
    # Clicking any nav entry also stops it, so the operator can simply take over.
    # The binding gained a guard that hides folded views, so it is no
    # longer a single-expression handler. What this test holds is that the
    # handler a visible nav entry gets still stops the demo.
    handler = re.search(r"a\.onclick=e=>\{([^}]*)\}", BRIDGE)
    assert handler, "nav click handler not found"
    assert "demoStop()" in handler.group(1), (
        "clicking the nav during a demo must hand control back")
    assert "show(a.dataset.view)" in handler.group(1)


def test_the_news_poll_is_paused_while_demoing():
    """A rerun dims the page for seconds; on a projector that reads as a fault.

    Anchored on the poll's own `setInterval`. It used to search backwards
    from the first `request('news_project'` in the file, which stopped
    being the poll once an on-demand `ensureNews()` was added above it.
    """
    at = BRIDGE.index("window.setInterval(()=>{")
    body = BRIDGE[at:BRIDGE.index("},30000)", at)]
    assert "request('news_project'" in body, "anchored on the wrong function"
    assert "demoAt>=0" in body, (
        "the 30s news poll must stand down while the guided demo runs")
    assert "},30000)" in BRIDGE, (
        "the poll itself must survive; it is paused during a demo, not removed")
