"""C12 original console with server-side role projection and C11 interactions.

FIX10: the whole page is built from ONE coherent run/as-of bundle — the
selected complete run, its points up to the selected date, its report and its
action log. Reads are cached per `(store, run, role)` scope so a rerun does not
re-parse every point, and so a payload built for one scope can never be served
to another. `AUTH02` extends the scope tuple with identity and organisation.

FIX11: a tool result stays bound to the `(run_id, date, role, request_id)` it
was produced for. A late response whose context no longer matches the selection
is discarded instead of rendered, and the bridge is told why.
"""
from pathlib import Path
import json
import os
import time
import streamlit as st
import streamlit.components.v1 as components
from seraph.orchestration.run_store import RunStore
from seraph.dashboard.console_backend import project_run, dispatch
from seraph.news import NewsStore
from seraph.news.registry import load_master_data
from seraph.dashboard.current_reader import VIEW_MODES, read_current, revision
from seraph.live.store import LiveStore
from seraph.shared_types import PILLAR_ORDER

console = components.declare_component('seraph_console', path=str(Path(__file__).parent/'console_component'))

#: Short, because a run can be extended while the page is open.
CACHE_TTL_SECONDS = 30

#: T08: how often the live view re-reads the runtime. An engineering default,
#: not a measured one — the plan says so, and nothing here depends on it being
#: right. A poll that finds an unchanged revision rebuilds nothing.
LIVE_POLL_SECONDS = 2.0


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _complete_runs(store_path: str):
    """Complete runs only. A run sealed but awaiting its report is not one."""
    return [r for r in RunStore(store_path).runs() if r['status'] == 'complete']


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _news_sources(news_path: str):
    """The news store and curated registry, or nothing with a reason.

    T13: `build_news_payload()` existed and nothing called it. This is the
    call. A missing store is not an error — it means the news channel is not
    connected, and the payload says exactly that instead of showing a
    fabricated map as though it were data.
    """
    path = Path(news_path)
    if not path.exists():
        return None, None, f'no news store at {path}'
    master, report = load_master_data()
    return str(path), report, None


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _bundle(store_path: str, run_id: str, role: str):
    """One coherent run/as-of bundle, scoped by store, run and role.

    The action log is read only for the role that may see it, so a cached
    regulator payload cannot be handed to a retail session.
    """
    store = RunStore(store_path)
    return dict(
        points=store.points(run_id),
        report=store.report(run_id) if role != 'retail' else None,
        log=(store.action_log(run_id).payload(include_retracted=True)
             if role == 'regulator' else None),
    )


def csrs_metric(payload: dict | None) -> tuple:
    """The score to display, and the detail line under it.

    U01: `payload['csrs']` is `CsrsPoint.model_dump()` -- a dict with a
    nested float, a variance, a confidence interval and the D2 mask. The
    panel passed that whole dict to `st.metric`, which raises

        Invalid `value` type. Expected one of: int, float, Decimal,
        NumPy number. Provided type: dict.

    so a store holding a real decision rendered an exception where the score
    should be. Accepts the bare float too: a producer that writes a scalar is
    not wrong, it is just a different shape, and this is the one place that
    difference has to be absorbed.
    """
    body = (payload or {}).get('csrs')
    if body is None:
        return 'Unavailable', 'no CSRS in this decision'
    if isinstance(body, (int, float)) and not isinstance(body, bool):
        return round(float(body), 4), ''
    if not isinstance(body, dict):
        return 'Unavailable', f'unrecognised CSRS shape {type(body).__name__}'
    score = body.get('csrs')
    if not isinstance(score, (int, float)) or isinstance(score, bool):
        return 'Unavailable', 'this decision carries no numeric CSRS'
    bits = []
    low, high = body.get('ci_lower'), body.get('ci_upper')
    if isinstance(low, (int, float)) and isinstance(high, (int, float)):
        bits.append(f'FR29 interval [{low:.3f}, {high:.3f}]')
    if body.get('alert_level'):
        bits.append(f"level {body['alert_level']}")
    mask = body.get('mask')
    if isinstance(mask, (list, tuple)) and len(mask) == len(PILLAR_ORDER):
        present = [p for p, on in zip(PILLAR_ORDER, mask) if on]
        bits.append('pillars ' + (', '.join(present) if present else 'NONE'))
    return round(float(score), 4), ' · '.join(bits)


def live_panel(store_path: Path):
    """T08 (audit finding R12): the live runtime, read and labelled.

    The console used to show archive runs only, and a replay rendered exactly
    like a current reading. Mode is now a first-class choice with no silent
    fallback: asking for LIVE when nothing has been committed says so rather
    than quietly serving a replay.
    """
    if not store_path.exists():
        st.info('No live runtime store yet. `python scripts/run_live.py '
                '--status` reports what the runtime would do; this panel '
                'shows what it has actually committed.')
        return None
    store = LiveStore(store_path)
    mode = st.radio('View mode', list(VIEW_MODES), horizontal=True,
                    key='live_view_mode',
                    help='live / replay / demo is a choice. Nothing here '
                         'falls back from one to another.')
    current = read_current(store, mode=mode)
    health = current.health

    # The warm-up shortfall, named per pillar. `assess_publication` can only
    # say `warmup_incomplete`; without this an operator cannot tell a pillar
    # two observations in from one that is nearly ready.
    from seraph.dashboard.console_backend import warmup_progress
    progress = warmup_progress(store)
    if not progress['ready']:
        parts = []
        for pillar, state in progress['pillars'].items():
            if state['absent']:
                parts.append(f"{pillar} declared absent")
            elif state['ready']:
                parts.append(f"{pillar} ready ({state['observations']})")
            else:
                parts.append(f"{pillar} {state['observations']} of "
                             f"{state['required']}")
        st.warning('STANDARDIZER WARM-UP INCOMPLETE · ' + ' · '.join(parts)
                   + '. A current market reading is withheld until every '
                     'non-absent pillar reaches its requirement; the '
                     'composite still computes from the pillars that are '
                     'available, with the D2 mask recording which.')

    left, right = st.columns(2)
    with left:
        st.caption('LATEST SCORE')
        if current.decision_id is None:
            st.warning(current.reason)
        else:
            score, detail = csrs_metric(current.payload)
            st.metric('CSRS', score, help=current.reason)
            if detail:
                st.caption(detail)
            age=current.age_seconds or 0
            age_text=(f'{age / 60:.0f} min old' if age >= 0
                      else f'{abs(age) / 60:.0f} min in the FUTURE')
            st.caption(f'decision `{current.decision_id}` · as of '
                       f'{current.as_of} · {current.publication_state} · '
                       f'{age_text}')
            if not current.is_current:
                st.warning(current.reason)
    with right:
        st.caption('WORKER HEALTH — a separate fact from the score')
        st.write(health.describe())
    return revision(store)


def store_paths() -> dict:
    """The three stores this console reads, and where each is configured.

    Independent by construction. U01's defect was structural rather than
    cosmetic: `main()` returned on a missing archive store before the live
    panel was built and before news was reached, so a machine running the
    live runtime and the news worker -- and nothing else -- showed one line
    of text saying to run a historical script. The audit probe recorded it as
    1 info message, 0 metrics, 0 radios. Each surface now stands or falls on
    its own store.
    """
    root = Path(__file__).resolve().parents[2]
    return dict(
        archive=Path(os.environ.get('SERAPH_PROTOTYPE_STORE',
                                    str(root/'prototype_runs/seraph.sqlite'))),
        live=Path(os.environ.get('SERAPH_LIVE_STORE',
                                 str(root/'prototype_runs/live.sqlite'))),
        news=Path(os.environ.get('SERAPH_NEWS_STORE',
                                 str(root/'prototype_runs/news-intelligence-pilot.sqlite'))),
    )


