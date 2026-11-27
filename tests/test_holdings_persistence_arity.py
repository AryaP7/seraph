# C11 — holdings persistence: the import round trip, and INSERT/schema arity.
"""The defect: every holdings import failed.

`holding_rows` gained three sector-provenance columns (`sector_source`,
`sector_ref`, `sector_conflict`) in both the `CREATE TABLE` and an
`ALTER TABLE` migration for existing stores. The writer was not updated and
still read:

    INSERT INTO holding_rows VALUES (?,?,?,?,?,?,?,?,?,?)

Ten positional values against a thirteen-column table, so SQLite refused
every insert with `table holding_rows has 13 columns but 10 values were
supplied`, on fresh stores and migrated ones alike. Saving a portfolio — the
whole of FR43/FR47/FR49 — was broken, and `verify_functional_completion.py`
reported `durable role workflows` as the one failing journey.

The existing portfolio suite *did* cover this; it simply had not been run
since the columns landed. So the lesson pinned here is not "add a test for
`holding_rows`" but "a positional INSERT silently becomes wrong the moment
its table grows". `test_every_positional_insert_matches_its_table` therefore
checks the whole class against the live schema rather than this one
statement, and will fail for the next table that grows under a bare
`VALUES (...)` list.

The round-trip test covers the second half of the defect: the three columns
existed so an unclassified sector could not be mistaken for a verified one,
and the reader was dropping them, so that distinction never reached the UI.
"""
import re
import sqlite3

import pytest

from seraph.decision_support.workspace import WorkspaceStore, parse_holdings
from seraph.identity.registry import IdentityRegistry

# RELIANCE arrives with no sector; TCS arrives with one. After enrichment the
# first may be filled from NSE reference data, the second must never be
# overwritten.
CSV = (
    "symbol,qty,price,sector\n"
    "RELIANCE,10,2800,\n"
    "TCS,5,3600,Information Technology\n"
)


@pytest.fixture
def owner(tmp_path):
    """A real registry, a real store, a real principal. Disposable."""
    registry = IdentityRegistry(tmp_path / "identity.sqlite")
    workspace = WorkspaceStore(tmp_path / "workspace.sqlite", registry)
    registry.add_organisation("org_home", "Household", "retail_household")
    user = registry.upsert_user(provider_subject="s1",
                                issuer="https://idp.test")
    registry.add_membership(user.user_id, "org_home")
    registry.grant(user.user_id, "org_home", "retail", granted_by="admin")
    principal = registry.resolve(
        registry.open_session(user.user_id).session_id)
    return workspace, principal


# ------------------------------------------------------- the round trip

def test_an_import_commits_and_reads_back(owner):
    """The defect, directly: this raised OperationalError for every file."""
    workspace, principal = owner
    book = workspace.create_portfolio(principal, name="Main")
    preview = workspace.preview_import(principal, book["portfolio_id"], CSV,
                                       source_name="holdings.csv")
    assert len(preview.accepted) == 2 and not preview.rejected

    saved = workspace.commit_import(
        principal, book["portfolio_id"], preview, CSV,
        effective_at="2026-10-23T15:30:00+05:30")
    assert saved["rows"] == 2

    loaded = workspace.holdings_as_of(principal, book["portfolio_id"],
                                      "2026-10-24T15:30:00+05:30")
    assert [h["symbol"] for h in loaded["holdings"]] == ["RELIANCE", "TCS"]
    assert loaded["total_value"] == pytest.approx(28000.0 + 18000.0)


def test_the_reader_returns_sector_provenance(owner):
    """The three columns exist to separate 'verified' from 'nobody said'."""
    workspace, principal = owner
    book = workspace.create_portfolio(principal, name="Main")
    preview = workspace.preview_import(principal, book["portfolio_id"], CSV,
                                       source_name="holdings.csv")
    workspace.commit_import(principal, book["portfolio_id"], preview, CSV,
                            effective_at="2026-10-23T15:30:00+05:30")

    rows = {h["symbol"]: h for h in workspace.holdings_as_of(
        principal, book["portfolio_id"],
        "2026-10-24T15:30:00+05:30")["holdings"]}

    for symbol in ("RELIANCE", "TCS"):
        for field in ("sector_source", "sector_ref", "sector_conflict"):
            assert field in rows[symbol], (
                f"{field} never reaches the reader, so a classified holding "
                f"is indistinguishable from an unclassified one")

    # A supplied sector is never overwritten, whatever reference data says.
    assert rows["TCS"]["sector"] == "Information Technology"
    if rows["TCS"]["sector_source"] is not None:
        assert rows["TCS"]["sector_source"] == "supplied"
    # Without cached NSE reference data nothing is classified, and that reads
    # correctly as "nobody recorded a source" rather than as a verified call.
    assert rows["RELIANCE"]["sector_source"] in (None, "nse")


def test_the_original_upload_bytes_survive_the_commit(owner):
    """FR49: a disputed import must be re-readable exactly as uploaded."""
    workspace, principal = owner
    book = workspace.create_portfolio(principal, name="Main")
    preview = workspace.preview_import(principal, book["portfolio_id"], CSV,
                                       source_name="holdings.csv")
    saved = workspace.commit_import(
        principal, book["portfolio_id"], preview, CSV,
        effective_at="2026-10-23T15:30:00+05:30")
    assert workspace.original_import(
        principal, saved["import_id"]) == CSV.encode("utf-8")


# ------------------------------------------- the class of defect, generally

_POSITIONAL = re.compile(
    r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+(\w+)\s+VALUES\s*\(([^)]*)\)",
    re.IGNORECASE)


def test_every_positional_insert_matches_its_table(tmp_path):
    """A bare `VALUES (...)` list must have exactly one slot per column.

    This is the check that would have caught the defect the moment the
    columns landed, without anyone thinking about `holding_rows`.
    """
    import inspect

    from seraph.decision_support import workspace as module

    IdentityRegistry(tmp_path / "identity.sqlite")
    registry = IdentityRegistry(tmp_path / "identity.sqlite")
    WorkspaceStore(tmp_path / "workspace.sqlite", registry)

    db = sqlite3.connect(tmp_path / "workspace.sqlite")
    columns = {
        row[0]: len(db.execute(f"PRAGMA table_info({row[0]})").fetchall())
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")
    }

    source = inspect.getsource(module)
    checked, problems = 0, []
    for table, slots in _POSITIONAL.findall(source):
        if table not in columns:
            continue
        supplied = len([p for p in slots.split(",") if p.strip()])
        checked += 1
        if supplied != columns[table]:
            problems.append(
                f"INSERT INTO {table} VALUES supplies {supplied} value(s) but "
                f"{table} has {columns[table]} column(s) — name the columns "
                f"explicitly so the next added column cannot break it")

    assert checked, "no positional INSERT found; has the regex drifted?"
    assert problems == [], "\n".join(problems)


def test_holding_rows_is_written_by_name_not_position():
    """The specific statement, pinned: growth must not break it again."""
    import inspect

    from seraph.decision_support import workspace as module

    # The statement is built from adjacent string literals, so quotes and
    # newlines sit between the table name and what follows it.
    source = inspect.getsource(module)
    inserts = [m for m in re.finditer(
        r"INSERT INTO holding_rows['\"\s]*(\(|VALUES)", source)]
    assert inserts, "no INSERT INTO holding_rows found at all"
    for match in inserts:
        assert match.group(1) == "(", (
            "holding_rows is written positionally again; it has thirteen "
            "columns and three of them were added after the writer was "
            "first written")
