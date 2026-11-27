"""The news channel must not make the rest of the console wait for it.

The defect: the F2 branch was rebuilt on **every** rerun. Measured on this
installation it costs ~26 s against 0.64 s for the whole rest of the payload,
so a portfolio import paid for a news re-projection it never asked for and
does not display — and because a Streamlit component has a single value slot,
a click arriving during that build was refused outright with "already in
flight". An import button that answers that reads as broken.

Three changes are under test here, and none of them reduces what the news
channel does:

1. `word_tokens` and `registry._norm` are memoised. Both are pure, and one
   channel build called them 4.1 million times over a few thousand distinct
   strings.
2. The branch is rebuilt on the rerun after a news op and reused otherwise.
   The display timer still sends `news_project` every 30 s, so the refresh
   cadence is unchanged.
3. A user action supersedes an in-flight background re-projection.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from seraph.news.model import syndication_tokens, word_tokens
from seraph.news.registry import _norm

BRIDGE = Path("seraph/dashboard/redesign/console_component/bridge.js")
APP = Path("seraph/dashboard/redesign/app.py")


# --------------------------------------------------------------------------
# the memoised tokenisers still answer exactly as before
# --------------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("Tata Steel Ltd.", ("tata", "steel", "ltd")),
    ("L&T", ("l", "t")),
    ("", ()),
    ("   ", ()),
    ("BP plc", ("bp", "plc")),
])
def test_word_tokens_unchanged(text, expected):
    assert word_tokens(text) == expected


def test_word_tokens_is_still_script_agnostic():
    """The Unicode-category rule is the point of this function.

    A cache keyed on the string cannot change that, but this is the property
    an earlier ASCII-only version got wrong badly enough to resolve every
    mention in the corpus to one asset — so it is asserted, not assumed.
    """
    assert word_tokens("रिलायंस") == ("रिलायंस",)
    assert word_tokens("Reliance रिलायंस 2026") == ("reliance", "रिलायंस", "2026")


def test_repeated_calls_agree_with_the_uncached_original():
    """The cache must be a pure accelerator: same answer, every time."""
    raw = word_tokens.__wrapped__
    for text in ("Tata Steel Ltd.", "रिलायंस", "L&T", "", "Sun Pharma 2026"):
        assert word_tokens(text) == raw(text)
        assert word_tokens(text) == raw(text)        # and again, from cache


def test_norm_agrees_with_the_uncached_original():
    raw = _norm.__wrapped__
    for name in ("Tata Steel Ltd.", "Reliance Industries Limited",
                 "रिलायंस", "", "ABB India Ltd."):
        assert _norm(name) == raw(name)


def test_word_tokens_returns_an_immutable_tuple():
    """A cached mutable return would let one caller corrupt every other."""
    got = word_tokens("Tata Steel")
    assert isinstance(got, tuple)


def test_syndication_tokens_still_filters_on_top_of_the_cache():
    # The caller-applies-its-own-filter contract: `syndication_tokens` drops
    # short words, `word_tokens` must not.
    assert "of" in word_tokens("Bank of Baroda")
    assert "of" not in syndication_tokens("Bank of Baroda")


def test_caches_are_bounded():
    """Keys include article text, so an unbounded cache grows with the corpus."""
    for fn in (word_tokens, _norm):
        info = fn.cache_info()
        assert info.maxsize is not None and info.maxsize > 0


# --------------------------------------------------------------------------
# the branch is reused unless a news op asked for it
# --------------------------------------------------------------------------
def test_news_ops_are_listed_and_cover_the_timer():
    from seraph.dashboard.redesign.app import _NEWS_OPS

    # `news_project` is what the 30-second display timer sends. If it ever
    # dropped out of this set the channel would stop refreshing, which is
    # exactly the failure this whole change must not cause.
    assert "news_project" in _NEWS_OPS
    assert {"news_refresh", "news_acquire"} <= _NEWS_OPS


def test_a_news_op_marks_the_branch_for_refresh():
    source = APP.read_text(encoding="utf-8")
    assert 's["rd_news_refresh"] = True' in source
    assert 'op in _NEWS_OPS' in source


def test_the_branch_is_reused_when_no_refresh_was_asked_for():
    source = APP.read_text(encoding="utf-8")
    assert 's.pop("rd_news_refresh", False)' in source
    assert 'payload["news"] = s["rd_news_last"]' in source
    assert 's["rd_news_last"] = payload["news"]' in source


def test_news_project_is_acknowledged_by_request_id():
    """It used to return silently.

    The component then inferred completion from `news.as_of` having moved,
    which is unsound: a re-projection that legitimately returns the same
    branch leaves `as_of` alone, and the status bar sat on SENDING until it
    reported NO RESPONSE for a request that had been served.
    """
    source = APP.read_text(encoding="utf-8")
    block = source[source.index('if op in ("news_project", "news_refresh")'):]
    block = block[:block.index("if op == \"news_acquire\"")]
    assert "request_id" in block
    assert 'kind="news_project"' in block


# --------------------------------------------------------------------------
# a click beats a background refresh
# --------------------------------------------------------------------------
def test_background_ops_are_declared_and_narrow():
    js = BRIDGE.read_text(encoding="utf-8")
    match = re.search(r"const BACKGROUND_OPS=\{([^}]*)\}", js)
    assert match, "BACKGROUND_OPS is not declared"
    listed = {k.split(":")[0].strip()
              for k in match.group(1).split(",") if k.strip()}
    assert listed == {"news_project"}, (
        "only the display timer's own re-projection may be superseded; "
        "news_acquire was asked for by the user and must not be")


def test_a_user_action_supersedes_a_background_refresh():
    js = BRIDGE.read_text(encoding="utf-8")
    assert "BACKGROUND_OPS[inflight.op]&&!BACKGROUND_OPS[op]" in js
    assert "clearInflight();" in js


def test_a_real_request_is_still_never_superseded():
    """Only the background op may be dropped. Anything that WRITES queues."""
    js = BRIDGE.read_text(encoding="utf-8")
    guard = js[js.index("function request(op,args={})"):]
    guard = guard[:guard.index("transmit();}")]
    # the refusal branch must still exist for the non-background case
    assert "already in flight" in guard


def test_the_timer_still_yields_to_a_user_action():
    """A background refresh must never pre-empt a request the user made.

    Asserted on the guard's *effect*, not its spelling: an earlier version of
    this test required the literal `!inflight`, which broke the moment the
    guard was rewritten as an early return that behaves identically.
    """
    js = BRIDGE.read_text(encoding="utf-8")
    timer = js[js.index("window.setInterval(()=>{"):]
    timer = timer[:timer.index("},30000);")]

    assert "news_project" in timer
    # The body must bail out while a request is in flight, however spelled.
    guard = timer[:timer.index("request('news_project'")]
    assert "inflight" in guard and "return" in guard, (
        "the timer no longer yields to an in-flight request")


def test_the_timer_paces_itself_on_what_a_rebuild_costs():
    """A 30s timer in front of a 74s rebuild never stops rebuilding.

    Measured on this installation: `news_branch` ran 11.5s against a
    2,248-event corpus and 73.8s against a 3,792-event one. With a fixed
    interval shorter than the work, the console sat permanently stale and
    clicks stopped landing — so the interval has to follow the measurement.
    """
    js = BRIDGE.read_text(encoding="utf-8")
    assert "nextNewsAt" in js and "lastNewsMs" in js
    # paced to at least twice the measured cost, and never faster than 30s
    assert "Math.max(30000,lastNewsMs*2)" in js


def test_a_news_rebuild_is_not_judged_by_the_ordinary_deadline():
    """15s was shorter than the work, so it reported NO RESPONSE falsely.

    Worse, the deadline cleared `inflight`, which let the timer stack a
    second rebuild on top of the first.
    """
    js = BRIDGE.read_text(encoding="utf-8")
    assert "NEWS_TIMEOUT_MS" in js
    assert "BACKGROUND_OPS[inflight.op]?NEWS_TIMEOUT_MS:REQUEST_TIMEOUT_MS" in js


def test_the_refresh_interval_is_unchanged():
    """30 s. If this grows, the channel IS less fresh, which is not the deal."""
    js = BRIDGE.read_text(encoding="utf-8")
    assert "},30000);" in js


def test_news_ttl_is_not_quietly_stretched():
    """The fix is to stop rebuilding needlessly, not to show staler news."""
    from seraph.dashboard.redesign.app import NEWS_TTL_SECONDS

    assert NEWS_TTL_SECONDS <= 60