def _news_action(event: dict, role: str, news_path, news_master, payload,
                 analyses=None):
    """Dispatch one role action against the news channel.

    Rebuilds the channel at the decision time the console is showing, so
    an action operates on the same facts the reader is looking at rather
    than on whatever has arrived since.
    """
    from seraph.dashboard.news_view import news_channel
    from seraph.news import workflows
    from seraph.news.acquisition import _now as news_now

    op = event.get('op')
    scope = dict(run_id=payload.get('run_id'), date=payload.get('date'),
                 role=role, portfolio=payload.get('portfolio_context'),
                 news_mode=(payload.get('news') or {}).get('mode'))
    analysis_id = event.get('analysis_id')
    if op == 'news_export' and analysis_id:
        from copy import deepcopy
        saved = (analyses or {}).get(analysis_id)
        if saved is None or saved['analysis_context'] != scope:
            raise ValueError('Displayed analysis expired or belongs to another context; run it again')
        if role != 'institutional':
            raise PermissionError('Only the institutional view exports news analysis')
        return deepcopy(saved)
    # `news_path` arrives as an OPEN STORE from main(), not a path.
    # Re-opening it raised "argument should be a str or an os.PathLike
    # object ... not 'NewsStore'", which the console then displayed as a
    # successful operation -- see the status-ordering fix in bridge.js.
    store = news_path if isinstance(news_path, NewsStore) else NewsStore(news_path)
    decision_ts = ((payload.get('news') or {}).get('as_of')) or news_now()
    channel = news_channel(store, news_master, decision_ts=decision_ts)
    events = {e.event_id: e for e in channel['eligible_events']}

    if op == 'news_review':
        return workflows.review_instrument_link(
            store, role=role,
            later_event_id=str(event.get('later') or ''),
            earlier_event_id=str(event.get('earlier') or ''),
            decision=str(event.get('decision') or ''),
            reason=str(event.get('reason') or ''),
            instrument_id=event.get('instrument_id'))

    if op == 'news_scenario':
        result = _run_news_scenario(event, role, channel, events, decision_ts)
        exported = workflows.export_analysis(
            role=role, channel=channel, scenario=result,
            matrix=_role_matrix(payload, role), event_ids=(result['event_id'],))
    else:
        result = exported = _export_news_analysis(
            event, role, channel, events, decision_ts, payload)
    import hashlib
    exported['analysis_context'] = scope
    identity = {k: v for k, v in exported.items() if k != 'exported_at'}
    analysis_id = hashlib.sha256(json.dumps(
        identity, sort_keys=True, default=str).encode()).hexdigest()
    exported['analysis_id'] = result['analysis_id'] = analysis_id
    if analyses is not None:
        # Bounded session cache, never private client state.
        analyses[analysis_id] = json.loads(json.dumps(exported, default=str))
        while len(analyses) > 20:
            del analyses[next(iter(analyses))]
    return result


def _run_news_scenario(event, role, channel, events, decision_ts):
    """One scenario, from its inputs. Called by the scenario op AND by the
    export, so an exported scenario is the same computation the screen
    showed rather than a dictionary the browser sent back."""
    from seraph.news import workflows

    from seraph.news.historical_examples import CASE_ID, run as historical_case
    if event.get('event_id') == CASE_ID:
        low, high = event.get('pass_through_low'), event.get('pass_through_high')
        interval = (low, high) if low not in (None, '') and high not in (None, '') else None
        return historical_case(role=role, cost_base=event.get('cost_base'), pass_through=interval)

    target = events.get(str(event.get('event_id') or ''))
    if target is None:
        raise ValueError('that event is not visible at this decision time')
    edge = None
    for edge_id in reversed(tuple(event.get('path') or ())):
        candidate = channel['master'].edges.get(edge_id)
        if candidate is not None and candidate.products:
            edge = candidate
            break
    if edge is None:
        for estimate in channel['estimates']:
            if estimate.event_id != target.event_id:
                continue
            for edge_id in reversed(estimate.path or ()):
                candidate = channel['master'].edges.get(edge_id)
                if candidate is not None and candidate.products:
                    edge = candidate
                    break
            if edge is not None:
                break
    low, high = event.get('pass_through_low'), event.get('pass_through_high')
    interval = (low, high) if (low not in (None, '') and
                               high not in (None, '')) else None
    return workflows.run_scenario(
        target, channel['master'], role=role, edge=edge,
        product=event.get('product') or None,
        cost_base=event.get('cost_base'), pass_through=interval,
        on=decision_ts)


def _export_news_analysis(event, role, channel, events, decision_ts,
                          payload):
    """The displayed analysis as a checkable artefact (F05a).

    Three things were wrong, and all three made the export quietly thinner
    than the screen:

    * **The matrix was always absent.** The lookup was
      `channel.get('role_view')`, and `role_view` is not on the channel --
      `news_view` puts it on the PAYLOAD. So `.get('matrix')` on an empty
      dict yielded `None` every time, and an institutional export silently
      carried no product/country matrix.
    * **The scenario was whatever the browser sent.** `export_analysis`
      passes `scenario` through verbatim, so a caller could have exported any
      dictionary. The request now carries the scenario's INPUTS and the
      server re-runs `_run_news_scenario`, which is the same code path the
      display used -- so the export is a reconstruction, not a claim.
    * **The export button sent `{}`.** It is the frontend's job to say which
      displayed result it means; `bridge.js` now sends the identifiers.
    """
    from seraph.news import workflows

    comparison = None
    pair = tuple(event.get('compare') or ())
    if len(pair) == 2:
        from seraph.news.comparison import compare_instruments
        comparison = compare_instruments(events.get(pair[0]),
                                         events.get(pair[1]),
                                         master=channel['master'])

    # Reconstructed from inputs, never taken from the request.
    scenario = None
    scenario_inputs = event.get('scenario_inputs') or None
    if scenario_inputs and scenario_inputs.get('event_id'):
        try:
            scenario = _run_news_scenario(dict(scenario_inputs), role,
                                          channel, events, decision_ts)
        except ValueError as exc:
            scenario = dict(kind='news_scenario', status='unavailable',
                            reason=(f'the displayed scenario could not be '
                                    f'reconstructed at this decision time: '
                                    f'{exc}'))

    matrix = _role_matrix(payload, role)
    return workflows.export_analysis(
        role=role, channel=channel, scenario=scenario,
        comparison=comparison, matrix=matrix,
        event_ids=tuple(event.get('event_ids') or ()))


def _role_matrix(payload, role):
    """The product/country matrix from the role projection the screen used.

    `news_view.news_payload` publishes `role_view` on the payload, so the
    export reads it from the same place the display does rather than
    recomputing a second copy that could disagree.
    """
    news = (payload or {}).get('news') or {}
    for holder in (news.get('role_view'), (payload or {}).get('role_view')):
        if isinstance(holder, dict) and holder.get('matrix') is not None:
            return holder['matrix']
    return None


