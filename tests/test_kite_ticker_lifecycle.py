# P0/C2 — the broker websocket adapter's lifecycle, deterministically, offline.
"""The feed was blamed for a problem the scheduler caused.

Every scheduled pass recorded `broker_websocket (live=True) — not connected; no
valid market quote has been received in this runtime`, and the composite was
scored from bars hours old. A minimal direct probe against the real endpoint
settled it: the socket connects in about one second, subscribes, and delivers a
packet even with the market shut. The adapter was fine.

What actually happened is a race. `connect()` returns straight after
`ticker.connect(threaded=True)`, so the first `health()` sample — taken
microseconds later — truthfully says "not connected". `run_live.py --once` then
returned on its first tick, which polled an empty buffer, closed whatever the
bar builder had restored, and exited 0. It lost the handshake race on every
pass.

These tests pin the lifecycle without a network or a broker, so the next
regression is caught here rather than in a scheduled run at 15:05:

* health is honest immediately after connect, and flips once the socket is up;
* a valid packet verifies the feed and reaches `poll()`;
* a malformed packet is counted and named and never raises, because an
  exception escaping the callback would take the socket thread down with it;
* a 403 is classified without the provider's raw text (which can carry a
  credential-bearing URL);
* absent credentials and a partial symbol universe both fail loudly rather than
  degrading into a smaller or faked feed.

Genuine end-to-end verification still needs a market session; this is the part
that does not.
"""
import pytest

from seraph.live.feed import FeedUnavailable, KiteTickerFeed


class FakeTicker:
    """Stands in for `kiteconnect.KiteTicker`. Records, never connects."""

    MODE_FULL = "full"

    def __init__(self, api_key, access_token):
        self.api_key = api_key
        self.access_token = access_token
        self.subscribed = None
        self.mode = None
        self.started = False
        self._connected = False
        self.on_ticks = self.on_connect = None
        self.on_error = self.on_close = None

    # the adapter calls this to start the background thread
    def connect(self, threaded=False):
        self.started = True

    def is_connected(self):
        return self._connected

    def subscribe(self, tokens):
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))

    def close(self):
        self._connected = False

    # --- helpers the tests drive the adapter with -------------------------
    def establish(self):
        self._connected = True
        self.on_connect(self, {"ok": True})

    def deliver(self, packets):
        self.on_ticks(self, packets)


@pytest.fixture
def wired(monkeypatch):
    """A feed with a fake ticker and a fake instrument map. No network."""
    import kiteconnect

    created = {}

    def factory(api_key, access_token):
        created["ticker"] = FakeTicker(api_key, access_token)
        return created["ticker"]

    monkeypatch.setattr(kiteconnect, "KiteTicker", factory, raising=False)

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def instruments_nse(self):
            return {"RELIANCE": 738561, "INFY": 408065}

    import seraph.ingestion.kite_client as kc
    monkeypatch.setattr(kc, "KiteClient", FakeClient)

    feed = KiteTickerFeed(api_key="key", access_token="token")
    return feed, created


# ------------------------------------------------------- connection lifecycle

def test_connect_subscribes_to_exactly_the_resolved_tokens(wired):
    feed, created = wired
    feed.connect(["RELIANCE", "INFY"])

    ticker = created["ticker"]
    assert ticker.started is True, "the background thread must be started"
    ticker.establish()
    assert sorted(ticker.subscribed) == [408065, 738561]
    assert ticker.mode == ("full", ticker.subscribed), "MODE_FULL is required"


def test_health_is_honest_immediately_after_connect_then_flips(wired):
    """The race, pinned. 'not connected' right after connect is CORRECT."""
    feed, created = wired
    feed.connect(["RELIANCE"])

    early = feed.health().describe()
    assert early["connected"] is False
    assert "not connected" in early["detail"]
    assert "no valid market quote" in early["detail"]

    created["ticker"].establish()
    later = feed.health().describe()
    assert later["connected"] is True
    assert later["detail"].startswith("connected")
    # still unverified until a real quote lands
    assert "no valid market quote" in later["detail"]


