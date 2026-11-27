"""Saved sectors carry their provenance, and a PDF can actually be uploaded.

Two things are under test.

**Sector persistence.** A sector shown in the import preview must be the one
that gets saved, and a saved sector must say where it came from — otherwise an
unclassified holding and one NSE verified look identical on the way back out.
The rules, in the order they matter: a supplied sector is never overwritten; a
blank one is filled from NSE; a disagreement is preserved, not resolved; a
symbol NSE does not list stays blank.

**PDF upload.** `holdings_csv_from_pdf` existed for a while with exactly one
reference in the codebase — its own definition. Nothing called it, the file
input accepted only `.csv,.json`, and the binder read every upload with
`readAsText`, which mangles bytes. These tests are what stops that happening
again.
"""
from __future__ import annotations

import base64
import uuid
from pathlib import Path

import pytest

from seraph.decision_support.workspace import (
    AcceptedRow, WorkspaceStore, classify_sectors)

VIEWS = Path("seraph/dashboard/redesign/console_component/redesign_views.js")
WORKSPACE_UI = Path("seraph/dashboard/redesign/component_workspace.py")

INDUSTRIES = {"TATASTEEL": "Metals & Mining", "LT": "Construction",
              "HDFCBANK": "Financial Services"}


def _row(symbol, sector=None, value=100.0):
    return AcceptedRow(index=0, symbol=symbol, quantity=1.0, value=value,
                       price=None, currency="INR", sector=sector, isin=None,
                       cash=False, account=None, raw={})


def _classified(symbol, sector=None):
    """Run one row through the real classifier (cache-only, no network)."""
    return classify_sectors([_row(symbol, sector)])[0]


# --------------------------------------------------------------------------
# the four classification rules
# --------------------------------------------------------------------------
@pytest.mark.skipif(
    not Path("artefacts/nse_reference/ind_nifty500list.csv").exists(),
    reason="no cached NSE constituent list; classification is cache-only")
class TestClassification:
    def test_a_blank_sector_is_filled_and_says_so(self):
        got = _classified("TATASTEEL", "")
        assert got.sector == "Metals & Mining"
        assert got.sector_source == "nse"
        assert got.sector_ref and got.sector_ref.startswith("nse_nifty500:")
        assert got.sector_conflict is None

    def test_the_unclassified_sentinel_counts_as_blank(self):
        # `to_holding()` substitutes this word for a missing sector, so a row
        # that has been through it arrives carrying it.
        assert _classified("TATASTEEL", "unclassified").sector_source == "nse"

    def test_a_supplied_sector_is_never_overwritten(self):
        got = _classified("LT", "CAPITAL GOODS")
        assert got.sector == "CAPITAL GOODS"          # exactly as imported
        assert got.sector_source == "supplied"

    def test_a_disagreement_is_preserved_not_resolved(self):
        got = _classified("LT", "CAPITAL GOODS")
        assert got.sector_conflict == "Construction"
        assert got.sector == "CAPITAL GOODS"

    def test_agreement_is_not_recorded_as_a_conflict(self):
        got = _classified("HDFCBANK", "financial services")   # case differs
        assert got.sector_conflict is None
        assert got.sector == "financial services"

    def test_a_symbol_nse_does_not_list_stays_blank(self):
        got = _classified("NOTLISTEDXYZ", "")
        assert got.sector in (None, "")
        assert got.sector_source is None
        assert got.sector_ref is None


def test_classification_without_reference_data_changes_nothing(monkeypatch):
    """Cache-only: with no reference data, rows pass through untouched."""
    import seraph.ingestion.nse_sectors as ns
    monkeypatch.setattr(ns, "industry_map",
                        lambda **kw: dict(available=False, industries={},
                                          count=0, detail="no cache"))
    rows = [_row("TATASTEEL", "")]
    got = classify_sectors(rows)
    assert got[0].sector_source is None
    assert got[0].sector in (None, "")