def workflows_panel(store, point, role):
    """Browser controls for the three durable workflows (T05, T08, T09).

    `WorkspaceStore`, `ScenarioStore` and `CaseStore` were implemented,
    tested and reachable through `dispatch()` -- and had no controls, so no
    user could get at them. This is the surface.

    Streamlit-native rather than added to the console component on purpose.
    These are durable-state forms: file upload, previewing rejected rows,
    listing saved records, downloading an export. `bridge.js` owns the 3D
    globe and the role/decision view, and hand-writing CRUD forms into that
    IIFE would be a large change with nothing to show for it. The division
    is by what the surface IS, not by convenience.

    Every button goes through the same `dispatch()` the tests drive, with the
    same event shape, so what works here is what 33 regression tests already
    cover.
    """
    import uuid as _uuid

    def send(op, **args):
        """One dispatch, with a fresh request id.

        The id must be unique per click: `CaseStore` dedupes on it, so a
        reused id makes the second distinct change a silent no-op.
        """
        event = dict(id=f"ui-{op}-{_uuid.uuid4().hex[:12]}",
                     run_id=point['run_id'], date=point['date'], op=op, **args)
        return dispatch(store, point, role, event)

    def report(outcome, success):
        if outcome.get('error'):
            st.warning(outcome['error'])
        else:
            st.success(success)
        return outcome

    identity = None
    try:
        identity = send('ws_portfolios')
    except Exception as exc:                                # noqa: BLE001
        st.warning(f'Durable workflows unavailable: {exc}')
        return
    st.caption(identity['identity']['note'])

    portfolios, scenarios, cases = st.tabs(
        ['PORTFOLIOS', 'SCENARIOS', 'REGULATOR CASES'])

    # ------------------------------------------------------- portfolios
    with portfolios:
        existing = identity['value']
        if existing:
            labels = {f"{p['name']} · {p['portfolio_id'][:12]}": p['portfolio_id']
                      for p in existing}
            chosen = st.selectbox('Portfolio', list(labels), key='wf_pf')
            pid = labels[chosen]
            held = send('ws_holdings', portfolio_id=pid)['value']
            basis = st.radio('Analysis holdings basis', ['current', 'historical'],
                             horizontal=True, key='wf_pf_basis')
            if st.button('Use this portfolio', key='wf_pf_use'):
                st.session_state['active_portfolio'] = dict(
                    portfolio_id=pid, role=role, basis=basis)
                st.session_state.pop('console_result', None)
                st.rerun()
            if st.button('Clear active portfolio', key='wf_pf_clear'):
                st.session_state.pop('active_portfolio', None)
                st.session_state.pop('console_result', None)
                st.rerun()
            st.caption(f"{held['basis']} · effective {held.get('effective_at')}")
            if held.get('scheduled'):
                st.info(f"A snapshot effective {held['scheduled']['effective_at']} "
                        f"is scheduled and is NOT in force.")
            if held['holdings']:
                st.dataframe(held['holdings'], width='stretch')
                st.caption(f"total value {held.get('total_value')}")
            else:
                st.info(held.get('note', 'no holdings in force'))

            upload = st.file_uploader('Upload holdings (CSV or JSON)',
                                      type=['csv', 'json'], key='wf_up')
            body = None
            if upload is not None:
                body = upload.getvalue().decode('utf-8', errors='replace')
                preview = send('ws_preview', portfolio_id=pid, body=body,
                               source_name=upload.name)['value']
                st.caption(f"{preview['accepted']} accepted · "
                           f"{preview['rejected']} rejected")
                if preview['rejected_rows']:
                    # Actionable, not a count: "12 rows rejected" is not a
                    # result the user can do anything with.
                    st.dataframe(preview['rejected_rows'], width='stretch')
                for warning in preview.get('warnings') or ():
                    st.warning(warning)
            effective = st.text_input('Effective at (IST)',
                                      value=_now_ist(), key='wf_eff')
            if st.button('Save snapshot', key='wf_commit') and body:
                report(send('ws_commit', portfolio_id=pid, body=body,
                            effective_at=effective, source_name=upload.name),
                       'Saved. It will still be here after a restart.')
            with st.expander('History'):
                st.dataframe(send('ws_snapshots', portfolio_id=pid)['value']
                             or [{'note': 'no snapshots yet'}], width='stretch')
        else:
            st.info('No portfolio yet.')
        new_name = st.text_input('New portfolio name', key='wf_new')
        if st.button('Create portfolio', key='wf_create') and new_name.strip():
            report(send('ws_create', name=new_name), 'Created.')
            st.rerun()

        with st.expander('Watchlist'):
            items = st.text_input('Symbols, comma separated', key='wf_wl')
            if st.button('Save watchlist', key='wf_wlsave') and items.strip():
                report(send('ws_watchlist_save', name='default',
                            items=[s.strip() for s in items.split(',') if s.strip()]),
                       'Watchlist saved.')
            st.write(send('ws_watchlists')['value'] or 'none saved')

    # -------------------------------------------------------- scenarios
    with scenarios:
        if role == 'retail':
            st.info('Scenarios are an institutional or regulator tool. '
                    'Switch role in the console.')
        else:
            saved = send('sc_list')['value']
            if saved:
                labels = {f"{s['name']} · r{s['assumption_version']} · "
                          f"{s['scenario_id'][:10]}": s['scenario_id']
                          for s in saved}
                chosen = st.selectbox('Scenario', list(labels), key='wf_sc')
                sid = labels[chosen]
                columns = st.columns(4)
                if columns[0].button('Run', key='wf_scrun'):
                    try:
                        outcome = send('sc_run', scenario_id=sid)
                    except (ValueError, PermissionError) as exc:
                        # A refused scenario is a readable result, as in the
                        # console dispatcher, not a failure of the whole page.
                        outcome = {'error': str(exc)}
                    report(outcome, 'Ran.')
                    if not outcome.get('error'):
                        st.session_state['scenario_execution'] = outcome['value']
                from seraph.dashboard.scenario_ui import render_run
                previous = st.session_state.get('scenario_execution')
                if not previous or not previous.get('run_key', '').startswith(sid + ':'):
                    history = send('sc_history', scenario_id=sid)
                    executions = (history.get('value') or {}).get('runs', [])
                    previous = executions[-1] if executions else None
                if previous and previous.get('run_key', '').startswith(sid + ':'):
                    render_run(previous)
                if columns[1].button('History', key='wf_schist'):
                    st.write(send('sc_history', scenario_id=sid)['value'])
                verdict = columns[2].selectbox(
                    'Verdict', ['approved', 'changes_requested', 'rejected'],
                    key='wf_scv', label_visibility='collapsed')
                if columns[2].button('Review', key='wf_screv'):
                    report(send('sc_review', scenario_id=sid, verdict=verdict),
                           'Review recorded against this exact revision.')
                export = send('sc_export', scenario_id=sid)
                if not export.get('error'):
                    columns[3].download_button(
                        'Export', data=json.dumps(export['value'], indent=2,
                                                  default=str),
                        file_name=export['filename'], mime='application/json',
                        key='wf_scexp')
                if len(labels) > 1:
                    other = st.selectbox('Compare with',
                                         [k for k in labels if labels[k] != sid],
                                         key='wf_sccmp')
                    if st.button('Compare', key='wf_sccmpgo'):
                        st.write(send('sc_compare', left_id=sid,
                                      right_id=labels[other])['value'])
            else:
                st.info('No scenario saved yet.')
            from seraph.dashboard.scenario_ui import forms as scenario_forms
            scenario_forms(send, report, point=point, role=role)
            with st.expander('Save a new rank-shock scenario'):
                name = st.text_input('Name', key='wf_scname')
                pillar = st.selectbox('Pillar', list(PILLAR_ORDER), key='wf_scp')
                delta = st.number_input('Rank shock', -1.0, 1.0, 0.1, 0.05,
                                        key='wf_scd')
                horizon = st.number_input('Horizon (sessions)', 1, 60, 5,
                                          key='wf_sch')
                why = st.text_input('Justification (required)', key='wf_scj')
                if st.button('Save scenario', key='wf_scsave'):
                    if not why.strip():
                        st.warning('An assumption needs a justification: an '
                                   'unlabelled hypothetical cannot be told '
                                   'apart from a measurement later.')
                    else:
                        report(send('sc_save', name=name, kind='rank_shock',
                                    steps=[dict(pillar=pillar, delta=delta,
                                                horizon=int(horizon))],
                                    assumptions=[dict(key='shock', value=delta,
                                                      unit='rank',
                                                      justification=why)]),
                               'Saved with its assumptions.')
                        st.rerun()

    # ------------------------------------------------------------ cases
    with cases:
        if role != 'regulator':
            st.info('Case management is a regulator tool. Switch role in the '
                    'console.')
        else:
            open_cases = send('case_list')['value']
            if open_cases:
                labels = {f"{c['title'][:40]} · {c['status']} · v{c['version']}":
                          c for c in open_cases}
                chosen = st.selectbox('Case', list(labels), key='wf_case')
                case = labels[chosen]
                cid, version = case['case_id'], case['version']
                st.caption(f"{cid} · status {case['status']} · version {version}")
                with st.expander('Attach pinned evidence'):
                    kind = st.selectbox('Kind', ['run_point', 'news_event',
                                                 'story', 'model_fit',
                                                 'scenario'], key='wf_evk')
                    ref = st.text_input('Reference id', key='wf_evr',
                                        value=f"{point['run_id']}:{point['date']}")
                    revision = st.text_input('Revision (required)', '1',
                                             key='wf_evrev')
                    if st.button('Attach', key='wf_evgo'):
                        report(send('case_evidence', case_id=cid,
                                    expected_version=version,
                                    refs=[dict(kind=kind, ref_id=ref,
                                               revision=revision)]),
                               'Evidence pinned at that revision.')
                        st.rerun()
                with st.expander('Record a decision'):
                    outcome = st.text_input('Outcome', 'soft_warning',
                                            key='wf_dco')
                    rationale = st.text_area('Rationale (required)',
                                             key='wf_dcr')
                    if st.button('Record', key='wf_dcgo'):
                        report(send('case_decision', case_id=cid,
                                    expected_version=version, outcome=outcome,
                                    rationale=rationale,
                                    action_category=outcome),
                               'Decision recorded.')
                        st.rerun()
                with st.expander('Change status'):
                    from seraph.decision_support.cases import TRANSITIONS
                    allowed = TRANSITIONS.get(case['status'], ())
                    if allowed:
                        target = st.selectbox('To', list(allowed), key='wf_stt')
                        reason = st.text_input('Reason', key='wf_str')
                        if st.button('Apply', key='wf_stgo'):
                            report(send('case_status', case_id=cid,
                                        expected_version=version,
                                        status=target, reason=reason),
                                   f'Moved to {target}.')
                            st.rerun()
                    else:
                        st.info(f"No move is permitted from {case['status']}.")
                export = send('case_export', case_id=cid)
                if not export.get('error'):
                    st.download_button(
                        'Export case', data=json.dumps(export['value'],
                                                       indent=2, default=str),
                        file_name=export['filename'],
                        mime='application/json', key='wf_caseexp')
            else:
                st.info('No case open.')
            with st.expander('Open a case on this alert'):
                from seraph.decision_support.cases import PRIORITIES
                title = st.text_input('Title', key='wf_ctitle')
                priority = st.selectbox('Priority', list(PRIORITIES), index=1,
                                        key='wf_cpri')
                if st.button('Open case', key='wf_cgo') and title.strip():
                    report(send('case_open', title=title, priority=priority),
                           'Case opened against the selected alert.')
                    st.rerun()


