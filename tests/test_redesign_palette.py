# C12 — the redesigned console has ONE palette (FR39).
"""The component's CSS variables and `tokens.py` must agree.

There are two places a redesigned-view colour can be written: `tokens.py`,
which the Python instruments read, and the `--rd-*` custom properties in the
component's `index.html`, which its `.rd-*` rules read. They were allowed to
drift, and the result was visible: the globe carried the warm instrument
palette while the analytical views carried a navy/lavender one, so moving
between them crossed a seam. Syncing them once fixes today; this test is what
stops it happening again.

The duplication itself is deliberate — the component is static HTML served to
an iframe and cannot import Python — so the fix is a check, not a refactor.
"""
import pathlib
import re

from seraph.dashboard.redesign import news as news_screen
from seraph.dashboard.redesign import tokens as T

INDEX = pathlib.Path(T.__file__).parent / "console_component" / "index.html"

#: `--rd-*` custom property -> the token it must equal.
BOUND = {
    "rd-app": T.APP_BG,
    "rd-nav": T.NAV_BG,
    "rd-card": T.CARD_BG,
    "rd-s2": T.SURFACE_2,
    "rd-s3": T.SURFACE_3,
    "rd-border": T.BORDER,
    "rd-text": T.TEXT,
    "rd-dim": T.TEXT_DIM,
    "rd-faint": T.TEXT_FAINT,
    "rd-accent": T.ACCENT,
    "rd-selected": T.SELECTED,
    "rd-hawkes": T.PILLAR_COLOUR["hawkes"],
    "rd-rmt": T.PILLAR_COLOUR["rmt"],
    "rd-hamilton": T.PILLAR_COLOUR["hamilton"],
    "rd-radius-lg": T.RADIUS_LG,
    "rd-radius-md": T.RADIUS_MD,
    "rd-radius-sm": T.RADIUS_SM,
}


def _declared() -> dict:
    css = INDEX.read_text(encoding="utf-8")
    return {name: value.strip()
            for name, value in re.findall(r"--(rd-[a-z0-9-]+)\s*:\s*([^;]+);", css)}


def test_component_css_variables_match_the_tokens():
    declared = _declared()
    for name, expected in BOUND.items():
        assert name in declared, f"--{name} is not declared in index.html"
        assert declared[name].lower() == expected.lower(), (
            f"--{name} is {declared[name]} in index.html but {expected} in "
            f"tokens.py; the redesigned views and the instruments would draw "
            f"the same thing in two colours")


def test_no_stale_navy_palette_survives_in_the_component():
    """The specific values that produced the seam, named so they stay gone."""
    css = INDEX.read_text(encoding="utf-8").lower()
    for dead in ("#080d16", "#0d1725", "#a69be0", "#3d83ff", "#49c6e5",
                 "#293342", "#f1f4fa", "#1f2b3e"):
        assert dead not in css, f"{dead} is from the superseded navy palette"


def test_pillar_colours_stay_distinct_from_verdicts_and_news():
    """A pillar series must never share a colour with a verdict or with F2.

    `tokens.py` asserts this at import; repeating it here means a failure is
    reported as a test rather than as a collection error, and it extends the
    check to the news accents, which live in another module.
    """
    pillars = set(T.PILLAR_COLOUR.values())
    assert len(pillars) == len(T.PILLAR_COLOUR)
    assert not pillars & {T.ACCENT, T.SELECTED, *T.ALERT.values()}
    assert news_screen.NEWS_PRIMARY not in pillars
    assert news_screen.NEWS_SECONDARY not in pillars


def test_the_instrument_geometry_is_not_a_soft_dashboard():
    """Near-square corners and no drop shadow, matching the console panels."""
    for radius in (T.RADIUS_LG, T.RADIUS_MD, T.RADIUS_SM):
        assert int(re.sub(r"[^0-9]", "", radius)) <= 6, (
            f"{radius} rounds a panel far enough to read as a card rather "
            f"than an instrument")
    assert T.SHADOW == "none"
