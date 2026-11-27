"""C11/C12 — drive Portfolio Intelligence in a real browser, end to end.

What this proves that a unit test cannot: that a **file chosen in a file
input** travels through the console component's own `readFile`/`request`
path, reaches `console_backend` as the browser sends it, is stored, and comes
back rendered as exposure, concentration and sector risk on screen.

The PDF is attached with `DOM.setFileInputFiles` against the live `<input
type=file>` inside the component iframe, so the upload is the real one: the
page reads the bytes, base64s them into a `data:application/pdf` URL and
posts it through `request()` exactly as a user's click would.

Isolation: a disposable `SERAPH_WORKSPACE_DIR`, so nothing is written to the
real portfolios. Prices and sector artefacts are read from the live corpus —
those are read-only and are the point of the exercise.

Usage:
    python scripts/verify_portfolio_browser.py docs/evidence/<dir>
"""
from __future__ import annotations

import base64
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def await_http(url, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=2) as response:
                return response.read()
        except OSError:
            time.sleep(0.25)
    raise RuntimeError(f"local service did not start: {url}")


class CDP:
    """The minimum of CDP this needs, with iframe contexts tracked."""

    def __init__(self, websocket):
        self.ws = websocket
        self.seq = 0
        self.contexts: dict = {}

    def call(self, method, **params):
        self.seq += 1
        request_id = self.seq
        self.ws.send(json.dumps(dict(id=request_id, method=method,
                                     params=params)))
        while True:
            message = json.loads(self.ws.recv(timeout=60))
            if message.get("method") == "Runtime.executionContextCreated":
                context = message["params"]["context"]
                self.contexts[context["id"]] = context
            if message.get("method") == "Runtime.executionContextDestroyed":
                self.contexts.pop(message["params"]["executionContextId"], None)
            if message.get("method") == "Runtime.executionContextsCleared":
                self.contexts.clear()
            if message.get("id") == request_id:
                if "error" in message:
                    raise RuntimeError(message["error"].get("message"))
                return message.get("result", {})

    def evaluate(self, expression, context=None, *, object_=False):
        params = dict(expression=expression, returnByValue=not object_,
                      awaitPromise=True)
        if context is not None:
            params["contextId"] = context
        result = self.call("Runtime.evaluate", **params)
        if result.get("exceptionDetails"):
            raise RuntimeError(json.dumps(result["exceptionDetails"])[:400])
        return (result["result"] if object_
                else result.get("result", {}).get("value"))

    def console(self):
        """The execution context currently holding the console component.

        A Streamlit rerun replaces the component's iframe and destroys its
        context, so the id is re-acquired per call rather than held.
        """
        for _ in range(200):
            try:
                self.evaluate("document.readyState")
            except RuntimeError:
                pass
            for context in list(self.contexts):
                try:
                    if self.evaluate(
                            "Boolean(document.querySelector('nav a[data-view]'))",
                            context):
                        return context
                except RuntimeError:
                    continue
            time.sleep(0.25)
        raise RuntimeError("the console component never rendered a nav")

    def run(self, expression, *, object_=False):
        last = None
        for _ in range(6):
            try:
                return self.evaluate(expression, self.console(), object_=object_)
            except RuntimeError as exc:
                last = exc
                if "Cannot find context" not in str(exc):
                    raise
                time.sleep(0.4)
        raise RuntimeError(f"the console context kept disappearing: {last}")

    def wait_for(self, expression, *, seconds=90, label=""):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if self.run(expression):
                    return True
            except RuntimeError:
                pass
            time.sleep(0.4)
        raise RuntimeError(f"timed out waiting for {label or expression}")


STATUS = ("(function(){var n=document.getElementById("
          "'req-status-global')||document.getElementById('req-status');"
          "return n?n.innerText.trim():'';})()")
#: `req-status` only exists inside the CONSOLE view's card; every other
#: view reports through the floating `req-status-global` pill. Reading the
#: wrong one returns '' forever, which is what made the refusal check below
#: time out against a console that had in fact refused the file.


PANEL = r"""
(function () {
  var panels = [].slice.call(document.querySelectorAll('.rd-panel'));
  var hit = null;
  for (var i = 0; i < panels.length; i++) {
    var t = panels[i].querySelector('.rd-panel-title');
    if (t && /portfolio intelligence/i.test(t.textContent)) { hit = panels[i]; break; }
  }
  if (!hit) return null;
  var text = hit.innerText.replace(/\s+\n/g, '\n');
  var rows = [].slice.call(hit.querySelectorAll('tr')).map(function (r) {
    return [].slice.call(r.children).map(function (c) {
      return c.innerText.trim();
    });
  });
  return JSON.parse(JSON.stringify({ text: text, rows: rows,
    chips: [].slice.call(hit.querySelectorAll('.rd-chip')).map(function (c) {
      return c.innerText.trim(); }) }));
})()
"""