def _now_ist() -> str:
    from datetime import datetime as _dt
    from seraph.shared_types import IST as _IST, ist_timestamp as _ts
    return _ts(_dt.now(_IST).replace(microsecond=0))


def market_jobs_panel():
    """What the market side of startup achieved (C15).

    The news panel beside this one answers "is anything fetching news". This
    answers the question that had no answer at all: are the market data and
    decisions up to date, and if not, why. Before C15 the launcher started
    the news worker and nothing else, so `run_daily.py` and
    `run_forecast.py` needed a second terminal and the console could not say
    whether anyone had run them.

    It reads a status file rather than running anything. A panel that
    triggered a two-minute RMT estimate on page render would make every
    refresh a cliff.
    """
    # Through the package, not by importing the job script: an installed
    # wheel has no `scripts/`, and this import is what made the canonical
    # console fail to render in one -- `verify_packaging.py` caught it as
    # `No module named 'run_market_jobs'`.
    from seraph.operations.market_jobs_status import read_status

    state = read_status()
    if not state.get('ran'):
        st.info(state.get('note', 'the market jobs have not run'))
        return
    if state.get('blocked'):
        st.warning(f"Market jobs could not run: {state['blocked']}")
        return

    st.caption(f"Last run {state.get('generated')} · session "
               f"{state.get('session')} · {state.get('corpus')}")
    for step in state.get('steps', ()):
        if step.get('ok'):
            st.write(f"**{step['step']}** — ok")
        else:
            st.warning(f"**{step['step']}** — failed: "
                       f"{step.get('error') or step.get('output')}")
    st.caption(state.get('note', ''))

    st.caption('The ordinary launcher starts one owned market runtime unless '
               '-NoLiveRuntime is selected. A bare Streamlit launch does not. '
               'Startup alone does not establish a connected feed or a '
               'publishable score; LIVE RUNTIME shows those separately.')


def prediction_panel():
    """SERAPH's prediction and early-warning surface (C9/C10 -> C12).

    This is the system's stated purpose, and until now the engine reached the
    user only as backend code, a CLI experiment and a separate read-only
    parquet viewer. The panel shows what the actual engine produced on the
    actual market snapshot: `scripts/run_prediction.py` runs
    `build_pillar_features`, `walk_forward_predict` and `calibrate_alerts`
    and persists the state; `run_market_jobs.py` refreshes it daily.

    **Three headings, because they are three different claims**, and running
    them together is how a research instrument starts sounding like an
    oracle:

    * *Measured* -- the pillar feature values at the decision close.
      Observations and arithmetic.
    * *Predicted* -- one probability, from one model, point-in-time.
    * *Warning* -- whether that probability crossed a threshold calibrated on
      past out-of-sample scores under a declared false-alarm budget. A
      policy, not a proof.

    The realised history is shown as retrospective replay, and the
    reliability table is the uncertainty statement the model actually
    supports: the logistic challenger yields no interval, so inventing one
    would be worse than showing whether days it called 5% turned out 5%.
    This installation's own table shows it over-predicting, which is the
    reason to display it rather than a reason to hide it.
    """
    from seraph.dashboard.console_backend import prediction_surface

    surface = prediction_surface()
    if not surface['available']:
        st.warning('No prediction state has been computed yet, so there is '
                   'no forecast and no warning to show.')
        if surface.get('error'):
            st.error(surface['error'])
        st.caption(surface['note'])
        st.code(surface['command'], language='bash')
        return

    state = surface['state']
    predicted, warning = state['predicted'], state['warning']
    if state.get('issuance'):
        st.caption(f"Forecast ledger ID: {state['issuance']['forecast_id']} · "
                   f"issued {state['issuance']['issued_at']} · {state['issuance']['mode']}")
    validation = state['validation']

    # Staleness before the warning: a two-month-old "no warning" read as
    # current is worse than no reading at all. The forecast is still shown --
    # it is the last valid one and discarding it would lose information --
    # but it is labelled first.
    staleness = surface.get('staleness') or {}
    if staleness.get('stale'):
        st.warning(f"**STALE** — {staleness['detail']}")

    # The warning next: it is the thing a reader needs in one glance.
    label, style = surface['warning_label'], surface['warning_style']
    draw = {'error': st.error, 'warning': st.warning,
            'success': st.success}.get(style, st.info)
    draw(f"**{label}** — {warning['reason']}")
    if not surface['level_known']:
        st.caption('This warning level is not one the console knows how to '
                   'draw; it is shown verbatim rather than mapped to a colour.')

    left, middle, right = st.columns(3)
    probability = predicted['probability']
    left.metric('Predicted probability',
                '--' if probability is None else f"{probability:.2%}")
    middle.metric('Warning threshold',
                  '--' if warning['threshold'] is None
                  else f"{warning['threshold']:.2%}")
    right.metric('Horizon', f"{predicted['horizon_sessions']} sessions")

    if not staleness.get('stale') and staleness.get('days_behind'):
        st.caption(f"Within the refresh allowance: {staleness['detail']}")
    st.caption(f"Decision date **{state['as_of']}** · computed "
               f"{surface['generated_at']} · "
               f"snapshot {state['snapshot']['sha256'][:12]} "
               f"({state['snapshot']['rows']} sessions, "
               f"{state['snapshot']['first_session']} to "
               f"{state['snapshot']['last_session']})")

    # --- the honesty banner, before any number is interpreted -----------
    st.error(f"**{validation['status'].upper()}** — {validation['note']}")

    st.markdown('**What is predicted**')
    st.write(predicted['definition'])
    st.caption(
        f"Model: {predicted['model']} · fit {predicted['fit_status']} on "
        f"{predicted['training_count']} rows, using labels matured through "
        f"{predicted['train_end_date']} (fitted {predicted['fitted_at_date']}, "
        f"{predicted['refits']} refits over the series). "
        f"{predicted['observed_features']} of "
        f"{len(predicted['features'])} features were observed at this date.")

    st.markdown('**Measured — the three pillars at this close**')
    rows = []
    for name, item in state['measured']['pillar_features'].items():
        rows.append({'pillar': item['pillar'], 'indicator': name,
                     'value': item['value']})
    st.dataframe(rows, hide_index=True, width='stretch')
    st.caption(state['measured']['note'])

    st.markdown('**Warning policy**')
    budget = warning['budget']
    st.caption(
        f"The threshold is recalibrated from past out-of-sample scores and "
        f"matured outcomes only, to hold at most "
        f"{budget['false_episodes_per_year']} false episodes per year and "
        f"keep at most {budget['max_alarm_fraction']:.0%} of sessions in "
        f"alarm, over a {budget['lookback_sessions']}-session lookback "
        f"needing {budget['min_calibration']} matured outcomes. "
        f"{warning['calibrations']} recalibrations so far. {warning['note']}")
    if warning['threshold_is_abstention']:
        st.warning('The calibration abstained: no finite threshold met the '
                   'declared budget on recent history, so no warning can be '
                   'issued rather than one being issued on a threshold that '
                   'does not meet the policy.')

    history = state['history']
    metrics, stats = history['metrics'], history['alarm_stats']
    st.markdown('**Realised history — retrospective replay, not foresight**')
    a, b, c, d = st.columns(4)
    a.metric('Brier', '--' if metrics['brier'] is None
             else f"{metrics['brier']:.4f}")
    b.metric('AUC', '--' if metrics['auc'] is None else f"{metrics['auc']:.3f}")
    c.metric('Base rate', '--' if metrics.get('base_rate') is None
             else f"{metrics['base_rate']:.2%}")
    d.metric('False episodes/yr',
             '--' if stats['false_episodes_per_year'] is None
             else f"{stats['false_episodes_per_year']:.2f}")
    st.caption(
        f"{metrics['n']} forecasts with matured outcomes, "
        f"{metrics['positives']} of them positive. Alarms on "
        f"{stats['alarm_fraction']:.2%} of assessable sessions across "
        f"{stats['episodes']} episodes. {history['note']}")

    st.markdown('**Calibration — did days it called *p* turn out *p*?**')
    st.caption('The uncertainty this model supports. It yields no interval, '
               'so this is the honest substitute: predicted against realised '
               'frequency, on matured labels only.')
    st.dataframe([
        {
            'predicted range': f"{row['lower']:.0%}–{row['upper']:.0%}",
            'sessions': row['count'],
            'mean predicted': (None if row['mean_predicted'] is None
                               else round(row['mean_predicted'], 4)),
            'realised rate': (None if row['realised_rate'] is None
                              else round(row['realised_rate'], 4)),
        }
        for row in history['reliability'] if row['count']
    ], hide_index=True, width='stretch')

    series = state.get('series') or []
    if series:
        st.markdown('**Forecast against its warning threshold**')
        import pandas as _pd

        frame = _pd.DataFrame(series)
        frame['date'] = _pd.to_datetime(frame['date'], errors='coerce')
        st.line_chart(frame.set_index('date')[['probability', 'threshold']])
        alarms = int(frame['alarm'].sum())
        st.caption(f"The last {len(series)} sessions. {alarms} of them were "
                   f"in alarm. A gap in either line is a session the engine "
                   f"declined to score or could not calibrate, which is "
                   f"shown rather than interpolated.")

    if history.get('episodes'):
        st.markdown('**Most recent alarm episodes**')
        st.dataframe(history['episodes'], hide_index=True,
                     width='stretch')