def test_a_valid_packet_verifies_the_feed_and_reaches_poll(wired):
    feed, created = wired
    feed.connect(["RELIANCE"])
    ticker = created["ticker"]
    ticker.establish()

    ticker.deliver([{"instrument_token": 738561, "last_price": 1234.5,
                     "volume_traded": 10}])

    batch = feed.poll()
    assert len(batch) == 1
    assert batch[0].symbol == "RELIANCE"
    assert batch[0].last_price == pytest.approx(1234.5)
    assert batch[0].source_kind == "broker_websocket"
    assert feed.poll() == [], "poll must drain the buffer"
    assert "no valid market quote" not in feed.health().describe()["detail"]


# --------------------------------------------- malformed packets are survivable

@pytest.mark.parametrize("packet,reason_fragment", [
    ({"instrument_token": 999999, "last_price": 10.0}, "no symbol token"),
    ({"instrument_token": 738561, "last_price": None}, "no symbol token"),
])
def test_a_malformed_packet_is_counted_and_never_raises(wired, packet,
                                                       reason_fragment):
    """An exception escaping the callback would kill the socket thread."""
    feed, created = wired
    feed.connect(["RELIANCE"])
    ticker = created["ticker"]
    ticker.establish()

    ticker.deliver([packet])                  # must not raise

    assert feed.poll() == []
    assert sum(feed.rejected.values()) == 1
    assert any(reason_fragment in why for why in feed.rejected)
    detail = feed.health().describe()["detail"]
    assert "rejected as not-a-quote" in detail


def test_one_bad_packet_does_not_discard_the_good_ones_beside_it(wired):
    feed, created = wired
    feed.connect(["RELIANCE", "INFY"])
    ticker = created["ticker"]
    ticker.establish()

    ticker.deliver([
        {"instrument_token": 999999, "last_price": 1.0},     # unknown token
        {"instrument_token": 738561, "last_price": 100.0},   # good
        {"instrument_token": 408065, "last_price": None},    # no price
    ])

    batch = feed.poll()
    assert [t.symbol for t in batch] == ["RELIANCE"]
    assert sum(feed.rejected.values()) == 2


# ------------------------------------------------------------- error handling

def test_a_403_is_classified_without_leaking_provider_text(wired):
    feed, created = wired
    feed.connect(["RELIANCE"])
    secret = "https://kite.example/session?access_token=SHOULD_NOT_APPEAR"

    created["ticker"].on_error(None, 403, secret)

    detail = feed.health().describe()["detail"]
    assert "403" in detail
    assert "Refresh the daily token" in detail
    assert "SHOULD_NOT_APPEAR" not in detail, "raw provider text must not leak"


def test_a_close_is_reported_as_awaiting_reconnection(wired):
    feed, created = wired
    feed.connect(["RELIANCE"])

    created["ticker"].on_close(None, 1006, "gone")

    assert "waiting for reconnection" in feed.health().describe()["detail"]


def test_an_existing_error_is_not_overwritten_by_a_later_close(wired):
    """The first, most specific cause is the one worth keeping."""
    feed, created = wired
    feed.connect(["RELIANCE"])
    created["ticker"].on_error(None, 403, "denied")
    created["ticker"].on_close(None, 1006, "gone")

    detail = feed.health().describe()["detail"]
    assert "403" in detail
    assert "waiting for reconnection" not in detail


# --------------------------------------------------------- loud failure modes

def test_missing_api_key_raises_rather_than_degrading(monkeypatch):
    monkeypatch.delenv("KITE_API_KEY", raising=False)
    feed = KiteTickerFeed(api_key=None, access_token="token")
    with pytest.raises(FeedUnavailable) as caught:
        feed.connect(["RELIANCE"])
    assert "KITE_API_KEY is not set" in str(caught.value)
    assert "archived data will not be substituted" in str(caught.value)


def test_a_partial_symbol_universe_is_refused(wired):
    """Quietly subscribing to fewer names changes what the pillars measure."""
    feed, _ = wired
    with pytest.raises(FeedUnavailable) as caught:
        feed.connect(["RELIANCE", "NOT_A_REAL_SYMBOL"])
    assert "no NSE instrument" in str(caught.value)
    assert "NOT_A_REAL_SYMBOL" in str(caught.value)


def test_the_adapter_never_reports_itself_live_before_being_exercised():
    feed = KiteTickerFeed(api_key="key", access_token="token")
    health = feed.health().describe()
    assert health["connected"] is False
    assert "never been exercised" in health["detail"]
    assert health["is_live"] is True, "the SOURCE is live; the socket is not up"