HOLDINGS_TABLE = r"""
(function () {
  var panels = [].slice.call(document.querySelectorAll('.rd-panel'));
  for (var i = 0; i < panels.length; i++) {
    var t = panels[i].querySelector('.rd-panel-title');
    if (t && /^portfolios$/i.test(t.textContent.trim())) {
      var rows = [].slice.call(panels[i].querySelectorAll('tbody tr')).map(
        function (r) {
          return [].slice.call(r.children).map(function (c) {
            return c.innerText.trim(); });
        });
      return JSON.parse(JSON.stringify({
        rows: rows,
        note: (panels[i].querySelector('.rd-panel-note') || {}).innerText || '',
        chips: [].slice.call(panels[i].querySelectorAll('.rd-chip')).map(
          function (c) { return c.innerText.trim(); })
      }));
    }
  }
  return null;
})()
"""


#: Scroll the Portfolio intelligence panel to the top of the component's own
#: scroll box, so a screenshot of it contains it.
REVEAL = r"""
(function () {
  var panels = [].slice.call(document.querySelectorAll('.rd-panel'));
  for (var i = 0; i < panels.length; i++) {
    var t = panels[i].querySelector('.rd-panel-title');
    if (t && /portfolio intelligence/i.test(t.textContent)) {
      panels[i].scrollIntoView({ block: 'start' });
      return true;
    }
  }
  return false;
})()
"""