#: How each health level is drawn. Nothing maps to "success" except `ok`:
#: the module's own rule is that silence is never health, and a grey or green
#: badge for `never_run` would undo it in the one place a reader looks.
_HEALTH_STYLE = {
    'ok': ('✓', 'caption'),
    'degraded': ('!', 'warning'),
    'stale': ('!', 'warning'),
    'never_run': ('?', 'warning'),
    'never_succeeded': ('?', 'warning'),
    'failing': ('×', 'error'),
}


def health_panel():
    """What is stale, what is broken (OPS01).

    `operations/monitoring.py` was written as a health reader -- "outages,
    missing inputs and failed notifications must be visible and recoverable"
    -- and says in its own docstring that "an empty dashboard with a green
    banner is the specific failure this prevents". Nothing in the dashboard
    read it until this panel, so the console was that empty dashboard.

    Shown to every role: this is the state of the installation, not
    privileged market content. It reads stores and computes nothing.
    """
    from seraph.dashboard.console_backend import health_surface

    surface = health_surface()
    status = surface.get('status', 'unknown')
    glyph, _ = _HEALTH_STYLE.get(status, ('?', 'warning'))
    if status == 'ok':
        st.success(f"{glyph} every check is ok")
    else:
        st.warning(f"{glyph} worst check: **{status}**")

    for problem in surface.get('problems', ()):
        st.error(problem)

    schedule = surface.get('schedule') or {}
    if schedule:
        st.markdown('**Daily schedule**')
        registered = schedule.get('registered')
        if registered is True:
            st.success(f"Registered: **{schedule['task_name']}**, "
                       f"{schedule['at_ist']} IST on weekdays")
            for line in schedule.get('task', ()):
                st.caption(line)
        elif registered is False:
            st.error(f"**Not registered** — {schedule['registration_detail']}")
        else:
            st.info(schedule.get('registration_detail')
                    or 'registration not checked on this platform')

        last = schedule.get('last_run') or {}
        data = schedule.get('data') or {}
        if not last.get('ran'):
            st.warning('The pipeline has never run in this installation.')
        else:
            execution = ('skipped' if last.get('skipped')
                         else ('ok' if last.get('execution_ok') else 'FAILED'))
            # Two different comparisons, labelled so they cannot be read as
            # contradicting each other: `corpus vs last record` can say
            # "fresh" on a run that itself acquired nothing, if the corpus
            # moved by some other means since the last recorded firing.
            st.caption(
                f"Last firing {last.get('generated')} — execution "
                f"**{execution}** · corpus vs last record "
                f"**{data.get('acquired', 'unknown')}** · currency "
                f"**{data.get('currency', 'unknown')}** · session "
                f"{last.get('session') or '--'} · expected "
                f"{schedule.get('expected_session')}")
            if data.get('detail'):
                st.caption(data['detail'])
            # Acquisition's own verdict, not inferred from dates. This is the
            # row that answers "did a new observation actually arrive".
            acquisition = data.get('acquisition') or {}
            if acquisition.get('ran'):
                stored = acquisition.get('stored_sessions') or []
                if acquisition.get('acquired'):
                    st.success(
                        f"Acquired {len(stored)} new session(s) "
                        f"({acquisition.get('latest_before')} to "
                        f"{acquisition.get('latest_after')}), "
                        f"{acquisition.get('rows_written') or 0:,} rows")
                elif acquisition.get('ok'):
                    st.info('**This run acquired nothing** — already current, '
                            'or the day was an exchange holiday. Executing is '
                            'not acquiring, and this row is about THIS run, '
                            'not about how the corpus compares with the last '
                            'recorded one.')
                else:
                    st.error(f"Acquisition FAILED — "
                             f"{acquisition.get('note', '')[:300]}")
                for failure in acquisition.get('failures', ())[:4]:
                    st.caption(f"  {failure.get('day')}: "
                               f"{failure.get('status')} — "
                               f"{str(failure.get('detail'))[:160]}")
            else:
                st.warning('Fresh data acquisition has never run, so the '
                           'corpus only holds what was loaded by hand.')
            failed = [s['step'] for s in last.get('steps', ())
                      if s.get('ok') is False]
            if failed:
                st.error('Failed steps: ' + ', '.join(failed))
        st.caption(schedule.get('note', ''))
        st.divider()

    checks = surface.get('checks', [])
    if not checks:
        st.caption(surface.get('note', 'no check could be run'))
        return

    # Worst first: a reader scanning twenty green rows for the one red one is
    # the failure mode of a flat list.
    order = ['failing', 'never_succeeded', 'never_run', 'stale', 'degraded',
             'ok']
    ranked = sorted(checks, key=lambda c: (order.index(c['health'])
                                           if c['health'] in order else 99,
                                           c['kind'], c['name']))
    st.dataframe([
        {
            'kind': c['kind'],
            'name': c['name'],
            'health': c['health'],
            'age (min)': c['age_minutes'],
            'detail': c['detail'],
        }
        for c in ranked
    ], hide_index=True, width='stretch')

    by_health = surface.get('by_health', {})
    if by_health:
        st.caption(' · '.join(f"{k} {len(v)}" for k, v in by_health.items()))
    st.caption(surface.get('note', ''))
    st.caption(f"as of {surface.get('at')} · there is no scheduler yet (O03), "
               f"so a stale reading means nobody is running the job, not that "
               f"the job is broken.")


