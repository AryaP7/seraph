# C12 — Redesigned console: the host (FR39-FR49).
"""The SECOND frontend. Classic is unchanged and remains the fallback.

    .\\launch_redesign.ps1            # this app, port 8520
    .\\launch_prototype.ps1           # Classic, port 8512 — unchanged

**The console is the UI.** SERAPH's interface is the 3D console, so the
redesigned screens are entries in *its* nav — OVERVIEW, EARLY WARNING,
WORKSPACE, EVALUATION, HEALTH alongside RISK MAP, CONSOLE, SIGNAL FEED,
PILLARS, EXPOSURE, FORECASTS, TOOLS, METHOD. This module is a thin host: it
builds one payload, serves one full-bleed component, and routes the events
that come back. There is no sidebar and no second navigation, because a
second navigation is what made the product look like a tab inside something
else.

The component is **forked** into this package
(`redesign/console_component/`) so that adding nav entries cannot change
Classic. The backends are not forked: every number still comes from
`console_backend.project_run`, `dispatch`, `prediction_surface`,
`experiment_surface` and `health_surface`.

**Running both at once is safe.** `news_service.ensure_worker()` probes the OS
lock and stands aside when a supervisor already owns the store.
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from seraph.dashboard.console_backend import (
    dispatch,
    news_branch,
    project_run,
    sector_analysis,
)
from seraph.dashboard.redesign import REDESIGN_VERSION
from seraph.dashboard.redesign import component_views as V
from seraph.dashboard.redesign import component_workspace as W
from seraph.dashboard.redesign import current_session as CS
from seraph.dashboard.redesign import data, news_data
from seraph.dashboard.redesign import tokens as T
from seraph.news import NewsStore
from seraph.news.registry import load_master_data
from seraph.orchestration.prototype import clean
from seraph.orchestration.run_store import RunStore

CACHE_TTL_SECONDS = 30
NEWS_TTL_SECONDS = 30

ROLES = ("retail", "institutional", "regulator")
SECTOR_DECISION_TIME = "Selected market decision"
SECTOR_RETROSPECTIVE = "Retrospective analytical archive"
SECTOR_BASES = (SECTOR_DECISION_TIME, SECTOR_RETROSPECTIVE)
NEWS_CLOCKS = ("current_news", "historical_decision")
NEWS_LAYERS = ("off", "on")

_COMPONENT_PATH = Path(__file__).resolve().parent / "console_component"
_console = components.declare_component("seraph_redesigned_console",
                                        path=str(_COMPONENT_PATH))


# --------------------------------------------------------------------------
# cached reads
# --------------------------------------------------------------------------
@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _runs(archive_path: str):
    return [dict(id=r["id"], manifest=r["manifest"])
            for r in data.complete_runs(archive_path)]


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _bundle(archive_path: str, run_id: str, role: str):
    return data.run_bundle(archive_path, run_id, role)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _forecast():
    return data.forecast_state()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _evaluation(role: str):
    return data.evaluation_state(role)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _health():
    return data.health_state()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _acquisition(news_path: str):
    return news_data.acquisition_state(news_path)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _latest_session(live_path: str):
    """The newest readable vintage per pillar. Short TTL: the daily job can
    write a new one while the page is open."""
    return CS.latest_session(live_path)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _market_jobs():
    return data.market_jobs_state()


@st.cache_data(ttl=60, show_spinner=False)
def _workspaces(news_path: str, point: dict, role: str, live: dict) -> dict:
    """ADDED WORKSPACES: the three added workspaces' only feed.

    Additive — see `workspace_payload`. Deleting this function and the one
    guarded call in `main()` removes the workspaces entirely.

    Cached for a minute because it reads the news store and three JSON
    artefacts and is wanted on every rerun whether or not a workspace is
    open. Measured on this installation at ~0.9 s cold, which is why it is
    not rebuilt per interaction.
    """
    from seraph.dashboard.redesign import workspace_payload
    return workspace_payload.build(news_path=news_path, point=point,
                                   role=role, live_status=live)


@st.cache_data(ttl=NEWS_TTL_SECONDS, show_spinner=False)
def _news(news_path: str, point: dict, role: str, mode: str, offset: int,
          flags: dict) -> dict:
    """The F2 branch, built once per TTL.

    Measured on this installation: `project_run` is 0.2 s without the news
    store and ~50 s with it, because the aggregates describe every eligible
    event by design. `payload['news']` is written once by `news_branch` and
    read by nothing else in `project_run`, so building it separately and
    assigning it back is the same payload, not a reconstruction of one.

    The cache is NOT dropped on the component's 30-second re-projection
    timer: clearing it there would leave the console rebuilding something it
    never finishes before the next tick. The TTL is the interval instead.
    """
    store = NewsStore(Path(news_path))
    master = load_master_data()[0]
    return clean(news_branch(point, store=store, master=master, role=role,
                             news_mode=mode, news_offset=offset,
                             hawkes_sector_flags=flags))


# --------------------------------------------------------------------------
def _import_quality(body) -> list:
    """Findings the pure parser cannot make, for the import preview.

    Re-parses the uploaded text rather than reaching into the dispatcher's
    result, because `parse_holdings` is pure and cheap and the alternative is
    threading a second return value through the backend for a display
    concern.
    """
    if not body:
        return []
    try:
        from seraph.decision_support.portfolio_quality import inspect_rows, summary
        from seraph.decision_support.workspace import parse_holdings
        preview = parse_holdings(body, source_name="preview")
        return summary(inspect_rows(preview.accepted, priced=_priced_symbols()))
    except Exception as exc:                                  # noqa: BLE001
        return [f"import quality could not be checked: "
                f"{type(exc).__name__}: {exc}"]


def _import_sectors(body) -> dict:
    """What NSE's classification adds to this import, and what it disputes.

    Reported at preview time, before anything is committed, because a
    disagreement between the broker's own sector and NSE's is the user's to
    resolve — it is shown, never silently applied.
    """
    if not body:
        return {}
    try:
        from seraph.decision_support.portfolio_quality import detector_coverage
        from seraph.decision_support.workspace import parse_holdings
        from seraph.ingestion.nse_sectors import classify

        rows = [a.to_holding()
                for a in parse_holdings(body, source_name="preview").accepted]
        if not rows:
            return {}
        # Cache-only: a page render must not block on an NSE fetch. A cold
        # cache reports itself unavailable rather than stalling the console.
        got = classify(rows, allow_network=False)
        out = dict(
            available=bool(got.get("available")),
            enriched=len(got.get("enriched") or ()),
            unmatched=list(got.get("unmatched") or ()),
            conflicts=list(got.get("conflicts") or ()),
            detail=str(got.get("detail") or ""))
        coverage = detector_coverage(got.get("rows") or rows)
        if coverage.get("available"):
            out["detector"] = dict(
                within=[r["symbol"] for r in coverage["within"]],
                outside_count=len(coverage["outside"]),
                withinPct=coverage["withinPct"],
                applied=coverage["applied"],
                caveat=coverage["caveat"])
        return out
    except Exception as exc:                                  # noqa: BLE001
        return dict(available=False, enriched=0, unmatched=[], conflicts=[],
                    detail=(f"sector classification could not be read: "
                            f"{type(exc).__name__}: {exc}"))


@st.cache_data(ttl=600, show_spinner=False)
def _priced_symbols():
    """Symbols the price corpus knows at its latest session, or None.

    `None` means the check could not run, and `inspect_rows` reports that
    rather than letting an unchecked symbol pass as verified.
    """
    try:
        import asyncio

        import asyncpg

        from seraph.store.bootstrap import DEFAULT_DSN

        async def read():
            conn = await asyncpg.connect(DEFAULT_DSN, timeout=5)
            try:
                day = await conn.fetchval("SELECT MAX(date) FROM daily_prices")
                rows = await conn.fetch(
                    "SELECT symbol FROM daily_prices WHERE date=$1", day)
                return {r["symbol"] for r in rows}
            finally:
                await conn.close()
        return asyncio.run(read())
    except Exception:                                         # noqa: BLE001
        return None


def _state():
    """Selection state. It lives in session state because the component is
    the only UI — there is no sidebar holding it."""
    s = st.session_state
    # Retail unless the operator names another role. A reload starts a new
    # session, so without this a demo that reloads drops back to the role
    # that withholds model internals -- PILLARS, FORECASTS and EVALUATION all
    # go empty -- with no indication that a setting caused it. An unknown
    # value is ignored rather than raising: a mistyped environment variable
    # must not stop the console opening.
    _wanted = os.environ.get("SERAPH_REDESIGN_ROLE", "").strip().lower()
    s.setdefault("rd_role", _wanted if _wanted in ROLES else "retail")
    s.setdefault("rd_sector_basis", SECTOR_DECISION_TIME)
    s.setdefault("rd_news_clock", "current_news")
    # ON by default. With the channel detached the map, sector-stress and
    # geography surfaces fall back to the console's illustrative layer and
    # are labelled FABRICATED -- which is true of that view, but it is not
    # what this installation actually has. Attached, `preview_surfaces` is
    # empty and all four surfaces are real, so the honest default is the one
    # that shows the real channel.
    s.setdefault("rd_news_layer", "on")
    s.setdefault("rd_news_page", 1)
    return s


def _sector_as_of(basis: str) -> str | None:
    """The retrospective cutoff, or None for decision-time.

    `None` is not "no basis" — it is the decision-time basis, which is what
    `sector_analysis` treats as "only artefacts available by the selected
    market decision".
    """
    if basis != SECTOR_RETROSPECTIVE:
        return None
    from datetime import datetime

    from seraph.shared_types import IST
    return datetime.now(IST).isoformat()


def _workspace_bundle(archive_path, run_id, date, role, *, point=None,
                      flags=None) -> dict:
    """One read of the three durable workflows, for the WORKSPACE view.

    `point` and `flags` are what turn an imported portfolio into an analysed
    one. Without them this screen could import holdings, store them durably
    and show them in a table -- and never once say what they were exposed
    to, because the exposure overlay was never called on the SAVED portfolio.
    The console's own `portfolio` op ran the overlay on holdings pasted as
    JSON; nothing ran it on the rows a user had just imported from a file.
    """
    s = st.session_state

    def call(op, **args):
        try:
            return data.workspace_call(archive_path, run_id, date, role, op,
                                       **args)
        except (ValueError, TypeError, KeyError, PermissionError) as exc:
            return {"error": str(exc)}

    identity = call("ws_portfolios")
    if identity.get("error"):
        return dict(error=identity["error"])

    from datetime import datetime

    from seraph.shared_types import IST

    portfolios = identity.get("value") or []
    portfolio_id = s.get("rd_portfolio_id") or (
        portfolios[0]["portfolio_id"] if portfolios else None)
    holdings = {}
    analysis = None
    if portfolio_id:
        holdings = call("ws_holdings",
                        portfolio_id=portfolio_id).get("value") or {}
        if holdings.get("holdings") and point:
            analysis = _portfolio_analysis(portfolio_id, role, point, flags)

    scenarios = (call("sc_list").get("value") or []) if role != "retail" else []
    scenario_id = s.get("rd_scenario_id") or (
        scenarios[0]["scenario_id"] if scenarios else None)
    cases = (call("case_list").get("value") or []) if role == "regulator" else []
    case_id = s.get("rd_case_id") or (cases[0]["case_id"] if cases else None)

    return dict(
        identity_note=(identity.get("identity") or {}).get("note", ""),
        portfolios=portfolios, portfolio_id=portfolio_id, holdings=holdings,
        analysis=analysis,
        scenarios=scenarios, scenario_id=scenario_id,
        scenario_execution=s.get("rd_scenario_execution"),
        cases=cases, case_id=case_id, preview=s.get("rd_ws_preview"),
        tradingview=s.get("rd_ws_tradingview"),
        zerodha=s.get("rd_ws_zerodha"),
        now_ist=datetime.now(IST).replace(microsecond=0).isoformat())


def _portfolio_analysis(portfolio_id, role, point, flags) -> dict:
    """The saved portfolio's exposure, concentration and warnings, or why not.

    Every failure is returned rather than raised: this runs while a view is
    being built, and a portfolio that cannot be analysed must leave the rest
    of the screen standing. `workspace_service.active_portfolio` already
    refuses a portfolio belonging to another role, which is why the role is
    passed through rather than assumed.
    """
    from seraph.dashboard import workspace_service as svc

    try:
        resolved = svc.active_portfolio(
            dict(portfolio_id=portfolio_id, role=role, basis="current"),
            role, at=point["evaluation_timestamp"], flags=flags or {})
    except (ValueError, TypeError, KeyError, PermissionError) as exc:
        return dict(available=False,
                    reason=f"{type(exc).__name__}: {exc}",
                    decision=point.get("evaluation_timestamp"))
    overlay = resolved.get("overlay")
    if not overlay:
        return dict(available=False,
                    reason=(resolved.get("error")
                            or "the exposure overlay returned no value"),
                    decision=point.get("evaluation_timestamp"))
    return dict(available=True, overlay=overlay,
                exposure=resolved.get("exposure"),
                concentration=resolved.get("concentration"),
                warnings=resolved.get("warnings") or [],
                context=resolved.get("context") or {},
                note=resolved.get("note") or "",
                decision=point.get("evaluation_timestamp"),
                flagged_sectors=sorted(flags or {}))


def _saved_portfolio_overlay(role, point, flags):
    """The FR43 overlay for the snapshot in force, for the EXPOSURE view.

    Returns `None` when there is no saved portfolio, which is the honest
    empty state — "no holdings supplied" is only true when nothing is saved.
    Every failure is swallowed into `None` for the same reason
    `_portfolio_analysis` returns rather than raises: this runs while the
    page is being built and must not take the rest of the screen down.
    """
    if not point:
        return None
    try:
        from seraph.dashboard import workspace_service as svc

        bundle = svc.stores()
        principal = svc.demo_principal(role, reg=bundle["registry"])
        portfolios = bundle["workspace"].portfolios(principal)
        if not portfolios:
            return None
        s = st.session_state
        wanted = s.get("rd_portfolio_id") or portfolios[0]["portfolio_id"]
        analysis = _portfolio_analysis(wanted, role, point, flags)
        return analysis.get("overlay") if analysis.get("available") else None
    except Exception:                                        # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#: Ops whose whole purpose is the news channel. For these the F2 rebuild is
#: the answer to the request, so they never reuse a previous branch.
_NEWS_OPS = frozenset({"news_project", "news_refresh", "news_acquire",
                       "news_review", "news_scenario", "news_export"})


def _handle(event, archive_path, run_id, date, role, store, point,
            news_store, news_master, payload) -> None:
    """One component event, through the same backend paths Classic uses.

    A refusal is recorded as a readable result bound to the request id, not
    raised: the component correlates a reply by `context.request_id`, and
    without one the status line reports whatever the previous operation left.
    """
    s = st.session_state
    op = event.get("op")

    # The F2 branch is rebuilt on the rerun that FOLLOWS a news op, and on
    # no other. The display timer sends `news_project` every 30 s, so the
    # channel still refreshes on exactly the cadence it did before — what
    # changes is that a portfolio import no longer pays for a rebuild it
    # never asked for and does not display. A role or news-selection change
    # alters what the branch should contain, so those refresh too.
    if op in _NEWS_OPS or op == "role" or (
            op == "rd_select"
            and str(event.get("field") or "").startswith("news")):
        s["rd_news_refresh"] = True

    try:
        # Selection changes are re-projections, not computations, so they are
        # not checked against the run/date context the compute ops are.
        if op == "rd_select":
            field, value = event.get("field"), event.get("value")
            mapping = {"run": "rd_run_id", "date": "rd_date",
                       "sector_basis": "rd_sector_basis",
                       "news_clock": "rd_news_clock",
                       "news_layer": "rd_news_layer",
                       "portfolio_id": "rd_portfolio_id",
                       "scenario_id": "rd_scenario_id",
                       "case_id": "rd_case_id"}
            if field not in mapping:
                raise ValueError(f"unknown selection {field!r}")
            s[mapping[field]] = value
            if field == "run":
                s.pop("rd_date", None)        # a date belongs to one run
            return

        if op == "role":
            wanted = event.get("role")
            if wanted not in ROLES:
                raise ValueError("Unknown role")
            s["rd_role"] = wanted
            return

        if event.get("run_id") != run_id or event.get("date") != date:
            raise ValueError("Stale request; retry for the selected run and date")

        if op in ("news_project", "news_refresh"):
            # Re-project stored data. NOT a fetch: acquisition is asked for
            # explicitly by `news_acquire` and served by the worker.
            #
            # Acknowledged by request id like every other op. It used to
            # return silently, leaving the component to infer completion
            # from `news.as_of` having moved — which is not a sound signal,
            # because a re-projection that legitimately returns the same
            # branch leaves `as_of` where it was, and the status bar then
            # sat on SENDING until it reported NO RESPONSE for a request
            # that had in fact been served.
            s["rd_console_result"] = dict(
                kind="news_project", value=None,
                context=dict(run_id=run_id, date=date, role=role,
                             request_id=event.get("id")))
            return

        if op == "news_acquire":
            if news_store is None:
                raise ValueError("No news store is attached to this view")
            from seraph.news.acquisition import _now as news_now
            s["rd_news_acquire"] = news_store.request_acquisition(
                reason="console", requested_by="redesign-console",
                now=news_now())
            return

        if op in ("news_review", "news_scenario", "news_export"):
            if news_store is None:
                raise ValueError("No news store is attached to this view")
            from seraph.dashboard.prototype_app import _news_action
            result = _news_action(event, role, news_store, news_master,
                                  payload, s.setdefault("rd_news_analyses", {}))
            result.setdefault("context", dict(run_id=run_id, date=date,
                                              role=role,
                                              request_id=event.get("id")))
            s["rd_console_result"] = result
            return

        # The two composite forms a flat control set cannot express.
        if op == "rd_scenario_save":
            if not str(event.get("justification", "")).strip():
                raise ValueError(
                    "An assumption needs a justification: an unlabelled "
                    "hypothetical cannot be told apart from a measurement "
                    "later")
            s["rd_console_result"] = dispatch(store, point, role, dict(
                id=event["id"], run_id=run_id, date=date, op="sc_save",
                name=event.get("name"), kind="rank_shock",
                steps=[dict(pillar=event.get("pillar"),
                            delta=event.get("delta"),
                            horizon=int(event.get("horizon") or 1))],
                assumptions=[dict(key="shock", value=event.get("delta"),
                                  unit="rank",
                                  justification=event["justification"])]))
            return

        if op == "rd_case_evidence":
            s["rd_console_result"] = dispatch(store, point, role, dict(
                id=event["id"], run_id=run_id, date=date, op="case_evidence",
                case_id=event.get("case_id"),
                expected_version=int(event.get("expected_version") or 0),
                refs=[dict(kind=event.get("kind"),
                           ref_id=event.get("ref_id"),
                           revision=event.get("revision"))]))
            return

        result = dispatch(store, point, role, event)
        s["rd_console_result"] = result
        if result.get("kind") == "portfolio":
            s.setdefault("rd_console_portfolios", {})[(run_id, role)] = \
                result["value"]
        if op == "ws_preview":
            preview = dict(result.get("value") or {})
            preview["quality"] = _import_quality(event.get("body"))
            preview["sectors"] = _import_sectors(event.get("body"))
            # Restored: the preview was being built and then dropped, so an
            # uploaded file showed no row checks at all.
            s["rd_ws_preview"] = preview
        if op == "ws_tradingview":
            s["rd_ws_tradingview"] = result.get("value")
        if op == "ws_zerodha":
            # The CSV goes through the ordinary preview, so a broker import
            # gets the same row-level checks an uploaded file gets.
            value = dict(result.get("value") or {})
            s["rd_ws_zerodha"] = value
            body = value.get("csv")
            if body:
                s["rd_ws_preview"] = dict(
                    quality=_import_quality(body),
                    sectors=_import_sectors(body))
            # `s["rd_ws_preview"] = preview` stood here and raised
            # UnboundLocalError: `preview` is only bound under `op ==
            # "ws_preview"`, and the two branches are mutually exclusive, so a
            # broker import crashed. It also overwrote the dict built directly
            # above. Removed.
        if op == "sc_run":
            s["rd_scenario_execution"] = result.get("value")
    except (ValueError, TypeError, KeyError, PermissionError) as exc:
        # PermissionError included: a role action sent mid-switch must come
        # back as a readable refusal, not an uncaught exception that replaces
        # the whole console.
        s["rd_console_result"] = {
            "error": str(exc),
            "context": dict(run_id=run_id, date=date, role=role,
                            request_id=event.get("id"))}


# --------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(page_title="SERAPH", layout="wide",
                       initial_sidebar_state="collapsed")
    # The console is the whole page: no sidebar, no second navigation.
    st.markdown(
        "<style>[data-testid='stSidebar'],[data-testid='stHeader']{display:none}"
        "[data-testid='stAppViewContainer'] .block-container{padding:0;"
        "max-width:100%}.stApp{background:" + T.APP_BG + "}</style>",
        unsafe_allow_html=True)

    s = _state()
    paths = data.store_paths()
    from seraph.dashboard import news_service
    news_service.ensure_worker(paths["news"])

    role = s["rd_role"]
    runs = _runs(str(paths["archive"]))
    if not runs:
        st.error(f"No complete run in {paths['archive']}. "
                 f"`python scripts/run_prototype.py` produces one.")
        return
    run_ids = [r["id"] for r in runs]
    run_id = s.get("rd_run_id") if s.get("rd_run_id") in run_ids else run_ids[-1]
    s["rd_run_id"] = run_id
    manifest = next(r["manifest"] for r in runs if r["id"] == run_id)

    bundle = _bundle(str(paths["archive"]), run_id, role)
    points = bundle["points"]
    dates = [p["date"] for p in points]
    date = s.get("rd_date") if s.get("rd_date") in dates else dates[-1]
    s["rd_date"] = date
    point = next(p for p in points if p["date"] == date)

    sector_as_of = _sector_as_of(s["rd_sector_basis"])
    measured = sector_analysis(point["evaluation_timestamp"], sector_as_of)

    attach_news = s["rd_news_layer"] == "on"
    news_store = (NewsStore(paths["news"])
                  if attach_news and paths["news"].exists() else None)
    news_master = load_master_data()[0] if news_store is not None else None

    computed = s.get("rd_console_portfolios", {}).get((run_id, role))
    if computed is None:
        # The EXPOSURE view reads `payload['portfolio']`, which until now was
        # only ever filled by the TOOLS path. A portfolio imported and SAVED
        # in the Workspace left that key empty, so the tab reported "no
        # holdings supplied" while a committed snapshot sat in the store —
        # the screen contradicting the system's own state. Fall back to the
        # snapshot in force, which is the same object the Workspace analyses.
        computed = _saved_portfolio_overlay(role, point, measured["flags"])
    payload = project_run(
        point, manifest, points, role, log=bundle["log"],
        report=bundle["report"], portfolio=computed,
        result=s.get("rd_console_result"),
        sector_archive_as_of=sector_as_of)
    # The news branch is rebuilt on the rerun after a news op and reused on
    # every other, because it was being rebuilt on EVERY rerun — measured at
    # ~26 s against 0.64 s for the rest of the payload, so every Workspace
    # click paid for an F2 re-projection it never asked for and does not
    # display. The display timer still sends `news_project` every 30 s, so
    # the channel refreshes on the same cadence as before; what it no longer
    # does is make a portfolio import wait behind it.
    # LIFECYCLE. The channel is built only when something is actually
    # showing it, and never with a page-level spinner.
    #
    # It used to be built eagerly on the first render of every session,
    # inside `st.spinner`, which draws a full-width overlay and dims the
    # whole app. Measured at ~26 s on this installation, that meant opening
    # SERAPH — or opening any unrelated workspace, which triggers the same
    # first render — blocked the entire interface behind "Building the news
    # channel…" for half a minute. It is flow F2: nothing on the pillar
    # surfaces depends on it.
    #
    # Now the component asks. It sends `news_project` when, and only when, a
    # surface that displays news becomes visible; `_handle` records that as
    # a news op and the NEXT rerun builds the branch. Until then the payload
    # carries an explicit `not_built` marker and the news surfaces render
    # their own in-place loading state.
    refresh_news = s.pop("rd_news_refresh", False)
    have_news = s.get("rd_news_last") is not None
    if news_store is None:
        pass                                   # the layer is detached
    elif have_news and not refresh_news:
        payload["news"] = s["rd_news_last"]
    elif refresh_news:
        # No spinner: a rerun already re-renders the component, and the
        # component shows progress where the news is, not over the page.
        payload["news"] = _news(str(paths["news"]), point, role,
                                s["rd_news_clock"],
                                (s["rd_news_page"] - 1) * 40,
                                measured["flags"])
        # Kept so the next user action has something to show rather than
        # having to rebuild it. Not a second cache: `_news` still owns the
        # TTL, and this is only ever the value that cache last returned.
        s["rd_news_last"] = payload["news"]
    else:
        payload["news"] = dict(
            status="not_built",
            note=("The news channel has not been built in this session. It "
                  "is built on demand because it is flow F2 and nothing on "
                  "the pillar surfaces depends on it."))

    selection = dict(runs=run_ids, run_id=run_id, dates=dates, date=date,
                     sector_bases=list(SECTOR_BASES),
                     sector_basis=s["rd_sector_basis"],
                     news_clocks=list(NEWS_CLOCKS),
                     news_clock=s["rd_news_clock"],
                     news_layers=list(NEWS_LAYERS),
                     news_layer=s["rd_news_layer"],
                     role=role, version=REDESIGN_VERSION)

    session = _latest_session(str(paths["live"]))
    # Lifted to a local because the added workspaces' gauge binds to the
    # same live composite status the CURRENT view does. Inlining it again
    # is all that reverting this line requires.
    composite = CS.composite_status(session, paths["live"])
    payload["redesign"] = dict(selection=selection, views={
        # The landing view. The archive replay is still one click away under
        # HISTORICAL, but it is no longer what the console opens on: a system
        # holding current pillar readings must not headline a 2020 replay.
        "current": V.current(session, composite,
                             _forecast(), payload.get("liveness") or {},
                             selection),
        "overview": V.overview(payload, selection),
        "warning": V.warning(_forecast()),
        "evaluation": V.evaluation(_evaluation(role)),
        "health": V.health(_health(), _acquisition(str(paths["news"])),
                           _market_jobs()),
        "workspace": W.workspace(
            _workspace_bundle(paths["archive"], run_id, date, role,
                              point=point, flags=measured.get("flags")),
            role, selection),
    })

    # ADDED WORKSPACES. One key, built behind one `try`. The three added
    # workspaces read `payload['workspaces']` and nothing else; when this
    # fails the console keeps serving its fourteen views and the workspace
    # overlay reports the reason instead of rendering a blank.
    try:
        payload["workspaces"] = _workspaces(
            str(paths["news"]), point, role,
            composite if isinstance(composite, dict) else {})
    except Exception as exc:                                  # noqa: BLE001
        payload["workspaces"] = dict(
            available=False,
            reason=f"the workspace adapter failed: {type(exc).__name__}: {exc}")

    event = _console(payload=payload, key="redesigned_console", default=None)
    if isinstance(event, dict) and event.get("id") != s.get("rd_last_event"):
        s["rd_last_event"] = event.get("id")
        _handle(event, paths["archive"], run_id, date, role,
                RunStore(str(paths["archive"])), point, news_store,
                news_master, payload)
        st.rerun()


if __name__ == "__main__":
    main()