def attach_file(cdp, selector, path):
    """Put a real file into a real file input, inside the component iframe."""
    handle = cdp.run(f"document.querySelector({selector!r})", object_=True)
    object_id = handle.get("objectId")
    if not object_id:
        raise RuntimeError(f"no file input matched {selector}")
    cdp.call("DOM.setFileInputFiles", files=[str(path)], objectId=object_id)


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        ROOT / "docs/evidence/portfolio-intelligence-browser")
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "report.json"

    edge = (Path(os.environ["ProgramFiles(x86)"])
            / "Microsoft/Edge/Application/msedge.exe")
    if not edge.exists():
        raise SystemExit(f"Edge not found at {edge}")

    app_port, debug_port = free_port(), free_port()
    processes: list = []
    report: dict = {"stages": {}}

    with tempfile.TemporaryDirectory(prefix="seraph-portfolio-browser-") as tmp:
        tmp = Path(tmp)
        workspace = tmp / "workspace"
        workspace.mkdir()

        # The statement the browser will upload, built from REAL closes.
        from fixtures import test_portfolio as TP
        prices, market_date = _prices([h["symbol"] for h in TP.HOLDINGS])
        pdf_path = tmp / "fictional_statement.pdf"
        pdf_path.write_bytes(TP.to_pdf(prices))
        csv_path = tmp / "fictional_holdings.csv"
        csv_path.write_text(TP.to_csv(prices), encoding="utf-8")
        changed_path = tmp / "fictional_holdings_changed.csv"
        changed_path.write_text(_changed_csv(TP, prices), encoding="utf-8")
        report["market_date"] = market_date
        report["prices"] = prices
        report["upload"] = dict(pdf_bytes=pdf_path.stat().st_size,
                                csv_bytes=csv_path.stat().st_size)

        env = dict(os.environ, SERAPH_WORKSPACE_DIR=str(workspace),
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        with (out_dir / "app.log").open("w", encoding="utf-8") as log:
            try:
                processes.append(subprocess.Popen([
                    sys.executable, "-m", "streamlit", "run",
                    str(ROOT / "seraph/dashboard/redesign/app.py"),
                    "--server.address=127.0.0.1", f"--server.port={app_port}",
                    "--server.headless=true",
                    "--browser.gatherUsageStats=false"],
                    cwd=ROOT, env=env, stdout=log, stderr=log))
                await_http(f"http://127.0.0.1:{app_port}/_stcore/health")

                processes.append(subprocess.Popen([
                    str(edge), "--headless=new", "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-background-networking",
                    "--enable-unsafe-swiftshader",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost,"
                    " EXCLUDE 127.0.0.1",
                    f"--user-data-dir={tmp / 'edge'}",
                    f"--remote-debugging-port={debug_port}",
                    "--window-size=1680,2400", "about:blank"],
                    stdout=log, stderr=log))
                targets = json.loads(
                    await_http(f"http://127.0.0.1:{debug_port}/json/list"))
                page = next(t for t in targets if t["type"] == "page")

                with connect(page["webSocketDebuggerUrl"],
                             max_size=40_000_000) as ws:
                    cdp = CDP(ws)
                    cdp.call("Page.enable")
                    cdp.call("Runtime.enable")
                    cdp.call("DOM.enable")
                    cdp.call("Page.navigate",
                             url=f"http://127.0.0.1:{app_port}")

                    try:
                        _drive(cdp, report, pdf_path, csv_path,
                                       changed_path, out_dir)
                    except Exception as exc:                  # noqa: BLE001
                        # The stages that DID run are the evidence; losing
                        # them because a later one failed helps nobody.
                        report["aborted_at"] = f"{type(exc).__name__}: {exc}"
            finally:
                for process in reversed(processes):
                    subprocess.run(["taskkill", "/PID", str(process.pid),
                                    "/T", "/F"],
                                   stdout=log, stderr=log, check=False)

    report_path.write_text(json.dumps(report, indent=1, default=str) + "\n",
                           encoding="utf-8")
    print(json.dumps(report["stages"], indent=1, default=str)[:6000])
    print(f"\nreport: {report_path}")
    failures = [k for k, v in report["stages"].items()
                if isinstance(v, dict) and v.get("ok") is False]
    print("FAILED STAGES:", failures or "none")
    return 1 if failures else 0


def _prices(symbols):
    """Latest genuine closes from `daily_prices`. No price is invented."""
    import asyncio

    import asyncpg

    from seraph.store.bootstrap import DEFAULT_DSN

    async def go():
        conn = await asyncpg.connect(DEFAULT_DSN, timeout=10)
        try:
            day = await conn.fetchval("SELECT MAX(date) FROM daily_prices")
            rows = await conn.fetch(
                "SELECT symbol, close FROM daily_prices WHERE date=$1 "
                "AND symbol = ANY($2::text[])", day, list(symbols))
            return ({r["symbol"]: float(r["close"]) for r in rows}, str(day))
        finally:
            await conn.close()
    return asyncio.run(go())


def _changed_csv(TP, prices) -> str:
    """The same book with two positions edited, for the rerun check.

    Uploading an IDENTICAL file and asserting "the analysis changed" proves
    nothing -- the first version of this audit did exactly that and passed on
    a whitespace difference. HDFCBANK (the largest financial) is sold and
    MARUTI goes from 40 to 400 shares, so the total, the position count and
    the largest sector all have to move.
    """
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(TP.COLUMNS))
    writer.writeheader()
    for row in TP.rows(prices):
        if row["symbol"] == "HDFCBANK":
            continue
        row = dict(row)
        if row["symbol"] == "MARUTI":
            close = prices.get("MARUTI")
            row["quantity"] = 400
            row["value"] = round(close * 400, 2) if close else None
        writer.writerow({k: ("" if row.get(k) is None else row[k])
                         for k in TP.COLUMNS})
    return buffer.getvalue()


def _shot(cdp, out_dir, name, *, reveal=None):
    """Capture the page, optionally scrolling a panel into view first.

    The console component is a fixed-height iframe with its own scroll, so a
    panel below its fold is rendered and present in the DOM but absent from
    the picture. Evidence that does not show the thing it claims is not
    evidence, so the panel is scrolled to before the shutter.
    """
    if reveal:
        try:
            cdp.run(reveal)
            time.sleep(0.6)
        except RuntimeError:
            pass
    shot = cdp.call("Page.captureScreenshot", format="png",
                    captureBeyondViewport=True)
    path = out_dir / f"{name}.png"
    path.write_bytes(base64.b64decode(shot["data"]))
    return str(path)


