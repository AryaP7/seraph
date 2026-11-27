# C12 — Redesigned console: design tokens (FR39).
"""The one place a colour or a radius is named.

Pure data, no Streamlit import, so the instruments and the tests can read the
palette without starting an app.

**Pillar colour is a contract, not decoration.** `PILLAR_COLOUR` is keyed by
`PILLAR_ORDER` and every surface in this package — dial legend, pillar cards,
breakdown tracks, chart series, timeline — reads it from here. A pillar that
renders lavender in one panel and amber in another is a reading error waiting
to happen, so there is exactly one table.
"""
from seraph.shared_types import PILLAR_ORDER

# --- surfaces -------------------------------------------------------------
# One palette, shared with the console component's `:root` (index.html). The
# redesigned screens used to carry their own navy/lavender scheme, so moving
# between the globe and any analytical view crossed a visible seam. These are
# the console's own values: a warm, desaturated instrument palette on near
# black, not a dashboard theme.
APP_BG = "#030304"           # near black — the page, as --bg
NAV_BG = "#0A0A0B"           # the top bar, as --panel
CARD_BG = "#0A0A0B"          # analytical cards sit flush with the chrome
SURFACE_2 = "#121213"        # secondary surfaces inside a card
SURFACE_3 = "#0F0F10"        # one step up from CARD_BG for nested tracks
BORDER = "#1F1F21"           # hairline, as --line

# --- type -----------------------------------------------------------------
# Warm off-white rather than pure white: on a near-black ground pure white
# glares, and every rule below is a hairline that white would overpower.
TEXT = "#CFCDC8"             # warm off-white, as --txt
TEXT_DIM = "#8A867D"         # warm grey secondary, as --dim
#: One step lighter than the console's original --dim. At 13px on a
#: near-black ground the old value sat near the 4.5:1 floor, which
#: survives a monitor and does not survive a lit lecture room.
TEXT_FAINT = "#4D4B46"       # units, axis ticks, disabled rows, as --dim2

# --- accents --------------------------------------------------------------
ACCENT = "#C9A63A"           # brass — the product accent, as --amber
SELECTED = "#F0E0A8"         # pale brass — the selected series reads brightest

#: Alert levels are produced by the model (`CsrsPoint.alert_level`), so they
#: get colours; nothing else in this file assigns a value a verdict colour.
#: `amber` is deliberately a step more orange than ACCENT, so a verdict never
#: reads as the brand colour.
ALERT = {
    "red": "#B7362A",
    "amber": "#D2922E",
    "green": "#4F9E6A",
    "unavailable": TEXT_FAINT,
}

#: Keyed by PILLAR_ORDER. Hawkes violet, RMT lit brass, Hamilton sage.
#:
#: Every one of these differs from ACCENT, from SELECTED and from all four
#: ALERT values, and that is checked below rather than left to the eye. A
#: pillar series drawn in the same colour as a verdict chip, or as the
#: highlight that means "this is the series you picked", is a misreading the
#: palette would be inviting.
PILLAR_COLOUR = {
    "hawkes": "#8B6BD0",
    "rmt": "#E3C76A",
    "hamilton": "#6E9B8E",
}
assert set(PILLAR_COLOUR) == set(PILLAR_ORDER), "pillar colours must cover PILLAR_ORDER"
assert len(set(PILLAR_COLOUR.values())) == len(PILLAR_COLOUR), \
    "two pillars share a colour"
_RESERVED = {ACCENT, SELECTED, *ALERT.values()}
assert not _RESERVED & set(PILLAR_COLOUR.values()), (
    "a pillar colour collides with the accent, the selection highlight or an "
    "alert level: "
    f"{sorted(_RESERVED & set(PILLAR_COLOUR.values()))}")

#: The empty track behind every instrument. Never a value — it is the scale
#: a value would be drawn against. Kept a step lighter than CARD_BG so an
#: unfilled gauge still reads as a gauge rather than as a blank card.
UNAVAILABLE_TRACK = "#161617"

# --- geometry -------------------------------------------------------------
# Instruments, not cards. The console component draws flat panels separated
# by hairlines; a 20px radius and a soft drop shadow beside it read as a
# different product. These are deliberately near-square — enough to take the
# hard pixel off a corner, not enough to round it.
RADIUS_LG = "4px"            # large containers
RADIUS_MD = "3px"            # panels inside them
RADIUS_SM = "2px"            # chips, tracks
#: No drop shadow. Depth comes from the hairline and the surface step, the
#: way it does on the console's own panels. A floating card next to a flush
#: one is the seam this palette exists to close.
SHADOW = "none"

MONO = ('"JetBrains Mono", "SF Mono", "Cascadia Mono", ui-monospace, '
        '"Roboto Mono", Menlo, Consolas, monospace')
SANS = ('"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, '
        'Helvetica, Arial, sans-serif')


def pillar_colour(name: str) -> str:
    """The one colour for `name`, or the dim grey for anything unrecognised."""
    return PILLAR_COLOUR.get(str(name).lower(), TEXT_FAINT)


def alert_colour(level) -> str:
    """The colour for a model-produced alert level; grey for absence."""
    return ALERT.get(str(level).lower(), ALERT["unavailable"])