def experiment_panel(role: str):
    """The FR35 ablation, in the browser (T10, closing C12).

    T10 was built as a library and a CLI, and left disconnected from the
    console -- which reproduces the exact defect the audit named, "capable
    backend modules remain disconnected". The checklist files this item under
    C12 and asks for an "execution/report journey", so a text renderer behind
    a script is not it.

    Read-only, and deliberately so in two places:

    * **No commit control.** D5(d) makes a committed design the precondition
      for any AUC, and DR-05 step 5 left committing it to a person so that it
      cannot happen as a side effect. A button here would be that side
      effect. The panel prints the command instead.
    * **No run control.** A full ablation calibrates once per fold; starting
      one on page render would make every refresh a cliff, the same reason
      MARKET JOBS reads a status file rather than estimating.

    What it does show is the thing a reader needs and a table of numbers
    hides: how many of each configuration's declared folds were actually
    measured, and which absence accounts for the rest.
    """
    from seraph.dashboard.console_backend import experiment_surface

    surface = experiment_surface(role=role)
    if not surface['permitted']:
        st.info('The evaluation surface is an institutional or regulator '
                'tool: an ablation table reports what the instrument can and '
                'cannot do, not a current risk level. Switch role in the '
                'console sidebar to open it.')
        return

    design = surface['design']
    if not design['committed']:
        st.warning('No pre-registered design is committed, so **no AUC can '
                   'be computed at all**.')
        st.caption(surface['note'])
        st.code(surface['commit_hint'], language='bash')
        st.caption(f"Expected at {design['path']} · override with "
                   f"SERAPH_PREREGISTRATION")
        return

    if not design.get('intact', True):
        st.error('The committed design no longer matches its own recorded '
                 'hash: it was edited after it was committed, so no result '
                 'produced under it is reportable.')
        return

    st.caption(
        f"Design {str(design.get('hash', ''))[:16]} · "
        f"Table-B scope {design.get('table_b_scope')} · "
        f"{design.get('configurations')} configurations · "
        f"amber {design.get('amber_threshold')} · "
        f"calibration budget {design.get('calibration_max_iter')}")

    reports = surface['reports']
    if not reports:
        st.info('The design is committed and no run has been saved yet. '
                '`python scripts/run_experiment.py --dataset fixture --out '
                '<path>` writes one; this panel reads every artefact in '
                f"{surface['reports_dir']}.")
        return

    names = [r['name'] for r in reports]
    chosen = st.selectbox('Saved evaluation run', names,
                          key='experiment_report')
    report = next(r for r in reports if r['name'] == chosen)

    if not report['readable']:
        st.error(f"{report['name']} could not be read: {report['error']}")
        return
    if not report['intact']:
        st.error('This artefact does not match its own content hash — it was '
                 'edited after it was written. Do not quote these numbers.')

    left, middle, right = st.columns(3)
    left.metric('Measured cells', report['measured'])
    middle.metric('Unavailable cells', report['unavailable'])
    right.metric('Not publishable', report['unpublishable'])
    if report.get('dataset_provenance'):
        with st.expander('Stored evaluation input provenance'):
            st.json(report['dataset_provenance'])

    st.caption(f"artefact {report['artefact_id'][:16]} · design "
               f"{report['pre_registration_hash'][:16]} · budget "
               f"{report['calibration_max_iter']}")

    # Above the tables, not below them: the one thing a reader will do with
    # three tables is rank them together.
    if report['comparability']:
        st.warning(report['comparability'])

    for table in sorted({c['table'] for c in report['configurations']}):
        rows = [c for c in report['configurations'] if c['table'] == table]
        declared = rows[0]['declared_folds']
        st.markdown(f"**Table {table}** — {declared} folds declared")
        st.dataframe([
            {
                'subset': c['subset'],
                'mode': c['mode'],
                'xi': c['xi_mode'],
                'folds': f"{c['measured_folds']}/{c['declared_folds']}",
                'mean AUC': (None if not c['measured_folds']
                             else round(c['mean_auc'], 4)),
                'spread': ('--' if c['auc_min'] is None
                           else f"{c['auc_min']:.3f}..{c['auc_max']:.3f}"),
                'lead (d)': (None
                             if c['mean_lead_time_days'] != c['mean_lead_time_days']
                             else round(c['mean_lead_time_days'], 1)),
                'absences': (', '.join(f"{k} x{v}" for k, v
                                       in c['unavailable_folds'].items())
                             or '--'),
            }
            for c in rows
        ], hide_index=True, width='stretch')

    if report['absences']:
        st.markdown('**Unavailable cells** — each is a result, not a gap')
        for reason, count in report['absences'].items():
            st.write(f"- `{reason}` × {count}")
    else:
        st.caption('Every declared fold was measured.')

    if report['unpublishable']:
        st.caption(f"{report['unpublishable']} unavailable rows are retained "
                   'in this report with their reasons. Only measured rows '
                   'from Tables A, B and C can be published as evaluation metrics.')

    with st.expander('The run as text'):
        st.code(report['rendered'])


def acquisition_panel(news_path: Path):
    """Who is fetching news, and what each source actually returned.

    Startup used to be silent about this. The worker was started by one
    launcher and not by another, so whether the screen showed live news
    depended on the command the operator happened to type, and the only
    clue was a heartbeat age nobody reads as "your IDE launch does not
    fetch". This says which of the situations it is in, in words.

    It describes NEWS ACQUISITION and nothing else. The market pillars,
    the live runtime and the archive are separate services with their own
    panels, and a green line here is not a statement about any of them.
    """
    from seraph.dashboard import news_service
    from seraph.news.acquisition import _now as news_now

    state = news_service.status()
    label = {'dashboard': 'This dashboard started a supervised worker.',
             'external': 'A worker was already running; this dashboard did '
                         'not start a second one.',
             'disabled': 'Acquisition is switched off for this session.',
             'failed': 'This dashboard could not start a worker.',
             'exited': 'The worker this dashboard started has exited.',
             'not_asked': 'No worker has been requested.'}
    st.write(f"**{label.get(state.get('owner'), state.get('owner'))}** "
             f"{state.get('reason', '')}")

    if not news_path.exists():
        st.info('No news store yet; the worker creates one on its first pass.')
        return
    store = NewsStore(news_path)
    worker = store.worker_state(news_now())
    shown = {'state': worker['state'], 'activity': worker.get('activity'),
             'passes': worker.get('sequence'),
             'last beat': worker.get('last_beat_at'),
             'age (min)': worker.get('age_minutes'),
             'detail': worker.get('detail')}
    st.caption('ACQUISITION WORKER — liveness only. `degraded` means the '
               'worker is polling and at least one source is failing.')
    st.write(shown)

    rows = []
    for source in store.sources():
        health = store.health(source.source_id)
        rows.append(dict(source=source.source_id, status=health.status,
                         last_success=health.last_success_at,
                         last_attempt=health.last_attempt_at,
                         consecutive_failures=health.consecutive_failures,
                         error=health.last_error))
    rows.sort(key=lambda r: (r['status'] != 'never_succeeded',
                             r['consecutive_failures'] == 0, r['source']))
    st.caption(f'PER-SOURCE OUTCOMES — {sum(1 for r in rows if r["consecutive_failures"])} '
               f'of {len(rows)} source(s) currently failing. A failing source '
               f'is degraded coverage; the others keep acquiring.')
    st.dataframe(rows, width='stretch', hide_index=True)


def news_only_panel(news_path: Path, role: str):
    """The news channel with no market decision to anchor it.

    Deliberately a DIFFERENT surface from the console's news tab, not the
    same one with a gap. The console's version is bound to a selected
    historical decision and answers "what was known then"; this one has no
    such anchor and answers "what is known now". Labelling them the same
    would be the substitution the whole mode discipline exists to prevent.
    """
    if not news_path.exists():
        st.info(f'No news store at `{news_path}`. `./launch_news.ps1` '
                f'registers the reviewed catalogue and starts the worker.')
        return
    from seraph.dashboard.news_view import build_news_payload
    from seraph.news.acquisition import _now as news_now
    store = NewsStore(news_path)
    master = load_master_data()[0]
    as_of = news_now()
    st.caption(f'CURRENT NEWS · no market decision is selected, so this is '
               f'the live news clock at {as_of}, not a reconstruction.')
    payload = build_news_payload(store, master, decision_ts=as_of,
                                 role=role, strict_replay=False)
    # `build_news_payload` returns `surfaces` / `source_coverage` /
    # `freshness`. It has NEVER returned a `channel` key, so the previous
    # `payload.get('channel')` was always empty and this panel reported
    # "Events visible now: 0" and "Sources reporting: 0" however full the
    # store was. The panel is only reachable with no archive store attached,
    # which is why a channel with 2,000+ eligible events read as nothing.
    signals = (payload.get('surfaces') or {}).get('signals') or {}
    events = signals.get('items') or []
    # The rail is paginated, so one page is not the count.
    pagination = signals.get('pagination') or {}
    coverage = payload.get('source_coverage') or {}
    freshness = payload.get('freshness') or {}
    columns = st.columns(3)
    columns[0].metric('Events visible now',
                      pagination.get('total', len(events)))
    columns[1].metric('Sources reporting',
                      coverage.get('covered', 0))
    columns[2].metric('Registered issuers', len(getattr(master, 'entities', {})))
    if coverage.get('total') is not None:
        st.caption(f"{coverage.get('covered', 0)} of {coverage['total']} "
                   f"registered feeds have been fetched; "
                   f"{len(coverage.get('uncovered') or [])} have not. A feed "
                   f"that failed is missing evidence, not an absence of risk.")
    if freshness:
        st.caption(
            f"Freshness: newest article "
            f"{freshness.get('newest_first_seen_at', 'unknown')} "
            f"({freshness.get('age_minutes', '?')} min old) · "
            f"{'STALE against policy' if freshness.get('stale') else 'within policy'}"
            f" · worker {freshness.get('worker_state', 'unknown')}")
    if events:
        st.dataframe([
            dict(published=e.get('published_at'),
                 first_seen=e.get('first_seen_at'),
                 source=_news_sources_of(e),
                 title=(e.get('headline') or '')[:140],
                 kind=e.get('event_type'))
            for e in events[:40]], width='stretch')
        if pagination.get('next_offset') is not None:
            st.caption(f"Showing {pagination.get('displayed', len(events))} of "
                       f"{pagination.get('total')} events at this clock.")
    else:
        st.info('The news store is attached and holds no event visible at '
                'this clock. That is an empty result, not a failure.')