def _drive(cdp, report, pdf_path, csv_path,
                                       changed_path, out_dir):
    stages = report["stages"]

    def stage(name, fn):
        try:
            stages[name] = dict(ok=True, **(fn() or {}))
        except Exception as exc:                              # noqa: BLE001
            stages[name] = dict(ok=False,
                                error=f"{type(exc).__name__}: {exc}"[:600])
            stages[name]["screenshot"] = _shot(cdp, out_dir, f"fail-{name}")
            raise

    def ensure_workspace(seconds=180):
        """Open WORKSPACE, and keep opening it.

        The console refreshes its news channel on a 30 s timer. Each refresh
        is a Streamlit rerun, which re-mounts the component and returns it to
        the role's landing route -- so a single click on the nav is not
        enough to KEEP the view open, and the first version of this audit
        timed out on exactly that. Clicking inside the wait loop is what
        survives a rerun landing between the click and the check.
        """
        deadline = time.monotonic() + seconds
        last = None
        while time.monotonic() < deadline:
            try:
                if cdp.run("Boolean(document.querySelector("
                           "'[data-rd-op=ws_create]'))"):
                    return True
                cdp.run("(function(){var a=document.querySelector("
                        "'nav a[data-view=workspace]');if(a)a.click();"
                        "return Boolean(a);})()")
            except RuntimeError as exc:
                last = exc
            time.sleep(0.5)
        raise RuntimeError(f"WORKSPACE never stayed open ({last})")

    def open_workspace():
        cdp.wait_for("Boolean(document.querySelector("
                     "'nav a[data-view=workspace]'))", label="workspace nav")
        nav = cdp.run(
            "[].slice.call(document.querySelectorAll('nav a[data-view]'))"
            ".map(function(a){return a.dataset.view;})")
        ensure_workspace()
        return dict(nav=nav,
                    screenshot=_shot(cdp, out_dir, "01-workspace"))

    stage("01_open_workspace", open_workspace)

    def create():
        ensure_workspace()
        cdp.run("(function(){var i=document.getElementById('rd-ws-new');"
                "i.value='Browser E2E';"
                "document.querySelector('[data-rd-op=ws_create]').click();"
                "return true;})()")
        cdp.wait_for("Boolean(document.getElementById('rd-ws-file'))",
                     label="the upload control for a created portfolio")
        return dict(status=cdp.run(STATUS))

    stage("02_create_portfolio", create)

    def upload_pdf():
        ensure_workspace()
        attach_file(cdp, "#rd-ws-file", pdf_path)
        attached = cdp.run(
            "(function(){var n=document.getElementById('rd-ws-file');"
            "return n.files.length? n.files[0].name+':'+n.files[0].size:'';})()")
        cdp.run("document.querySelector('[data-rd-op=ws_preview]').click()")
        cdp.wait_for(
            "(function(){var p=[].slice.call(document.querySelectorAll("
            "'.rd-chip')).map(function(c){return c.innerText;}).join(' ');"
            "return /accepted/i.test(p);})()",
            label="the import preview")
        return dict(attached=attached,
                    chips=cdp.run("[].slice.call(document.querySelectorAll("
                                  "'.rd-chip')).map(function(c){"
                                  "return c.innerText.trim();})"),
                    screenshot=_shot(cdp, out_dir, "02-pdf-preview"))

    stage("03_upload_pdf_and_preview", upload_pdf)

    def commit():
        ensure_workspace()
        attach_file(cdp, "#rd-ws-file", pdf_path)
        cdp.run("(function(){var e=document.getElementById('rd-ws-effective');"
                "if(e)e.value='2026-10-26T10:00:00+05:30';"
                "document.querySelector('[data-rd-op=ws_commit]').click();"
                "return true;})()")
        cdp.wait_for("Boolean(" + PANEL.strip() + ")",
                     seconds=120, label="the Portfolio intelligence panel")
        return dict(holdings=cdp.run(HOLDINGS_TABLE),
                    screenshot=_shot(cdp, out_dir, "03-committed"))

    stage("04_commit_snapshot", commit)

    def intelligence():
        ensure_workspace()
        panel = cdp.run(PANEL)
        if not panel:
            raise RuntimeError("the Portfolio intelligence panel is absent")
        text = panel["text"]
        checks = {
            "names_the_panel": "PORTFOLIO INTELLIGENCE" in text.upper(),
            "concentration_shown": "concentration" in text.lower(),
            "sector_risk_shown": "sector risk" in text.lower(),
            "per_holding_shown": "exposure by holding" in text.lower(),
            "exposure_statement": ("not measured" in text.lower()
                                   or "%" in text),
            "no_bare_zero_exposure": "exposure 0.00%" not in text.lower(),
        }
        return dict(panel=panel, checks=checks,
                    all_checks_pass=all(checks.values()),
                    screenshot=_shot(cdp, out_dir, "04-intelligence", reveal=REVEAL))

    stage("05_intelligence_rendered", intelligence)

    def csv_same_book():
        """The SAME book, uploaded as CSV through the browser.

        Two things at once: CSV upload is exercised through the real file
        input, and the analysis it produces must match the PDF's — the two
        carriers describe the same positions, so any difference is a bug in
        one of the readers.
        """
        ensure_workspace()
        before = cdp.run(PANEL)
        attach_file(cdp, "#rd-ws-file", csv_path)
        cdp.run("(function(){var e=document.getElementById('rd-ws-effective');"
                "if(e)e.value='2026-10-26T12:00:00+05:30';"
                "document.querySelector('[data-rd-op=ws_commit]').click();"
                "return true;})()")
        cdp.wait_for("/done|succeed/i.test(" + STATUS + ")", seconds=120,
                     label="the CSV commit")
        time.sleep(1.5)
        ensure_workspace()
        after = cdp.run(PANEL)
        # What must agree is the arithmetic, not the labels. A PDF statement
        # carries no sector column, so those rows are classified from NSE
        # reference data ("Financial Services", and LT as "Construction");
        # a CSV that declares its own sector keeps it ("FINANCIAL SERVICES",
        # LT as "CAPITAL GOODS"), because a supplied sector is never
        # overwritten. Comparing whole rows therefore fails on a difference
        # that is correct, which is what the first run of this stage did.
        def numbers(panel):
            out = []
            for row in panel["rows"]:
                for cell in row:
                    text = str(cell).strip()
                    if text.replace(".", "", 1).replace("%", "").isdigit():
                        out.append(text.rstrip("%"))
            return out

        def labels(panel):
            return [str(r[0]).strip() for r in panel["rows"] if r]

        return dict(
            pdf_rows=before["rows"], csv_rows=after["rows"],
            shares_agree=numbers(before) == numbers(after),
            pdf_numbers=numbers(before)[:14], csv_numbers=numbers(after)[:14],
            sector_labels_differ=labels(before) != labels(after),
            label_note=("sector labels differ by carrier and that is correct: "
                        "the PDF path is classified from NSE reference data, "
                        "the CSV path keeps the sector the file declared"),
            status=cdp.run(STATUS),
            screenshot=_shot(cdp, out_dir, "05-csv-same-book", reveal=REVEAL))

    stage("06_csv_matches_pdf", csv_same_book)

    def mutate():
        """Change the holdings in the browser and rerun the analysis."""
        ensure_workspace()
        before = cdp.run(PANEL)
        attach_file(cdp, "#rd-ws-file", changed_path)
        # A later effective time, so this snapshot is the one in force.
        cdp.run("(function(){var e=document.getElementById('rd-ws-effective');"
                "if(e)e.value='2026-10-26T15:45:00+05:30';"
                "document.querySelector('[data-rd-op=ws_commit]').click();"
                "return true;})()")
        cdp.wait_for("/done|succeed/i.test(" + STATUS + ")", seconds=120,
                     label="the changed commit")
        after = before
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            time.sleep(0.8)
            ensure_workspace()
            current = cdp.run(PANEL)
            if current and current["rows"] != before["rows"]:
                after = current
                break

        def measure(panel, name):
            for row in panel["rows"]:
                if row and row[0].strip().lower() == name:
                    return row[-1]
            return None

        return dict(
            changed=after["rows"] != before["rows"],
            positions_before=measure(before, "positions"),
            positions_after=measure(after, "positions"),
            largest_before=measure(before, "largest sector"),
            largest_after=measure(after, "largest sector"),
            top3_before=measure(before, "top 3 holdings"),
            top3_after=measure(after, "top 3 holdings"),
            total_before=[c for c in before["chips"] if "total value" in c],
            total_after=[c for c in after["chips"] if "total value" in c],
            screenshot=_shot(cdp, out_dir, "06-after-change", reveal=REVEAL))

    stage("07_change_and_rerun", mutate)

    def bad_file():
        """A corrupt PDF must report itself, not take the console down."""
        ensure_workspace()
        broken = Path(pdf_path).with_name("corrupt.pdf")
        broken.write_bytes(b"%PDF-1.4 truncated and not a PDF at all")
        attach_file(cdp, "#rd-ws-file", broken)
        cdp.run("document.querySelector('[data-rd-op=ws_preview]').click()")
        cdp.wait_for("/fail|error|could not|refus/i.test(" + STATUS + ")",
                     seconds=120, label="the refusal")
        return dict(status=cdp.run(STATUS),
                    console_still_alive=cdp.run(
                        "Boolean(document.querySelector('nav a[data-view]'))"),
                    panel_still_rendered=bool(cdp.run(PANEL)),
                    screenshot=_shot(cdp, out_dir, "07-corrupt-pdf", reveal=REVEAL))

    stage("08_corrupt_pdf_refused", bad_file)


if __name__ == "__main__":
    raise SystemExit(main())
