# C12 — the interface speaks to people, not in database tokens (FR39).
"""Regressions for the presentation vocabulary, both sides.

Measured in a browser across all fourteen console views, these tokens were
reaching the screen verbatim: `not_a_session`, `warmup_incomplete`,
`not_known_at_cutoff`, `NOT_PRODUCTION`, `power_station`, `IN FUSION`,
`EXCLUDED`, `D2 mask`, and 64-character run hashes. The two vocabularies
(`redesign/vocabulary.py` and `console_component/format.js`) exist to catch
them at the point of render rather than string by string.

The tests that matter most here are the ones about what must NOT happen:
prose must survive untouched, and a limitation must be reworded rather
than dropped.
"""
import pathlib
import re

import pytest

from seraph.dashboard.redesign import tokens as T
from seraph.dashboard.redesign import vocabulary as V

COMPONENT = pathlib.Path(T.__file__).parent / "console_component"
FORMAT = (COMPONENT / "format.js").read_text(encoding="utf-8")
BRIDGE = (COMPONENT / "bridge.js").read_text(encoding="utf-8")
VIEWS = (COMPONENT.parent / "component_views.py").read_text(encoding="utf-8")
CARDS = (COMPONENT.parent / "components.py").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# the tokens that were on screen
# --------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("not_a_session", "Market closed"),
    ("warmup_incomplete", "Model still warming up"),
    ("not_known_at_cutoff", "Not available at this historical date"),
    ("power_station", "Power station"),
    ("input_dependency", "Input dependency"),
    ("industrial_materials", "Industrial materials"),
    ("kalman", "Kalman reconciliation"),
    ("red", "Critical"),
])
def test_known_tokens_are_translated(raw, expected):
    assert V.phrase(raw) == expected


def test_an_unknown_token_is_title_cased_not_guessed_at():
    assert V.phrase("some_new_state") == "Some new state"


def test_a_code_inside_prose_is_replaced_in_place():
    out = V.phrase("causal research archive NOT_PRODUCTION")
    assert "NOT_PRODUCTION" not in out
    assert "research only, not a production signal" in out


def test_a_prefixed_reason_reads_as_a_sentence():
    assert V.phrase("market_observation:not_known_at_cutoff") == (
        "Market observation: not available at this historical date")


# --------------------------------------------------------------------------
# what must not be mangled
# --------------------------------------------------------------------------
@pytest.mark.parametrize("prose", [
    "This is a sentence someone wrote deliberately.",
    "regime support unvalidated; diagnostic only",
    "no fitted intraday estimate before this date",
    "verified fitted archive",
])
def test_prose_passes_through_untouched(prose):
    assert V.phrase(prose) == prose


def test_an_empty_value_is_not_rendered_as_a_number():
    assert V.phrase(None) == "—"
    assert V.phrase("") == "—"
    assert V.phrase(None, default="not recorded") == "not recorded"


def test_booleans_do_not_become_true_and_false():
    assert V.phrase(True) == "Yes"
    assert V.phrase(False) == "No"


# --------------------------------------------------------------------------
# publication reasons: grouped, never dropped
# --------------------------------------------------------------------------
def test_many_identical_reasons_are_counted_not_enumerated():
    """45 reasons used to print as three arbitrary tickers and "+42 more"."""
    reasons = ["warmup_incomplete"] + [
        f"bar:SYM{i}:not_known_at_cutoff" for i in range(44)]
    out = V.summarise_reasons(reasons)
    assert "Model still warming up" in out
    assert "44 market bars were not available at the cutoff" in out
    # No individual ticker survives into the sentence.
    assert "SYM0" not in out and "SYM43" not in out
    assert "not_known_at_cutoff" not in out


def test_a_single_grouped_reason_reads_in_the_singular():
    assert V.summarise_reasons(["bar:X:not_known_at_cutoff"]) == (
        "1 market bar was not available at the cutoff")


def test_no_reasons_is_said_plainly():
    assert V.summarise_reasons([]) == "no reason was recorded"


def test_every_reason_is_accounted_for():
    """Grouping must not silently drop a code it does not recognise."""
    out = V.summarise_reasons(
        ["feed_disconnected", "computation_failed", "future_decision",
         "calendar_unverified"], limit=3)
    assert "further reason" in out, (
        "reasons beyond the limit must be counted, not discarded")


# --------------------------------------------------------------------------
# timestamps
# --------------------------------------------------------------------------
def test_an_iso_timestamp_becomes_a_date_a_person_reads():
    assert V.when("2020-04-30T15:30:00+05:30") == "30 Apr 2020"
    assert V.when("2026-10-30T15:30:00+05:30", with_time=True) == (
        "30 Oct 2026, 15:30")
    assert V.when(None) == "—"


# --------------------------------------------------------------------------
# the two vocabularies agree, and are actually wired in
# --------------------------------------------------------------------------
def test_the_javascript_side_covers_the_same_terms():
    for token in ("not_a_session", "warmup_incomplete", "not_known_at_cutoff",
                  "power_station", "input_dependency", "industrial_materials",
                  "not_production"):
        assert token in FORMAT, f"{token} is missing from format.js"


def test_the_inline_substitutions_match_on_both_sides():
    block = FORMAT[FORMAT.index("var INLINE = ["):]
    block = block[:block.index("];")]
    js = dict(re.findall(r'\["([^"]+)",\s*"([^"]+)"\]', block))
    for token, text in V.INLINE:
        assert js.get(token) == text, (
            f"{token} reads differently in format.js and vocabulary.py")


def test_the_view_builders_use_the_vocabulary():
    assert "from . import vocabulary as V" in VIEWS
    assert "from . import vocabulary as V" in CARDS
    assert "V.summarise_reasons(" in VIEWS
    assert "V.phrase(" in VIEWS and "V.phrase(" in CARDS
    assert "V.when(" in VIEWS


def test_internal_decision_codes_are_not_in_user_facing_strings():
    """`D2` names an architecture decision. It is right in ARCHITECTURE.md
    and wrong on a dashboard."""
    for name, source in (("component_views.py", VIEWS),
                         ("components.py", CARDS)):
        # Strip docstrings and comments: the mechanism keeps its real name
        # in the code, which is the point.
        prose = re.sub(r'"""(?:.|\n)*?"""', "", source)
        prose = re.sub(r"(?m)^\s*#.*$", "", prose)
        assert "D2 mask" not in prose, (
            f"{name} still shows the D2 mask by name to a reader")
    # Code, not comments: the comment that records what was replaced
    # necessarily quotes the old labels.
    js = re.sub(r"/\*(?:.|\n)*?\*/", "", BRIDGE)
    assert "IN FUSION" not in js
    assert "'EXCLUDED'" not in js
