# C12 — Workspace payload adapters (FR39-FR42).
"""Read-only feeds for the three added workspaces. Nothing here computes.

This module is **additive**. It is imported from one guarded line in
`redesign/app.py` and from nothing else, it writes nothing anywhere, and
every section is independently isolated: a section that cannot be built
returns `available: False` with the reason, so one broken store cannot take
a workspace down and no workspace can take the fourteen-view console down.

What it reads, and what each thing actually is
---------------------------------------------
* `artefacts/research_atlas/` — spectra and the Hamilton regime history,
  pre-computed read-only by `scripts/build_research_atlas.py`. The Lab draws
  these. Absent atlas → the Lab says it has not been built.
* The news SQLite store — `stories`, `syndication_rebuilds`, `sources`,
  `document_states`. Clusters here are the acquisition layer's **existing**
  syndication groups (`seraph.news.model.syndication_key`), not a new
  similarity model. Nothing in this file claims semantic grouping.
* `seraph.news.registry` master data — 58 curated entities, 19 places with
  real coordinates, and `origin_of(source_id)`, which carries the
  jurisdiction basis for a source. Geography comes from there and from
  nowhere else.
* `artefacts/nse_reference/ind_nifty500list.csv` — NSE's own published
  industry classification, used to colour spectral loadings by sector.
* The archived point for the CSRS gauge.

Three rules this file keeps
---------------------------
1. **No value is invented.** Where a thing is unavailable the caller is told
   so by name; `None` is never replaced by zero, and a withheld composite is
   never rendered as 0.0.
2. **Display rights are enforced, not assumed.** A story body is only ever
   carried when its source permits `display`
   (`seraph.news.model.Source.permits`). For the rest only headline, link,
   timestamps and hash travel — which is exactly what sources like the RBI
   grant (see DR-10).
3. **Derived relationships say how they were derived.** An entity attached
   to a cluster carries `basis: "registry name match in headline"`; a place
   attached to a source carries the registry's own basis string. Neither is
   a measurement and neither is labelled as one.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ATLAS_DIR = ROOT / "artefacts" / "research_atlas"
NIFTY_CSV = ROOT / "artefacts" / "nse_reference" / "ind_nifty500list.csv"

#: Clusters carried to the client. The store holds thousands of syndication
#: groups; the Feed shows the ones with the most independent coverage first
#: and says how many exist in total, rather than shipping the whole corpus
#: through a component payload on every rerun.
CLUSTER_LIMIT = 96
#: Stories carried per cluster. The count is always the true count.
STORIES_PER_CLUSTER = 6
#: Characters of body text carried for a source that permits display. One
#: document in this corpus is 200,000 characters and the mean is 2,619, so
#: an untruncated extract put 2.2 MB of prose into a payload that crosses to
#: the component on every rerun. The link to the original is always carried,
#: and a truncated extract says so.
BODY_CHARS = 520
#: Target points for the full Hamilton timeline. 5,156 sessions is more than
#: a 1200px chart can resolve, so it is strided for the overview and kept at
#: full resolution only inside the landmark windows the Lab lets you open.
HAMILTON_POINTS = 900
#: Sessions either side of a landmark kept unstrided.
HAMILTON_WINDOW = 130

#: Model internals stay out of the retail role, matching the existing
#: console: `component_views` withholds pillar detail there too. News and
#: geography are not model internals, so those workspaces stay open.
_INTERNALS_ROLES = ("institutional", "regulator")


# ==========================================================================
# the research atlas
# ==========================================================================
def _atlas(role: str) -> dict:
    if role not in _INTERNALS_ROLES:
        return dict(available=False, withheld=True,
                    reason="Model internals are not supplied to this role. "
                           "The Research Lab shows fitted pillar interiors, "
                           "which the retail view withholds by design.")
    index = ATLAS_DIR / "index.json"
    if not index.exists():
        return dict(available=False, reason=(
            "The research atlas has not been built on this machine. "
            "`python scripts/build_research_atlas.py` reads daily_prices, "
            "universe_snapshots and hamilton_output read-only and writes "
            "artefacts/research_atlas/."))
    try:
        meta = json.loads(index.read_text(encoding="utf-8"))
        evolution = json.loads(
            (ATLAS_DIR / "spectral_evolution.json").read_text(encoding="utf-8"))
        spectra = {}
        for mark in meta.get("landmarks") or ():
            path = ATLAS_DIR / f"spectrum-{mark['key']}.json"
            if path.exists():
                spectra[mark["key"]] = json.loads(path.read_text(encoding="utf-8"))
        hamilton = _hamilton(meta)
    except (OSError, ValueError, KeyError) as exc:
        return dict(available=False,
                    reason=f"the atlas could not be read: "
                           f"{type(exc).__name__}: {exc}")

    sectors = _sectors()
    for spec in spectra.values():
        for row in spec.get("leading_loadings") or ():
            row["sector"] = sectors.get(row["symbol"])
        spec["sector_mass"] = _sector_mass(spec, sectors)
    return dict(available=True, landmarks=meta.get("landmarks") or [],
                provenance=meta.get("provenance") or {},
                evolution=_evolution_columns(evolution.get("series") or []),
                evolution_stride=evolution.get("stride"),
                spectra=spectra, hamilton=hamilton,
                sector_coverage=len(sectors))


def _hamilton(meta: dict) -> dict:
    """The regime history: strided overall, full inside landmark windows."""
    path = ATLAS_DIR / "hamilton_regimes.json"
    if not path.exists():
        return dict(available=False,
                    reason="hamilton_regimes.json is not in the atlas")
    rows = json.loads(path.read_text(encoding="utf-8")).get("rows") or []
    if not rows:
        return dict(available=False, reason="hamilton_output exported 0 rows")
    stride = max(1, len(rows) // HAMILTON_POINTS)
    index = {r["date"]: i for i, r in enumerate(rows)}
    windows = {}
    for mark in meta.get("landmarks") or ():
        at = index.get(mark["date"])
        if at is None:
            # The Hamilton series and the price panel close on different
            # days, so a landmark can legitimately miss. Take the nearest
            # earlier session rather than dropping the window.
            earlier = [i for d, i in index.items() if d <= mark["date"]]
            at = max(earlier) if earlier else None
        if at is None:
            continue
        lo = max(0, at - HAMILTON_WINDOW)
        windows[mark["key"]] = dict(
            at=rows[at]["date"],
            series=_columns(rows[lo:at + HAMILTON_WINDOW + 1]))
    return dict(available=True, stride=stride, total=len(rows),
                span=[rows[0]["date"], rows[-1]["date"]],
                series=_columns(rows[::stride]), windows=windows,
                constant=_constant_fields(rows))


def _constant_fields(rows) -> dict:
    """Which exported columns never vary, and what value they are stuck at.

    This exists because `hamilton_output` in this installation holds 5,156
    rows whose **covariates** (AR_t, BAS_t, RV) are genuinely computed and
    all distinct, while every **regime** column is a single constant:
    xi = (1, 0, 0) on every session, with p_hat_22, p_hat_33, lsd_t, both
    half-lives and the uncertainty all exactly 0.

    A column like that is an unpopulated column, not a fitted result, and a
    chart drawn from it would show a market that was calm for twenty-one
    years including October 2008 and March 2020. So the degeneracy is
    detected here and reported on the surface rather than plotted. The
    archived 2020 replay does carry a real posterior; that is a different
    execution path and is shown separately and labelled as such.
    """
    out = {}
    probe = dict(xi1=lambda r: (r.get("xi") or [None])[0],
                 xi2=lambda r: (r.get("xi") or [None, None])[1],
                 xi3=lambda r: (r.get("xi") or [None, None, None])[2])
    for field in _HAMILTON_FIELDS:
        probe[field] = (lambda f: lambda r: r.get(f))(field)
    for name, get in probe.items():
        values = {get(r) for r in rows}
        if len(values) == 1:
            only = next(iter(values))
            out[name] = only
    return out


#: Fields carried to the client, in the order the Lab plots them.
_HAMILTON_FIELDS = ("lsd", "p22", "p33", "tau_stressed", "tau_crisis",
                    "uncertainty", "ar", "bas", "rv")


def _evolution_columns(rows) -> dict:
    """The strided spectral series as parallel arrays, same reason as above."""
    keys = ("n", "q", "lam1_share", "f_t", "k_above", "signal_mass",
            "lambda_plus")
    out = dict(date=[r["date"] for r in rows])
    for key in keys:
        out[key] = [r.get(key) for r in rows]
    return out


def _columns(rows) -> dict:
    """Row dicts -> parallel arrays, rounded.

    5,156 sessions as row objects is a megabyte of repeated key names in a
    payload that crosses to the component on every rerun. Columnar with
    6-decimal rounding is the same series at about a fifth the size, and a
    chart consumes arrays anyway. `None` stays `None` — a missing regime
    probability is not a zero one.
    """
    def r(v):
        return None if v is None else round(float(v), 6)
    out = dict(date=[x["date"] for x in rows],
               xi1=[r((x.get("xi") or [None, None, None])[0]) for x in rows],
               xi2=[r((x.get("xi") or [None, None, None])[1]) for x in rows],
               xi3=[r((x.get("xi") or [None, None, None])[2]) for x in rows])
    for field in _HAMILTON_FIELDS:
        out[field] = [r(x.get(field)) for x in rows]
    return out


def _tape() -> dict:
    """Real closes for the console's market tape, or an honest absence.

    Replaces a hardcoded JavaScript array — `["NIFTY 50","24,812.30",-0.34]`
    and five more — that was stamped FABRICATED PREVIEW and shown on every
    page of the application. Built offline by
    `scripts/build_research_atlas.py` from `daily_prices`.
    """
    path = ATLAS_DIR / "market_tape.json"
    if not path.exists():
        return dict(available=False, reason=(
            "the market tape has not been built; run "
            "scripts/build_research_atlas.py"))
    try:
        tape = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return dict(available=False, reason=f"{type(exc).__name__}: {exc}")
    tape["available"] = bool(tape.get("rows"))
    return tape


#: Historical portfolio stress, built offline by
#: `scripts/build_portfolio_stress.py` from the EOD2 CSVs in this
#: repository. No database and no network are involved at any point.
STRESS_FILE = ROOT / "artefacts" / "portfolio_stress" / "windows.json"


def _stress() -> dict:
    """Past stress windows and per-instrument paths through them.

    Carried whole so the Tools panel can weight a portfolio the moment it
    is entered, with no round trip: the point of the surface is that a
    viewer types holdings and sees the answer, and a rerun between the two
    turns that into a wait.

    Everything here is a record of what already happened. The caveat
    travels with the data rather than being left to the renderer.
    """
    if not STRESS_FILE.exists():
        return dict(available=False, reason=(
            "historical stress has not been built; run "
            "`python scripts/build_portfolio_stress.py`, which reads the "
            "price files in this repository and needs no database"))
    try:
        body = json.loads(STRESS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return dict(available=False,
                    reason=f"{type(exc).__name__}: {exc}")
    body["available"] = bool(body.get("windows"))
    return body


def _sectors() -> dict:
    """NSE's published industry per symbol, or an empty map.

    This is the exchange's own classification, read from the reference CSV —
    not a sector model and not a guess from the company name.
    """
    if not NIFTY_CSV.exists():
        return {}
    try:
        with NIFTY_CSV.open(encoding="utf-8-sig", newline="") as fh:
            return {(r.get("Symbol") or "").strip(): (r.get("Industry") or "").strip()
                    for r in csv.DictReader(fh) if (r.get("Symbol") or "").strip()}
    except (OSError, ValueError):
        return {}


def _reference() -> dict:
    """NSE's published constituent list, for the holdings editor.

    The Tools page asked users to paste JSON partly because nothing on the
    client knew what a valid symbol or sector was. This is the exchange's
    own `ind_nifty500list.csv` — company name, symbol and industry — so the
    editor can offer real lookup and fill the sector from the symbol
    instead of asking a person to type a category correctly.
    """
    if not NIFTY_CSV.exists():
        return dict(available=False,
                    reason="ind_nifty500list.csv is not in artefacts/")
    try:
        rows, sectors = [], set()
        with NIFTY_CSV.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                symbol = (r.get("Symbol") or "").strip()
                if not symbol:
                    continue
                industry = (r.get("Industry") or "").strip()
                rows.append(dict(symbol=symbol,
                                 name=(r.get("Company Name") or "").strip(),
                                 sector=industry))
                if industry:
                    sectors.add(industry)
        return dict(available=True, symbols=rows,
                    sectors=sorted(sectors), source="NSE Nifty 500 list")
    except (OSError, ValueError) as exc:
        return dict(available=False,
                    reason=f"{type(exc).__name__}: {exc}")


def _sector_mass(spec: dict, sectors: dict) -> list:
    """How the leading mode's mass divides across NSE industries.

    Over the 25 carried loadings only, which is stated on the surface that
    draws it: this is the composition of the top of the leading eigenvector,
    not of the whole vector.
    """
    out: dict = {}
    for row in spec.get("leading_loadings") or ():
        name = sectors.get(row["symbol"]) or "Unclassified"
        out[name] = out.get(name, 0.0) + float(row.get("share") or 0.0)
    return sorted(({"sector": k, "share": round(v, 6)} for k, v in out.items()),
                  key=lambda r: -r["share"])


# ==========================================================================
# the intelligence feed
# ==========================================================================
def _connect(path: Path) -> sqlite3.Connection:
    """Read-only, by URI. The console must never be able to write this store."""
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True,
                          timeout=5.0)
    con.row_factory = sqlite3.Row
    return con


def _feed(news_path, master) -> dict:
    path = Path(news_path)
    if not path.exists():
        return dict(available=False,
                    reason=f"no news store at {path}")
    try:
        con = _connect(path)
    except sqlite3.Error as exc:
        return dict(available=False,
                    reason=f"the news store could not be opened read-only: {exc}")
    try:
        sources = _sources(con, master, _place_table(master))
        # The entity scan runs FIRST because its by-product -- which
        # syndication groups actually name a registry entity -- is one of
        # the rankings `_clusters` selects on. Without it the carried
        # clusters were ranked only by corroboration, volume and recency,
        # all three of which are dominated by the trade register, and the
        # entity surfaces had almost nothing to show despite 52 of the 58
        # registry entities appearing in the corpus.
        entities = _entity_index(con, master, sources)
        clusters = _clusters(con, sources, master,
                             entities.get("cluster_ids") or ())
        return dict(
            available=True,
            sources=sorted(sources.values(), key=lambda s: -s["stories"]),
            clusters=clusters["rows"],
            totals=clusters["totals"],
            daily=_daily(con),
            entities=entities,
            store=str(path.name))
    except sqlite3.Error as exc:
        return dict(available=False,
                    reason=f"the news store could not be read: {exc}")
    finally:
        con.close()


def _place_table(master) -> dict:
    """`place_id` -> the registry's own Place record.

    `MasterData.resolve_place` is a *mention* resolver — it answers "what
    does this string refer to" and returns a Resolution, not a Place — and
    `place_of` returns an id. Neither is a lookup, so the table is built
    here from the registry's own collection.
    """
    try:
        rows = (master.places.values() if isinstance(master.places, dict)
                else master.places)
        return {p.place_id: p for p in rows}
    except Exception:                                          # noqa: BLE001
        return {}


def _sources(con, master, place_table) -> dict:
    """The source registry, with its declared rights and its jurisdiction."""
    counts = {r["source_id"]: r["n"] for r in con.execute(
        "SELECT source_id, count(*) AS n FROM stories GROUP BY source_id")}
    out = {}
    for row in con.execute("SELECT source_id, payload FROM sources"):
        sid = row["source_id"]
        try:
            spec = json.loads(row["payload"])
        except ValueError:
            spec = {}
        origin = None
        try:
            origin = master.origin_of(sid) if master is not None else None
        except Exception:                                      # noqa: BLE001
            origin = None
        place = None
        if origin:
            rec = place_table.get(origin.get("place_id"))
            if rec is not None:
                place = dict(place_id=rec.place_id, name=rec.name,
                             kind=rec.kind, iso=rec.iso_code,
                             lat=rec.lat, lon=rec.lon,
                             basis=origin.get("basis"))
            else:
                # Known jurisdiction, unknown coordinates. Carried so the
                # source is still attributed, and the command centre lists
                # it as unplaced rather than dropping it on the floor.
                place = dict(place_id=origin.get("place_id"),
                             basis=origin.get("basis"))
        out[sid] = dict(
            source_id=sid, provider=spec.get("provider") or sid,
            kind=spec.get("kind") or "unknown",
            topics=list(spec.get("topic_coverage") or ()),
            stories=int(counts.get(sid, 0)),
            display_permitted=_permits(spec, "display"),
            redistribute_permitted=_permits(spec, "redistribute"),
            rights_reviewed=bool(spec.get("permissions") is not None
                                 and spec.get("rights_reviewed_by")),
            poll_minutes=spec.get("poll_interval_minutes"),
            place=place)
    return out


def _permits(spec: dict, use: str) -> bool:
    """`Source.permits`, over the stored registration payload.

    Deliberately the same precedence the model uses: an explicit permission
    list wins, and without one `store`/`display` fall back to
    `may_store_full_text` — never to True.
    """
    perms = spec.get("permissions")
    if perms is not None:
        return use in perms
    if use in ("fetch", "process"):
        return True
    if use in ("store", "display"):
        return bool(spec.get("may_store_full_text"))
    return False


def _clusters(con, sources, master, entity_groups=()) -> dict:
    """Syndication groups, most independently-covered first.

    The group is the acquisition layer's own, with `syndication_rebuilds`
    taking precedence where a group was recomputed under a newer key
    version — which is the corrected grouping, held beside the immutable
    record rather than over it.
    """
    totals = dict(
        stories=con.execute("SELECT count(*) FROM stories").fetchone()[0],
        clusters=con.execute(
            "SELECT count(*) FROM (SELECT COALESCE(r.syndication_group, "
            "s.syndication_group) g FROM stories s LEFT JOIN "
            "syndication_rebuilds r ON r.story_id = s.story_id "
            "WHERE g IS NOT NULL GROUP BY g)").fetchone()[0],
        sources=len(sources),
        span=list(con.execute(
            "SELECT min(first_seen_at), max(first_seen_at) FROM stories"
        ).fetchone()),
        revisions=con.execute(
            "SELECT count(*) FROM document_states WHERE sequence > 1"
        ).fetchone()[0])

    # Three rankings, unioned. Ranking by independent sources alone filled
    # the whole Feed with anti-dumping notices, because the one source class
    # that syndicates heavily in this corpus is the trade register: 140
    # clusters of the same shape is a sorting artefact, not an intelligence
    # picture. Corroboration, volume and recency each surface a different
    # kind of story, so all three get a share and the Feed can be filtered
    # back down by whichever the reader cares about.
    base = ("WITH eff AS (SELECT s.story_id, s.source_id, s.first_seen_at, "
            "  COALESCE(r.syndication_group, s.syndication_group) AS grp "
            "  FROM stories s LEFT JOIN syndication_rebuilds r "
            "  ON r.story_id = s.story_id) "
            "SELECT grp, count(*) AS n, count(DISTINCT source_id) AS srcs, "
            "  min(first_seen_at) AS first_seen, max(first_seen_at) AS last_seen "
            "FROM eff WHERE grp IS NOT NULL GROUP BY grp ORDER BY ")
    share = CLUSTER_LIMIT // 4
    heads, seen = [], set()

    # Named entities first: a cluster that names an institution the registry
    # knows is the one a reader is most likely to be investigating, and it
    # is the only ranking that reaches the corporate-announcement corpus,
    # which the other three never surface.
    groups = list(entity_groups)
    if groups:
        marks = ",".join("?" * min(len(groups), 400))
        for row in con.execute(
                base.replace("WHERE grp IS NOT NULL",
                             f"WHERE grp IS NOT NULL AND grp IN ({marks})")
                + "n DESC, srcs DESC, last_seen DESC LIMIT ?",
                (*groups[:400], share + 6)).fetchall():
            if row["grp"] in seen:
                continue
            seen.add(row["grp"])
            heads.append(("named entity", row))

    for rank, order in (("corroborated", "srcs DESC, n DESC, last_seen DESC"),
                        ("volume", "n DESC, last_seen DESC"),
                        ("recent", "last_seen DESC")):
        for row in con.execute(base + order + " LIMIT ?",
                               (share + 8,)).fetchall():
            if row["grp"] in seen:
                continue
            seen.add(row["grp"])
            heads.append((rank, row))
    heads = heads[:CLUSTER_LIMIT]

    rows = []
    for rank, head in heads:
        stories = con.execute(
            "WITH eff AS (SELECT s.*, COALESCE(r.syndication_group, "
            "  s.syndication_group) AS grp FROM stories s "
            "  LEFT JOIN syndication_rebuilds r ON r.story_id = s.story_id) "
            "SELECT story_id, source_id, title, url, body, first_seen_at, "
            "  published_at, corrects, retracts, language, "
            "  publication_scheduled "
            "FROM eff WHERE grp = ? ORDER BY first_seen_at DESC LIMIT ?",
            (head["grp"], STORIES_PER_CLUSTER)).fetchall()
        if not stories:
            continue
        items, kinds, topics, places = [], set(), set(), {}
        superseded = retracted = False
        for st in stories:
            src = sources.get(st["source_id"]) or {}
            kinds.add(src.get("kind") or "unknown")
            topics.update(src.get("topics") or ())
            place = src.get("place")
            if place and place.get("lat") is not None:
                places[place["place_id"]] = place
            superseded = superseded or bool(st["corrects"])
            retracted = retracted or bool(st["retracts"])
            items.append(dict(
                story_id=st["story_id"], source_id=st["source_id"],
                provider=src.get("provider") or st["source_id"],
                title=st["title"], url=st["url"],
                first_seen_at=st["first_seen_at"],
                published_at=st["published_at"],
                scheduled=bool(st["publication_scheduled"]),
                language=st["language"],
                corrects=st["corrects"], retracts=st["retracts"],
                # The licence decides this, not the renderer. Where display
                # is refused the body never leaves this function.
                body=_extract(st["body"]) if src.get("display_permitted")
                else None,
                body_truncated=bool(src.get("display_permitted")
                                    and st["body"]
                                    and len(st["body"]) > BODY_CHARS),
                body_withheld=bool(st["body"])
                and not src.get("display_permitted")))
        rows.append(dict(
            cluster_id=head["grp"], headline=items[0]["title"], rank=rank,
            stories=int(head["n"]), carried=len(items),
            independent_sources=int(head["srcs"]),
            first_seen_at=head["first_seen"], last_seen_at=head["last_seen"],
            kinds=sorted(kinds), topics=sorted(topics),
            places=list(places.values()),
            lifecycle=_lifecycle(head, superseded, retracted),
            entities=_entities_for(items, master),
            items=items))
    return dict(rows=rows, totals=totals)


def _extract(body) -> str | None:
    """A bounded extract of a body the source permits displaying."""
    if not body:
        return None
    text = " ".join(str(body).split())
    return text[:BODY_CHARS] if len(text) > BODY_CHARS else text


def _lifecycle(head, superseded: bool, retracted: bool) -> dict:
    """An observable state, with the observation that produced it.

    Nothing here assesses how an event is developing in the world. Every
    state is a fact about the record.

    `stories.corrects` is **not** an editorial correction: it holds the
    story_id of the earlier state of the same document reference, so it is
    set wherever a document changed after SERAPH first saw it — 12,879 rows
    in this corpus, exactly matching `document_states` revisions. Reading it
    as "a source issued a correction" labelled almost the whole corpus
    corrected, which was wrong about the record and flattering about the
    acquisition layer. It means revised, and it says revised.
    """
    if retracted:
        return dict(state="retracted",
                    basis="a source marked this item retracted")
    multi_day = str(head["first_seen"])[:10] != str(head["last_seen"])[:10]
    if multi_day:
        return dict(state="developing",
                    basis="filings span more than one calendar day")
    if int(head["srcs"]) > 1:
        return dict(state="corroborated",
                    basis=f"{head['srcs']} independent sources filed")
    if superseded:
        return dict(state="revised",
                    basis="a later observation superseded an earlier state "
                          "of this document")
    return dict(state="single-source", basis="one source has filed so far")


_WORD = re.compile(r"[A-Za-z0-9&.]+")


def _entities_for(items, master) -> list:
    """Curated entities whose name or alias appears in a carried headline.

    A string match, declared as one. The registry is 58 hand-entered
    entities, so this finds a named institution in a headline — it does not
    resolve references, disambiguate, or understand the sentence, and the
    `basis` it carries says exactly that.
    """
    if master is None:
        return []
    try:
        pool = (list(master.entities.values())
                if isinstance(master.entities, dict) else list(master.entities))
    except Exception:                                          # noqa: BLE001
        return []
    text = " ".join(str(it["title"] or "") for it in items).lower()
    tokens = set(_WORD.findall(text))
    found = []
    for ent in pool:
        names = [ent.name, *(ent.aliases or ())]
        hit = next((n for n in names
                    if (" " in n and n.lower() in text)
                    or (" " not in n and n.lower() in tokens)), None)
        if hit:
            found.append(dict(entity_id=ent.entity_id, name=ent.name,
                              kind=ent.kind, symbol=ent.symbol,
                              sector=ent.sector, matched=hit,
                              basis="registry name match in headline"))
    return found


def _entity_index(con, master, sources) -> dict:
    """Registry entities matched across the WHOLE corpus, not just the
    clusters the Feed happens to carry.

    Scanning only the 96 carried clusters found one entity, which says
    nothing about the corpus and everything about the ranking that chose
    those clusters. All 19,840 headlines are scanned here instead, so the
    coverage figure reported on screen is the real one: it is as valid a
    result for a curated 58-entity registry to match little of an
    announcements corpus as to match a lot, and the number is only
    informative if it is the true number.
    """
    if master is None:
        return dict(available=False, reason="the entity registry is unavailable")
    try:
        pool = (list(master.entities.values())
                if isinstance(master.entities, dict) else list(master.entities))
    except Exception:                                          # noqa: BLE001
        return dict(available=False, reason="the entity registry is unavailable")

    # name/alias -> entity, split three ways by how a match must be made.
    #
    # Single-word aliases are where a plain case-insensitive token match
    # goes wrong: the ticker alias "OIL" matched the word "Oil" in
    # "Motilal Oswal Nifty Oil & Gas ETF" and tagged an index fund as Oil
    # India Limited. A ticker is a case-bearing token, so a ticker-shaped
    # alias (all caps) is matched case-SENSITIVELY against the headline's
    # own casing, and any other single word must be at least five
    # characters. Multi-word names keep the case-insensitive phrase scan,
    # where ambiguity is not a practical risk.
    phrases, cased, words = [], {}, {}
    for ent in pool:
        for name in (ent.name, *(ent.aliases or ())):
            text = str(name).strip()
            if not text:
                continue
            if " " in text:
                phrases.append((text.lower(), name, ent))
            elif text.isupper() and len(text) >= 2:
                cased.setdefault(text, (name, ent))
            elif len(text) >= 5:
                words.setdefault(text.lower(), (name, ent))

    hits: dict = {}
    scanned = 0
    for row in con.execute(
            "SELECT s.source_id, s.title, "
            "  COALESCE(r.syndication_group, s.syndication_group) AS grp "
            "FROM stories s LEFT JOIN syndication_rebuilds r "
            "  ON r.story_id = s.story_id"):
        scanned += 1
        title = str(row["title"] or "")
        low = title.lower()
        raw_tokens = set(_WORD.findall(title))
        tokens = {t.lower() for t in raw_tokens}
        for low_name, shown, ent in phrases:
            if low_name in low:
                _record(hits, ent, shown, row, title)
        for token in raw_tokens & cased.keys():
            shown, ent = cased[token]
            _record(hits, ent, shown, row, title)
        for token in tokens & words.keys():
            shown, ent = words[token]
            _record(hits, ent, shown, row, title)

    rows = sorted(hits.values(), key=lambda r: -r["mentions"])
    cluster_ids = sorted({g for r in rows for g in r["clusters"]})
    for row in rows:
        row["clusters"] = sorted(row["clusters"])[:24]
        row["sources"] = sorted(
            ({"source_id": k, "provider": (sources.get(k) or {}).get(
                "provider", k), "mentions": v}
             for k, v in row.pop("_sources").items()),
            key=lambda r: -r["mentions"])
        row["examples"] = row["examples"][:6]
    return dict(available=True, rows=rows, scanned=scanned,
                registry_size=len(pool), matched=len(rows),
                cluster_ids=cluster_ids,
                basis="registry name or alias found in a headline, as a "
                      "string match; no reference resolution is performed. "
                      "A ticker-shaped alias must match the headline's own "
                      "capitalisation and any other single word must be at "
                      "least five characters, so that “OIL” does "
                      "not claim every headline containing “Oil”")


def _record(hits, ent, shown, row, title) -> None:
    bucket = hits.setdefault(ent.entity_id, dict(
        entity_id=ent.entity_id, name=ent.name, kind=ent.kind,
        symbol=ent.symbol, sector=ent.sector, mentions=0,
        clusters=set(), examples=[], _sources={}))
    bucket["mentions"] += 1
    bucket["matched"] = shown
    if row["grp"]:
        bucket["clusters"].add(row["grp"])
    sid = row["source_id"]
    bucket["_sources"][sid] = bucket["_sources"].get(sid, 0) + 1
    if len(bucket["examples"]) < 6:
        bucket["examples"].append(dict(title=title, source_id=sid))


def _daily(con) -> list:
    """Stories acquired per calendar day. A collection record, not an index."""
    return [dict(day=r["d"], stories=r["n"], sources=r["s"])
            for r in con.execute(
                "SELECT substr(first_seen_at,1,10) AS d, count(*) AS n, "
                "count(DISTINCT source_id) AS s FROM stories "
                "GROUP BY d ORDER BY d")]


# ==========================================================================
# the command centre
# ==========================================================================
def _command(feed: dict, master, point: dict) -> dict:
    """Geography, assembled only from the registry and the collection record.

    There is no geographic risk measurement in SERAPH, so none is shown. A
    place here carries two honest quantities: how many sources are
    registered to its jurisdiction, and how many stories those sources have
    filed. Both are facts about acquisition.
    """
    if not feed.get("available"):
        return dict(available=False,
                    reason=feed.get("reason") or "the news store is unavailable")
    places: dict = {}
    for src in feed.get("sources") or ():
        place = src.get("place")
        if not place or place.get("lat") is None:
            continue
        row = places.setdefault(place["place_id"], dict(
            place_id=place["place_id"], name=place.get("name"),
            kind=place.get("kind"), iso=place.get("iso"),
            lat=place.get("lat"), lon=place.get("lon"),
            basis=place.get("basis"), sources=[], stories=0))
        row["sources"].append(dict(source_id=src["source_id"],
                                   provider=src["provider"],
                                   kind=src["kind"], stories=src["stories"]))
        row["stories"] += int(src.get("stories") or 0)

    unplaced = [dict(source_id=s["source_id"], provider=s["provider"],
                     stories=s["stories"])
                for s in feed.get("sources") or ()
                if not (s.get("place") or {}).get("lat")]
    registry = {}
    try:
        # `MasterData.as_of` is a *filter* -- as_of(timestamp) -- not a
        # property, so reading it put "<bound method ...>" on screen and
        # calling it raised, which the enclosing except then turned into an
        # empty registry panel. The vintage field is `as_of_timestamp`, and
        # it is legitimately None for a registry with no declared vintage.
        registry = dict(
            entities=len(master.entities), places=len(master.places),
            assets=len(master.assets), edges=len(master.edges),
            as_of=getattr(master, "as_of_timestamp", None))
    except Exception:                                          # noqa: BLE001
        registry = {}
    return dict(available=True,
                places=sorted(places.values(), key=lambda r: -r["stories"]),
                unplaced=unplaced, registry=registry,
                home=dict(place_id="in", name="India", lat=22.0, lon=79.0),
                decision=point.get("evaluation_timestamp"),
                note=("Source jurisdiction and story counts only. SERAPH "
                      "measures no geographic risk, so none is drawn."))


# ==========================================================================
# the shared gauge
# ==========================================================================
def _gauge(point: dict, live_status: dict | None) -> dict:
    """What the CSRS gauge binds to, archived and live, each labelled.

    `csrs: None` is carried through as null. A withheld or absent composite
    must reach the gauge as absence, because a gauge that shows 0.0 for
    "not entitled to publish" is reporting calm where the system is in fact
    reporting nothing.
    """
    comp = dict((point or {}).get("composite") or {})
    archived = dict(
        available=comp.get("csrs") is not None,
        csrs=comp.get("csrs"), ci=[comp.get("ci_lower"), comp.get("ci_upper")],
        alert_level=comp.get("alert_level"), mask=comp.get("mask"),
        shapley=comp.get("shapley"),
        weights=comp.get("effective_weights"),
        reconciliation_mode=comp.get("reconciliation_mode"),
        variance=comp.get("variance"), xi_mode=comp.get("xi_mode"),
        weights_artefact_id=comp.get("weights_artefact_id"),
        ts=comp.get("ts"), date=(point or {}).get("date"),
        source="archived run")
    live = dict(available=False, reason="no live composite was supplied")
    if isinstance(live_status, dict) and live_status:
        value = live_status.get("csrs")
        if value is None:
            value = (live_status.get("composite") or {}).get("csrs")
        live = dict(
            available=value is not None, csrs=value,
            withheld=bool(live_status.get("withheld")
                          or live_status.get("status") == "withheld"),
            reason=(live_status.get("reason")
                    or live_status.get("detail") or ""),
            status=live_status.get("status"),
            ts=live_status.get("ts") or live_status.get("as_of"),
            source="live runtime")
    # The archived run's own pillar interiors. The 2020 replay is the only
    # place in this installation where a Hamilton regime posterior and a
    # fitted Hawkes branching ratio actually exist, so the Lab shows them
    # beside the research tables rather than leaving those pillars blank.
    pillars = {}
    for name, item in ((point or {}).get("original_pillars") or {}).items():
        pillars[name] = dict(
            value=item.get("value"), model=item.get("model"),
            origin=item.get("origin"), reason=item.get("reason"),
            score_eligible=item.get("score_eligible"),
            information_timestamp=item.get("information_timestamp"),
            detail=item.get("detail") or {})
    return dict(archived=archived, live=live, pillars=pillars,
                pillar_order=["hawkes", "rmt", "hamilton"])


# ==========================================================================
def build(*, news_path, point, role, master=None, live_status=None) -> dict:
    """Everything the three workspaces read, or the reason each is empty.

    Never raises. The caller adds this under one payload key inside its own
    `try`, so a defect here costs the three new buttons and nothing else.
    """
    try:
        if master is None:
            from seraph.news.registry import load_master_data
            master = load_master_data()[0]
    except Exception:                                          # noqa: BLE001
        master = None
    feed = _feed(news_path, master)
    return dict(
        available=True,
        role=role,
        lab=_atlas(role),
        feed=feed,
        command=_command(feed, master, point or {}),
        gauge=_gauge(point or {}, live_status),
        tape=_tape(),
        reference=_reference(),
        stress=_stress(),
        limits=[
            "SERAPH has no demonstrated predictive skill; every forecast "
            "surface here is experimental.",
            "News is flow F2 and is held apart from the pillars and the "
            "CSRS. Nothing on the Intelligence Feed enters a pillar score.",
            "Clusters are the acquisition layer's syndication groups, not a "
            "semantic model. Entity links are registry name matches in "
            "headlines.",
            "Geography is source jurisdiction and story counts. SERAPH "
            "measures no geographic risk.",
        ])