def test_classification_does_not_mutate_its_input():
    rows = [_row("TATASTEEL", "")]
    classify_sectors(rows)
    assert rows[0].sector_source is None


# --------------------------------------------------------------------------
# provenance survives a save and a restart
# --------------------------------------------------------------------------
def _store(tmp_path):
    from seraph.dashboard import workspace_service as svc
    bundle = svc.stores()
    reg = bundle["registry"]
    principal = svc.demo_principal("regulator", reg=reg)
    return WorkspaceStore(tmp_path / "ws.sqlite", registry=reg), principal


CSV = ("symbol,quantity,value,sector\n"
       "TATASTEEL,150,25150.50,\n"
       "LT,120,437640.00,CAPITAL GOODS\n")


@pytest.mark.skipif(
    not Path("artefacts/nse_reference/ind_nifty500list.csv").exists(),
    reason="no cached NSE constituent list; classification is cache-only")
def test_what_the_preview_showed_is_what_gets_saved(tmp_path):
    store, principal = _store(tmp_path)
    pid = store.create_portfolio(
        principal, name="p" + uuid.uuid4().hex[:6])["portfolio_id"]

    preview = store.preview_import(principal, pid, CSV, source_name="p.csv")
    shown = {r.symbol: (r.sector, r.sector_source, r.sector_conflict)
             for r in preview.accepted}
    store.commit_import(principal, pid, preview, CSV,
                        effective_at="2026-10-26T12:00:00+05:30")

    # A FRESH store object on the same file is what a restart looks like.
    reopened = WorkspaceStore(tmp_path / "ws.sqlite", registry=store.registry)
    held = reopened.current_holdings(principal, pid)
    saved = {h["symbol"]: (h["sector"], h["sector_source"],
                           h["sector_conflict"]) for h in held["holdings"]}
    assert saved == shown


@pytest.mark.skipif(
    not Path("artefacts/nse_reference/ind_nifty500list.csv").exists(),
    reason="no cached NSE constituent list; classification is cache-only")
def test_a_conflict_is_still_visible_after_a_restart(tmp_path):
    store, principal = _store(tmp_path)
    pid = store.create_portfolio(
        principal, name="p" + uuid.uuid4().hex[:6])["portfolio_id"]
    preview = store.preview_import(principal, pid, CSV, source_name="p.csv")
    store.commit_import(principal, pid, preview, CSV,
                        effective_at="2026-10-26T12:00:00+05:30")

    reopened = WorkspaceStore(tmp_path / "ws.sqlite", registry=store.registry)
    rows = {h["symbol"]: h
            for h in reopened.current_holdings(principal, pid)["holdings"]}
    assert rows["LT"]["sector"] == "CAPITAL GOODS"
    assert rows["LT"]["sector_conflict"] == "Construction"


