# C12 — the console's default news clock, and why it is the cached one.
"""A 30-second role switch, traced to a default.

`news_branch` caches a projection only for `news_mode='historical_decision'`;
`current_news` skips the cache on purpose, because that mode saves a snapshot.
The radio listed `current_news` first, so it was the default, and every page
render therefore:

  * re-extracted events from ~4,600 documents -- `extract_events` 12.96s of a
    17.6s profiled render, with 3,050,179 calls through `registry.resolve`'s
    generator and 2,199,616 through `_token_subsequence`; and
  * wrote one `news_snapshots` row, 4,449 of which had accumulated.

Measured in Microsoft Edge, before and after making `historical_decision` the
default:

    console usable after navigate   19.7s -> 4.5s
    switch to regulator             32.3s -> 3.0s
    switch to institutional         30.8s -> 2.1s
    switch to retail                29.0s -> 1.3s

Server-side, a re-render went from 10.67s to 0.50s and stopped writing a
snapshot row.

There is also a consistency argument, which is why the default is the right
place to fix this rather than the cache. Against a replay point `current_news`
pairs a wall-clock 2026 news channel with a 2020 market decision while the
banner reads HISTORICAL REPLAY. `historical_decision` refuses that pairing --
`news_branch` raises if the news clock differs from the market decision.

These tests pin the default and the caching property, not a wall-clock
duration, so they fail for the cause rather than for a slow machine.
"""
import re
from pathlib import Path

import pytest

APP = (Path(__file__).resolve().parents[1]
       / "seraph/dashboard/prototype_app.py")


@pytest.fixture(scope="module")
def radio_options():
    """The `News clock` radio's options, in the order the app lists them."""
    source = APP.read_text(encoding="utf-8")
    match = re.search(r"st\.radio\(\s*'News clock'\s*,\s*\[([^\]]*)\]", source)
    assert match, "the News clock radio could not be found in prototype_app.py"
    return [part.strip().strip("'\"")
            for part in match.group(1).split(",") if part.strip()]


def test_the_default_news_clock_is_the_cached_mode(radio_options):
    """Streamlit's radio defaults to its first option."""
    assert radio_options, "no options parsed"
    assert radio_options[0] == "historical_decision", (
        f"the default news clock is {radio_options[0]!r}; `current_news` is "
        f"uncached and saves a snapshot per render, which cost 12.8s a render "
        f"and a 30s role switch")


def test_both_modes_are_still_offered(radio_options):
    """The fix is a default, not a removal: `current_news` stays available."""
    assert set(radio_options) == {"historical_decision", "current_news"}


def test_only_the_snapshot_saving_mode_skips_the_cache():
    """If `current_news` ever became cacheable this test should be revisited.

    It pins the actual reason the default matters: one mode consults the
    projection cache and the other does not.
    """
    source = (Path(__file__).resolve().parents[1]
              / "seraph/dashboard/console_backend.py").read_text(
                  encoding="utf-8")
    branch = source.split("def news_branch(", 1)[1].split("\ndef ", 1)[0]
    assert "if news_mode == 'historical_decision':" in branch, (
        "news_branch no longer gates its cache on the mode; the default "
        "chosen in prototype_app.py was justified by that gate")
    # and the snapshot write is what makes the other mode uncacheable
    assert "save_snapshot" in branch


def test_the_cache_key_separates_roles():
    """A role switch must miss, not serve another role's projection.

    The speed fix must not be mistaken for permission to widen the key: the
    whole point of a role is that it sees different facts.
    """
    from seraph.dashboard.console_backend import _news_branch_key

    point = dict(run_id="r1", date="2020-01-02",
                 evaluation_timestamp="2020-01-02T15:30:00+05:30")

    class Master:
        entities = places = assets = edges = ()

    keys = {
        role: _news_branch_key(point, "store.sqlite", Master(), role, 0,
                               None, None, None)
        for role in ("retail", "institutional", "regulator")
    }
    assert len(set(keys.values())) == 3, (
        "two roles share a cache key, so one role's news projection could be "
        "served to another")