def _news_sources_of(event: dict) -> str:
    """The event's source ids, whether the rail carries strings or records."""
    names = []
    for entry in event.get('sources') or []:
        if isinstance(entry, dict):
            names.append(str(entry.get('source_id') or entry.get('id') or ''))
        else:
            names.append(str(entry))
    return ', '.join(name for name in names if name) or '-'

def archive_console(path: Path):
    """The historical console. Returns False when there is nothing to show.

    Its empty states are now statements about THIS surface rather than about
    the whole application, because the live and news surfaces above it may
    well be working.
    """
    if not path.exists():
        st.info(f'No archive store at `{path}`. `python '
                f'scripts/run_prototype.py` produces one. The live and news '
                f'surfaces above do not depend on it.')
        return False
    if not _complete_runs(str(path)):
        st.info('The archive store is attached and holds no COMPLETE run. A '
                'run that is sealed but awaiting its report is not complete; '
                'resume the canonical command.')
        return False
    return True


def main():
    st.set_page_config(page_title='SERAPH',layout='wide')
    st.markdown('<style>.block-container{max-width:1900px;padding-top:1rem}</style>',unsafe_allow_html=True)
    st.title('SERAPH')
    st.caption('Historical model outputs + explicitly tagged fabricated previews. Local role switching is not authentication. Experimental warnings are not validated crisis predictions.')
    paths=store_paths()
    path=paths['archive']
    live_path=paths['live']
    # Exactly one supervised worker, whichever command started this app.
    # `launch_prototype.ps1` starts one; `.claude/launch.json` and a bare
    # `streamlit run` did not, so the same application had live news or a
    # frozen store depending on how it was launched. The call stands aside
    # when a launcher already owns a worker, and an OS lock -- not this
    # call -- is what guarantees there is only ever one.
    from seraph.dashboard import news_service
    news_service.ensure_worker(paths['news'])

    # First, and open by default: prediction and early warning is what SERAPH
    # is for. It sat behind a CLI and a separate research viewer while the
    # console opened on news acquisition, which inverted the system's own
    # stated purpose.
    with st.expander('PREDICTION & EARLY WARNING', expanded=True):
        prediction_panel()

    with st.expander('NEWS ACQUISITION', expanded=False):
        acquisition_panel(paths['news'])

    with st.expander('MARKET JOBS', expanded=False):
        market_jobs_panel()
    role=st.session_state.setdefault('console_role','retail')
    with st.expander('LIVE RUNTIME', expanded=live_path.exists()):
        live_revision=live_panel(live_path)
    if live_revision and st.session_state.get('live_revision')!=live_revision:
        # The revision moved, so there is genuinely new data. Record it rather
        # than rebuilding the page under the user: a silent rebase loses a
        # half-typed form, and the console keeps drafts across renders.
        st.session_state['live_revision']=live_revision
        st.session_state['live_revision_seen_at']=time.strftime('%H:%M:%S')
    if not archive_console(path):
        # No historical console, but the other two surfaces are independent
        # and may both be live. This is the branch U01's early return made
        # unreachable.
        with st.expander('NEWS CHANNEL', expanded=paths['news'].exists()):
            news_only_panel(paths['news'], role)
        st.caption(f"Configured stores — archive `{path}` "
                   f"({'present' if path.exists() else 'ABSENT'}) · live "
                   f"`{live_path}` ({'present' if live_path.exists() else 'ABSENT'}) "
                   f"· news `{paths['news']}` "
                   f"({'present' if paths['news'].exists() else 'ABSENT'}). "
                   f"Override with SERAPH_PROTOTYPE_STORE, SERAPH_LIVE_STORE "
                   f"and SERAPH_NEWS_STORE.")
        return
    store=RunStore(path)
    runs=_complete_runs(str(path))
    selected=st.selectbox('Run',[r['id'] for r in runs])
    manifest=next(r['manifest'] for r in runs if r['id']==selected)
    bundle=_bundle(str(path),selected,role)
    points=bundle['points']
    day=st.selectbox('Historical decision date',[p['date'] for p in points],index=len(points)-1)
    point=next(p for p in points if p['date']==day)
    context=(selected,day,role)
    if st.session_state.get('console_context')!=context:
        st.session_state['console_context']=context
        st.session_state.pop('console_result',None)
    from datetime import datetime
    from seraph.shared_types import IST
    from seraph.dashboard.console_backend import sector_analysis
    sector_basis = st.radio('Sector analysis basis',
        ['Selected market decision', 'Retrospective analytical archive'], horizontal=True,
        help='Archive mode shows measured historical activity computed later, without changing the selected historical score.')
    sector_archive_as_of = (datetime.now(IST).isoformat()
                           if sector_basis == 'Retrospective analytical archive' else None)
    if st.session_state.get('last_sector_basis') != sector_basis:
        st.session_state.setdefault('console_portfolios', {}).pop((selected, role), None)
        st.session_state['last_sector_basis'] = sector_basis
    portfolio=st.session_state.get('console_portfolios',{}).get((selected,role))
    measured = sector_analysis(point['evaluation_timestamp'], sector_archive_as_of)
    st.caption(measured['analysis_note'])
    if measured.get('available'):
        st.caption(f"Sector observations end {measured['input_end']} · artifact available {measured['available_at']} · {measured['mapping_basis']}")
    holdings = portfolio_context = None
    active_portfolio = st.session_state.get('active_portfolio')
    if active_portfolio and active_portfolio.get('role') != role:
        st.session_state.pop('active_portfolio', None)
        active_portfolio = None
    if active_portfolio:
        from seraph.dashboard.workspace_service import active_portfolio as resolve_portfolio
        try:
            resolved = resolve_portfolio(active_portfolio, role,
                                         at=point['evaluation_timestamp'], flags=measured['flags'])
            holdings, portfolio = resolved['holdings'], resolved['overlay']
            portfolio_context = resolved['context']
            st.caption(f"Active saved portfolio: {portfolio_context} · {resolved['note']}")
        except (ValueError, PermissionError) as exc:
            st.session_state.pop('active_portfolio', None)
            st.warning(f'Active portfolio unavailable: {exc}')
    news_path=paths['news']
    news_store=NewsStore(news_path) if news_path.exists() else None
    news_master=load_master_data()[0] if news_store is not None else None
    # `historical_decision` is listed first, so it is the default. Two
    # measured reasons. `current_news` is deliberately NOT cached --
    # `news_branch` skips its cache because the mode saves a snapshot --
    # so every render re-extracted events from ~4,600 documents: 12.8s a
    # render and a 29-32s role switch, against 0.5s here. It also wrote
    # one `news_snapshots` row per page view, 4,449 of them, which makes
    # a deliberate snapshot indistinguishable from an incidental one.
    # And against a replay point it is the inconsistent pairing: the
    # banner reads HISTORICAL REPLAY while the news clock is wall-clock.
    # `current_news` is unchanged and one click away.
    news_mode = st.radio('News clock', ['historical_decision', 'current_news'], horizontal=True,
        help='Historical news uses only evidence received by the selected market decision. Current news updates every 30 seconds with its own clock; it is not cached and saves a snapshot each render.')
    news_offset = st.number_input('News page (40 events per page)', min_value=1, value=1, step=1)
    from seraph.dashboard.institution_ui import panel as institution_panel
    institution_decomposition = institution_panel(role, flags=measured['flags'])
    from seraph.dashboard.network_ui import panel as network_panel
    directed_network = network_panel(role, point['evaluation_timestamp'])
    analysis_scope = (selected, day, role, news_mode, sector_basis, json.dumps(portfolio_context, sort_keys=True))
    if st.session_state.get('analysis_scope') != analysis_scope:
        st.session_state['analysis_scope'] = analysis_scope
        st.session_state.pop('console_result', None)
    with st.expander('MEASURED SECTOR ACTIVITY — FR14'):
        st.caption('Native intraday jump counts and declared historical baselines. News mechanisms remain separate.')
        if not measured['available']:
            st.info(measured.get('reason', 'No sectors have sufficient coverage or a positive measured baseline.'))
        st.json(measured)
    payload=project_run(point,manifest,points,role,
        log=bundle['log'],
        portfolio=portfolio,holdings=holdings,portfolio_context=portfolio_context,
        institution_decomposition=institution_decomposition, contagion_network=directed_network,
        sector_archive_as_of=sector_archive_as_of,
        result=st.session_state.get('console_result'),
        report=bundle['report'],
        news_store=news_store,news_master=news_master, news_mode=news_mode, news_offset=(news_offset-1)*40)
    st.caption(f'Run {selected[:16]} · decision {point["evaluation_timestamp"]} · role {role}')

    # T05/T08/T09: the durable workflows. Placed after the run/date/role
    # selection because every one of them is scoped to that selection --
    # a case is opened against THIS alert, a scenario's baseline is THIS
    # point -- and `dispatch` refuses a stale context.
    with st.expander('MY WORKSPACE — portfolios, scenarios, cases',
                     expanded=False):
        workflows_panel(store, point, role)
    # The FR35 evaluation surface. Last because it answers a different
    # question from everything above it: not "what is the risk now" but "what
    # has this instrument been shown to do", which is the question the
    # ablation exists for and the one a reader should reach deliberately.
    with st.expander('EVALUATION — FR35 ablation tables', expanded=False):
        experiment_panel(role)
    with st.expander('HEALTH — what is stale, what is broken', expanded=False):
        health_panel()
    st.caption(f'News: {news_mode} · {(payload.get("news") or {}).get("as_of", "unavailable")} · Market decision: {point["evaluation_timestamp"]}')
    # What the last manual refresh actually achieved. A refresh that could not
    # reach every source must say which ones, or it implies a completeness it
    # did not deliver.
    # Acquisition is asked for, not performed here. The page acknowledges
    # immediately and reports what the worker is doing, rather than blocking a
    # web request on eleven network fetches.
    _asked = st.session_state.get('news_acquire_request')
    if _asked and news_store is not None:
        _progress = (news_store if isinstance(news_store, NewsStore)
                     else NewsStore(news_store)).acquisition_progress(
            _asked.get('request_id'))
        _state = _progress.get('state', 'unknown')
        if _asked.get('state') == 'rate_limited':
            st.caption(f"Acquisition not requested: {_asked.get('note', '')}")
        elif _state in ('pending', 'running'):
            st.info(f"Acquisition requested ({_state}); the worker is serving "
                    f"it. This page keeps showing stored data until it lands.")
        elif _state == 'done':
            _done = _progress.get('progress') or {}
            _line = (f"Acquisition finished: "
                     f"{len(_done.get('fetched') or [])} fetched, "
                     f"{len(_done.get('unchanged') or [])} unchanged, "
                     f"{_done.get('new_stories', 0)} new stor(y/ies)")
            _bad = ((_done.get('failed') or {}), (_done.get('timed_out') or []),
                    (_done.get('skipped_for_budget') or []))
            if any(_bad):
                _line += (f" — failed: {', '.join(_bad[0]) or 'none'}"
                          f"; timed out: {', '.join(_bad[1]) or 'none'}"
                          f"; NOT contacted: {', '.join(_bad[2]) or 'none'}")
                st.warning(_line)
            else:
                st.caption(_line)
    event=console(payload=payload,key='original_console',default=None)
    if isinstance(event,dict) and event.get('id')!=st.session_state.get('console_last_event'):
        st.session_state['console_last_event']=event.get('id')
        try:
            if event.get('run_id')!=selected or event.get('date')!=day:
                raise ValueError('Stale request; retry for the selected run and date')
            # Three distinct operations. Only `news_acquire` touches a
            # network, and even it does not fetch here -- it QUEUES a request
            # that the worker serves, so N browser tabs produce one
            # acquisition instead of N fetch storms.
            if event.get('op') in ('news_project', 'news_refresh'):
                # Re-project stored data. This is what the 30-second display
                # timer does; it was wired to a forced fetch of every source,
                # per tab. `news_refresh` is accepted as the old name.
                _news_sources.clear()
                st.rerun()
            if event.get('op')=='news_acquire':
                if news_store is None:
                    raise ValueError('No news store is connected')
                # NOT `from ... import NewsStore`: that name is already bound
                # at module level, and re-importing it inside this function
                # makes it local for the WHOLE function -- the
                # `NewsStore(news_path)` call further up then raised
                # UnboundLocalError and the console failed to render.
                from seraph.news.acquisition import _now as _news_now
                # Same defect, same fix: this is already an open store.
                _acq = (news_store if isinstance(news_store, NewsStore)
                        else NewsStore(news_store))
                _asked = _acq.request_acquisition(
                    reason='console', requested_by='console', now=_news_now())
                st.session_state['news_acquire_request'] = _asked
                st.rerun()
            # --- the role ACTIONS -----------------------------------
            # A review queue on screen is not a review workflow and a
            # scenario function nothing can supply inputs to is not a
            # scenario feature. These three are what make them one. The
            # rules about who may do what live in seraph/news/workflows.py,
            # not here, so they can be tested without a browser.
            if event.get('op') in ('news_review', 'news_scenario', 'news_export'):
                if news_store is None:
                    raise ValueError('No news store is connected')
                result = _news_action(event, role, news_store, news_master,
                                      payload, st.session_state.setdefault(
                                          'news_analyses', {}))
                # The console correlates a reply to its request by
                # `context.request_id`; without it the page never
                # acknowledges the operation and the status line reports
                # whatever the PREVIOUS one left behind.
                result.setdefault('context', dict(
                    run_id=selected, date=day, role=role,
                    request_id=event.get('id')))
                st.session_state['console_result'] = result
            elif event.get('op')=='role':
                new_role=event.get('role')
                if new_role not in ('retail','institutional','regulator'):raise ValueError('Unknown role')
                st.session_state['console_role']=new_role
            else:
                result=dispatch(store,point,role,event,sector_archive_as_of=sector_archive_as_of)
                st.session_state['console_result']=result
                if result['kind']=='portfolio':
                    st.session_state.pop('active_portfolio', None)
                    st.session_state.setdefault('console_portfolios',{})[(selected,role)]=result['value']
                # A write changed durable state this bundle has cached.
                if result['kind']=='action':
                    _bundle.clear()
        except (ValueError,TypeError,KeyError,PermissionError) as exc:
            # PermissionError included: a role action sent while the role
            # is mid-switch must come back as a readable refusal, not as an
            # uncaught exception that replaces the whole console.
            st.session_state['console_result']={
                'error':str(exc),
                'context':dict(run_id=selected,date=day,role=role,
                               request_id=event.get('id'))}
        st.rerun()
    if not point['composite']:st.warning('No composite: original inputs unavailable.')
    if portfolio is None and point['portfolio'] is None:st.info('No user holdings supplied. Use TOOLS in the console to calculate portfolio coverage.')
    news=payload.get('news') or {}
    if news.get('status')=='connected':
        st.caption('News channel CONNECTED: '
                   +', '.join(news.get('connected_surfaces') or [])
                   +'. Still fabricated: '
                   +(', '.join(news.get('preview_surfaces') or []) or 'none')
                   +'. Original fitted model artifacts are reused in historical '
                    'mode; PostgreSQL fresh-data execution is not verified.')
    elif news.get('status')=='empty':
        # Connected but with nothing to show at THIS decision time is not the
        # same as having no news channel at all, and conflating them hides
        # whichever one is actually true.
        st.caption('News channel connected, nothing visible at this decision '
                   'time ('+str(news.get('reason'))+'). Map/sector previews '
                   'remain fabricated.')
    else:
        st.caption('News channel not connected ('+str(news.get('reason'))+'). '
                   'Map/sector previews remain fabricated. Original fitted '
                   'model artifacts are reused in historical mode.')


if __name__=='__main__': main()
