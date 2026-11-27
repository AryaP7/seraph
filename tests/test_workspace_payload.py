# C12 — the added workspaces' adapter keeps its promises (FR39-FR42).
"""Honesty contracts for `redesign/workspace_payload.py`.

The three added workspaces are presentation surfaces over existing stores,
and the whole risk in building them was that a presentation surface is
exactly where a system starts saying more than it knows. These tests pin the
specific places that could slip:

* a withheld composite must reach the gauge as absence, never as 0.0;
* a source that refuses display must never have its body text carried;
* the supersession pointer must not be read as an editorial correction;
* a ticker-shaped alias must not claim every headline containing the word;
* a regime column that never varies must be reported as constant, not drawn;
* nothing may raise, because the console renders behind these surfaces.

Most of it runs against a synthetic store built here, so the suite does not
depend on the machine's corpus. The few checks that need the real atlas skip
when it has not been built.
"""
import json
import sqlite3

import pytest

from seraph.dashboard.redesign import workspace_payload as WP


# --------------------------------------------------------------------------
# a small, complete news store
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE sources (source_id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                      registered_at TEXT);
CREATE TABLE observations (observation_id TEXT PRIMARY KEY, source_id TEXT,
                           reference TEXT, content_hash TEXT, fetched_at TEXT,
                           http_status INTEGER, parse_status TEXT, cursor TEXT,
                           raw BLOB);