def test_an_older_database_gains_the_columns_without_losing_rows(tmp_path):
    """ALTER TABLE ADD COLUMN on a store written before provenance existed."""
    import sqlite3

    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE holdings_snapshots (snapshot_id TEXT PRIMARY KEY);
        CREATE TABLE holding_rows (
            snapshot_id TEXT NOT NULL, symbol TEXT NOT NULL, isin TEXT,
            quantity REAL, value REAL, price REAL, currency TEXT NOT NULL,
            sector TEXT, cash INTEGER NOT NULL, account TEXT,
            PRIMARY KEY(snapshot_id, symbol));
        INSERT INTO holdings_snapshots VALUES ('snp_1');
        INSERT INTO holding_rows VALUES
            ('snp_1','TATASTEEL',NULL,150,25150.5,NULL,'INR','Metals',0,NULL);
    """)
    db.commit()
    db.close()

    from seraph.dashboard import workspace_service as svc
    WorkspaceStore(path, registry=svc.stores()["registry"])

    db = sqlite3.connect(path)
    cols = {r[1] for r in db.execute("PRAGMA table_info(holding_rows)")}
    assert {"sector_source", "sector_ref", "sector_conflict"} <= cols
    row = db.execute("SELECT symbol,quantity,value,sector,sector_source "
                     "FROM holding_rows").fetchone()
    db.close()
    # The row survives untouched, and its provenance is NULL — which reads
    # correctly as "nobody recorded where this sector came from".
    assert row == ("TATASTEEL", 150.0, 25150.5, "Metals", None)


# --------------------------------------------------------------------------
# NSE industries are not FR14 detectors
# --------------------------------------------------------------------------
def test_an_nse_industry_is_never_treated_as_an_fr14_detector():
    """Rule 7. The two vocabularies must not be confused.

    `docs/FR14-PORTFOLIO-TAXONOMY.md` measures what happens if they are:
    an industry-keyed map would flag 174 symbols where the detectors measure
    22, and would make `steel` and `aluminium` indistinguishable because both
    sit in `Metals & Mining`.
    """
    from seraph.ingestion.hawkes_universe import TARIFF_SECTOR_BASKET
    from seraph.ingestion.nse_sectors import industry_map

    loaded = industry_map(allow_network=False)
    if not loaded["available"]:
        pytest.skip("no cached NSE constituent list")
    industries = set(loaded["industries"].values())
    detectors = set(TARIFF_SECTOR_BASKET)
    assert not (industries & detectors), (
        "an NSE industry name collides with an FR14 detector name; the two "
        "taxonomies must stay separable")


def test_classification_writes_nothing_an_fr14_flag_reads():
    """The classifier records a sector. It must not record a detector."""
    from seraph.ingestion.hawkes_universe import TARIFF_SECTOR_BASKET

    got = _classified("TATASTEEL", "")
    # TATASTEEL IS in the `steel` basket, so this is the row most likely to
    # get the two confused. Its saved sector must be NSE's industry.
    assert "TATASTEEL" in TARIFF_SECTOR_BASKET["steel"]
    assert got.sector != "steel"
    assert got.sector_source in (None, "nse")


# --------------------------------------------------------------------------
# the PDF is actually reachable
# --------------------------------------------------------------------------
def test_the_file_input_accepts_pdf():
    html = WORKSPACE_UI.read_text(encoding="utf-8")
    assert 'accept=".csv,.json,.pdf"' in html


def test_a_pdf_is_read_as_bytes_not_text():
    """`readAsText` mangles a PDF at the first non-UTF-8 byte."""
    js = VIEWS.read_text(encoding="utf-8")
    assert "readAsDataURL" in js
    assert "application/pdf" in js


def test_the_real_filename_is_sent():
    js = VIEWS.read_text(encoding="utf-8")
    assert "picked.args.source_name = node.files[0].name" in js


def test_dispatch_converts_a_pdf_before_previewing():
    from seraph.dashboard.console_backend import _workflow  # noqa: F401
    source = Path("seraph/dashboard/console_backend.py").read_text(
        encoding="utf-8")
    assert "def holdings_body(event)" in source
    assert "data:application/pdf;base64," in source
    # both paths must use the SAME conversion, or commit's hash check fails
    assert source.count("holdings_body(event)") >= 2


@pytest.mark.parametrize("body,expected", [
    ("data:application/pdf;base64,bm90YXBkZg==", "could not be read as a PDF"),
    ("", "upload"),
])
def test_an_unreadable_pdf_is_refused_as_a_readable_error(body, expected):
    """It must raise ValueError: the console catches those and shows them.

    A raw exception out of the PDF library is not in the set `_handle`
    catches, so an unreadable upload would take the page down instead of
    reporting itself.
    """
    from seraph.dashboard.console_backend import _workflow

    with pytest.raises(ValueError) as exc:
        _workflow({"date": "2026-10-26"}, "regulator",
                  dict(id="x", op="ws_preview", portfolio_id="pf_x",
                       body=body, source_name="broken.pdf"), store=None)
    assert expected in str(exc.value)