CREATE TABLE stories (story_id TEXT PRIMARY KEY, source_id TEXT,
                      observation_id TEXT, title TEXT NOT NULL, url TEXT,
                      body TEXT, first_seen_at TEXT NOT NULL,
                      published_at TEXT, syndication_group TEXT,
                      corrects TEXT, retracts TEXT,
                      language TEXT NOT NULL DEFAULT 'en',
                      publication_scheduled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE syndication_rebuilds (story_id TEXT PRIMARY KEY,
                                   syndication_group TEXT, previous_group TEXT,
                                   key_version TEXT, rebuilt_at TEXT);
CREATE TABLE document_states (state_id INTEGER PRIMARY KEY AUTOINCREMENT,
                              source_id TEXT, reference TEXT, sequence INTEGER,
                              content_hash TEXT, observation_id TEXT,
                              story_id TEXT, observed_at TEXT,
                              reverted INTEGER DEFAULT 0);
"""

#: One source that permits display and one that refuses it, which is the
#: distinction the licence checks turn on.
OPEN_SOURCE = dict(source_id="open_wire", provider="Open Wire",
                   kind="official_policy", topic_coverage=["monetary_policy"],
                   may_store_full_text=True, permissions=None,
                   poll_interval_minutes=30)
CLOSED_SOURCE = dict(source_id="closed_wire", provider="Closed Wire",
                     kind="regulator", topic_coverage=["banking_regulation"],
                     may_store_full_text=False, permissions=None,
                     poll_interval_minutes=15)


@pytest.fixture()
def store(tmp_path):
    path = tmp_path / "news.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for spec in (OPEN_SOURCE, CLOSED_SOURCE):
        con.execute("INSERT INTO sources VALUES (?,?,?)",
                    (spec["source_id"], json.dumps(spec), "2026-01-01"))
    rows = [
        # one group, two independent sources, filed on two different days,
        # with a supersession pointer set on the second.
        ("s1", "open_wire", "Reserve Bank of India raises the repo rate",
         "A" * 4000, "2026-10-20T09:00:00+05:30", "2026-10-20T08:40:00+05:30",
         "g1", None),
        ("s2", "closed_wire", "RBI raises the repo rate",
         "B" * 900, "2026-10-21T09:00:00+05:30", None, "g1", "s1"),
        # a lone filing that names nothing in the registry
        ("s3", "open_wire", "Motilal Oswal Nifty Oil & Gas ETF listing",
         None, "2026-10-22T09:00:00+05:30", None, "g2", None),
    ]
    for sid, src, title, body, seen, pub, grp, corrects in rows:
        con.execute(
            "INSERT INTO stories (story_id,source_id,observation_id,title,url,"
            "body,first_seen_at,published_at,syndication_group,corrects,"
            "retracts,language,publication_scheduled) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,NULL,'en',0)",
            (sid, src, "o" + sid, title, "https://example.test/" + sid, body,
             seen, pub, grp, corrects))
    con.commit()
    con.close()
    return path


def _master():
    from seraph.news.registry import load_master_data
    return load_master_data()[0]


def _build(store, role="regulator", point=None, live=None):
    return WP.build(news_path=store, point=point or {}, role=role,
                    master=_master(), live_status=live)


# --------------------------------------------------------------------------
# the gauge must never invent a value
# --------------------------------------------------------------------------
def test_an_absent_composite_reaches_the_gauge_as_absence(store):
    """0.0 is a reading. A withheld composite is not one."""
    out = _build(store, point={"date": "2026-10-30", "composite": {}})
    arch = out["gauge"]["archived"]
    assert arch["available"] is False
    assert arch["csrs"] is None, "a missing CSRS must stay None, never 0.0"


def test_a_withheld_live_composite_is_marked_withheld_not_zero(store):
    out = _build(store, live={"status": "withheld",
                              "reason": "hawkes has 12 of 252 observations"})
    live = out["gauge"]["live"]
    assert live["available"] is False
    assert live["csrs"] is None
    assert live["withheld"] is True
    assert "252" in live["reason"]


def test_a_real_composite_carries_its_interval_and_audit_trail(store):
    out = _build(store, point={
        "date": "2020-04-30",
        "composite": {"csrs": 0.99, "ci_lower": 0.74, "ci_upper": 1.0,
                      "alert_level": "red", "mask": [False, True, False],
                      "weights_artefact_id": "349a6874", "variance": 0.016}})
    arch = out["gauge"]["archived"]
    assert arch["available"] is True
    assert arch["csrs"] == pytest.approx(0.99)
    assert arch["ci"] == [0.74, 1.0]
    # The mask and the artefact id are the audit trail FR35/36 rests on.
    assert arch["mask"] == [False, True, False]
    assert arch["weights_artefact_id"] == "349a6874"


# --------------------------------------------------------------------------
# licences
# --------------------------------------------------------------------------
def test_a_source_that_refuses_display_never_has_its_body_carried(store):
    out = _build(store)
    carried = [item for c in out["feed"]["clusters"] for item in c["items"]]
    closed = [i for i in carried if i["source_id"] == "closed_wire"]
    assert closed, "the fixture's refusing source should still be carried"
    for item in closed:
        assert item["body"] is None, "display is refused for this source"
        assert item["body_withheld"] is True, (
            "the refusal must be visible on the surface, not silent")
        assert item["url"], "the link to the original is always carried"


def test_a_permitted_body_is_bounded_and_says_when_it_was_cut(store):
    out = _build(store)
    carried = [item for c in out["feed"]["clusters"] for item in c["items"]]
    opened = [i for i in carried if i["source_id"] == "open_wire" and i["body"]]
    assert opened
    for item in opened:
        assert len(item["body"]) <= WP.BODY_CHARS
    long_one = [i for i in opened if i["body_truncated"]]
    assert long_one, "the 4000-character fixture body must report truncation"


def test_the_source_register_reports_both_permissions_separately(store):
    out = _build(store)
    by_id = {s["source_id"]: s for s in out["feed"]["sources"]}
    assert by_id["open_wire"]["display_permitted"] is True
    assert by_id["closed_wire"]["display_permitted"] is False
    # Redistribution is never implied by storage.
    assert by_id["open_wire"]["redistribute_permitted"] is False


# --------------------------------------------------------------------------
# what the record actually says
# --------------------------------------------------------------------------
def test_the_supersession_pointer_is_not_read_as_a_correction(store):
    """`stories.corrects` holds the previous story_id, not an erratum.

    Reading it as an editorial correction labelled 123 of 140 clusters
    "corrected" on the real corpus, which was wrong about the record and
    flattering about the acquisition layer.
    """
    out = _build(store)
    states = {c["lifecycle"]["state"] for c in out["feed"]["clusters"]}
    assert "corrected" not in states
    for cluster in out["feed"]["clusters"]:
        assert cluster["lifecycle"]["basis"], "a state without a basis is an "\
            "assertion"


def test_multi_day_filing_reads_as_developing(store):
    out = _build(store)
    g1 = [c for c in out["feed"]["clusters"] if c["cluster_id"] == "g1"][0]
    assert g1["lifecycle"]["state"] == "developing"
    assert g1["independent_sources"] == 2


def test_a_ticker_alias_does_not_claim_every_lowercase_word(store):
    """`OIL` must not match "Oil & Gas". It did, and it tagged an index fund.

    The fixture's third headline is the real one that produced the false
    positive, so this test fails if the case rule is ever relaxed.
    """
    out = _build(store)
    index = out["feed"]["entities"]
    assert index["available"] is True
    matched = {r["name"] for r in index["rows"]}
    assert "Oil India Limited" not in matched, (
        "a ticker-shaped alias matched a lowercase common word")
    # The genuine multi-word match in the same fixture still lands.
    assert "Reserve Bank of India" in matched


def test_every_entity_match_states_how_it_was_made(store):
    out = _build(store)
    index = out["feed"]["entities"]
    assert "string match" in index["basis"]
    assert index["scanned"] >= 3
    for cluster in out["feed"]["clusters"]:
        for ent in cluster["entities"]:
            assert ent["basis"] == "registry name match in headline"
            assert ent["matched"], "the matched text is the evidence"


# --------------------------------------------------------------------------
# geography
# --------------------------------------------------------------------------
def test_a_source_without_a_registered_jurisdiction_is_listed_not_placed(store):
    """Assigning a plausible capital would put invented geography on screen."""
    out = _build(store)
    cmd = out["command"]
    assert cmd["available"] is True
    placed = {p["place_id"] for p in cmd["places"]}
    unplaced = {u["source_id"] for u in cmd["unplaced"]}
    assert not placed & unplaced
    # The fixture's sources are not in the shipped registry, so both are
    # unplaced -- and both must still be accounted for.
    assert unplaced, "an unregistered source must still appear"
    for place in cmd["places"]:
        assert place["lat"] is not None and place["lon"] is not None


# --------------------------------------------------------------------------
# roles and failure
# --------------------------------------------------------------------------
def test_retail_does_not_receive_model_internals(store):
    out = _build(store, role="retail")
    assert out["lab"]["available"] is False
    assert out["lab"]["withheld"] is True
    # News and geography are not model internals, so they stay open.
    assert out["feed"]["available"] is True
    assert out["command"]["available"] is True


def test_a_missing_store_is_reported_rather_than_raised(tmp_path):
    out = WP.build(news_path=tmp_path / "nothing.sqlite", point={},
                   role="regulator", master=None)
    assert out["available"] is True, "build() itself must always succeed"
    assert out["feed"]["available"] is False
    assert "nothing.sqlite" in out["feed"]["reason"]
    # One broken store must not take the others down.
    assert out["command"]["available"] is False
    assert "gauge" in out


def test_the_limits_are_always_carried(store):
    out = _build(store)
    joined = " ".join(out["limits"]).lower()
    assert "no demonstrated predictive skill" in joined
    assert "held apart from the pillars" in joined
    assert "measures no geographic risk" in joined


# --------------------------------------------------------------------------
# the atlas, when it has been built
# --------------------------------------------------------------------------
@pytest.mark.skipif(not (WP.ATLAS_DIR / "index.json").exists(),
                    reason="the research atlas has not been built here")
def test_a_regime_column_that_never_varies_is_reported_not_plotted(store):
    """`hamilton_output` can be present and unpopulated at the same time.

    In this installation its covariates are all distinct and every regime
    column is a single constant. A surface that plotted that would show a
    market calm through October 2008; the adapter must hand the renderer the
    fact instead.
    """
    out = _build(store)
    ham = out["lab"]["hamilton"]
    if not ham.get("available"):
        pytest.skip("hamilton_regimes.json is not in the atlas")
    constant = ham.get("constant")
    assert isinstance(constant, dict)
    if "xi1" in constant:
        for field in ("xi1", "xi2", "xi3"):
            assert field in constant, (
                "a frozen xi1 with a varying xi2 would mean the detector is "
                "reading the wrong column")


@pytest.mark.skipif(not (WP.ATLAS_DIR / "index.json").exists(),
                    reason="the research atlas has not been built here")
def test_every_spectrum_carries_the_q_its_edges_were_computed_at(store):
    """A Marchenko-Pastur edge is meaningless without the q that produced it."""
    out = _build(store)
    for key, spec in (out["lab"]["spectra"] or {}).items():
        assert spec["q"] > 0, key
        assert spec["lambda_plus"] > spec["lambda_minus"], key
        # lambda_plus = (1 + 1/sqrt(q))^2 at sigma^2 = 1.
        expected = (1 + 1 / spec["q"] ** 0.5) ** 2
        assert spec["lambda_plus"] == pytest.approx(expected, rel=1e-9), (
            f"{key}: the stored edge does not match its own q")
        assert spec["n"] > 1 and spec["t"] > spec["n"]
        assert spec["q"] == pytest.approx(spec["t"] / spec["n"], rel=1e-9)
