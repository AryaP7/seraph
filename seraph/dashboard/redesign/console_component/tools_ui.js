/* C12 — SERAPH Tools, rebuilt as an analytical workspace (FR43-FR49).
   ======================================================================
   ADDITIVE. `bridge.js` delegates to `window.SERAPH_TOOLS` when this file
   is present and falls back to its original implementation when it is not,
   so removing the <script> tag restores the previous page exactly.

   WHAT IS AND IS NOT CHANGED
   --------------------------
   The operations are untouched. Every button here sends the same op, with
   the same argument shape, to the same backend:

       portfolio  {holdings:[{symbol,value,sector,quantity?}]}
       shock      {pillar, magnitude, horizon}
       policy     {xi_path:[[...]]}
       action     {operation, action}

   What changed is how a person supplies those arguments and reads the
   answer. The page asked for a JSON array pasted into a textarea, showed
   the defensive playbook as `JSON.stringify` output, and rendered every
   tool as one long document. None of that was a limitation of the
   backend — the backend has always taken a list of holdings.

   Three things this file is careful about:
     * the holdings editor builds the SAME list the textarea did, and the
       textarea is still there under "Advanced import" for anyone who
       prefers it;
     * the stress test refuses to run against a model component that was
       not used for the selected observation, and says why, rather than
       silently returning an unchanged score;
     * nothing invents a price, a sector or an expected return. The symbol
       and sector lookup is NSE's own published constituent list, and an
       unlisted symbol is accepted and marked as unlisted rather than
       rejected or guessed at.
   ====================================================================== */
(function () {
  "use strict";

  var TOOL = null;              /* which tool is open                     */
  var ROWS = null;              /* holdings being edited                  */
  var SEQ = 0;
  var IMPORT_ERR = "";

  function F() { return window.SERAPH_FMT; }
  function esc(s) {
    var f = F();
    if (f) return f.esc(s);
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c];
    });
  }
  function ref(data) {
    return (data && data.workspaces && data.workspaces.reference) || {};
  }

  /* ---- the tool set ---------------------------------------------------
     `need` gates a tool by role exactly as the previous page did. */
  function catalogue(data) {
    var pro = data.role !== "retail";
    var reg = data.role === "regulator";
    var list = [
      { id: "portfolio", name: "Portfolio exposure",
        blurb: "Enter holdings and measure what they are exposed to.",
        need: true },
      { id: "stress", name: "Stress test simulator",
        blurb: "Apply a hypothetical shock to one model input.",
        need: pro },
      { id: "playbook", name: "Defensive playbook",
        blurb: "Suggested defensive action and its validation status.",
        need: pro },
      { id: "flow", name: "Institutional flow",
        blurb: "Institutional and residual flow decomposition.",
        need: pro },
      { id: "policy", name: "Policy path scenario",
        blurb: "Run an explicit hypothetical regime path.", need: reg },
      { id: "journal", name: "Action journal",
        blurb: "Record a supervisory annotation against this alert.",
        need: reg },
      { id: "result", name: "Last operation",
        blurb: "The most recent result returned by the backend.",
        need: true }
    ];
    return list.filter(function (t) { return t.need; });
  }

  /* ---- holdings -------------------------------------------------------- */
  function blankRow() {
    return { id: ++SEQ, symbol: "", sector: "", value: "", quantity: "" };
  }
  function ensureRows() {
    if (!ROWS) ROWS = [blankRow(), blankRow(), blankRow()];
    return ROWS;
  }
  function rowErrors(r) {
    var errs = [];
    if (!String(r.symbol).trim()) errs.push("symbol");
    var v = Number(r.value);
    if (!String(r.value).trim() || !isFinite(v) || v <= 0) errs.push("value");
    if (String(r.quantity).trim() !== "" && !(Number(r.quantity) > 0)) {
      errs.push("quantity");
    }
    return errs;
  }
  function filledRows() {
    return ensureRows().filter(function (r) {
      return String(r.symbol).trim() || String(r.value).trim();
    });
  }
  /* The exact list the textarea used to carry. */
  function holdingsPayload() {
    return filledRows().map(function (r) {
      var out = { symbol: String(r.symbol).trim().toUpperCase(),
                  value: Number(r.value) };
      if (String(r.sector).trim()) out.sector = String(r.sector).trim();
      if (String(r.quantity).trim()) out.quantity = Number(r.quantity);
      return out;
    });
  }

  function holdingsSummary(data) {
    var rows = filledRows().filter(function (r) { return !rowErrors(r).length; });
    var total = rows.reduce(function (a, r) { return a + Number(r.value); }, 0);
    var sectors = {};
    rows.forEach(function (r) {
      var s = String(r.sector).trim() || "Not classified";
      sectors[s] = (sectors[s] || 0) + Number(r.value);
    });
    var names = Object.keys(sectors);
    var top = names.sort(function (a, b) { return sectors[b] - sectors[a]; })[0];
    var index = {};
    ((ref(data).symbols) || []).forEach(function (s) { index[s.symbol] = s; });
    var unlisted = rows.filter(function (r) {
      return !index[String(r.symbol).trim().toUpperCase()]; }).length;
    return {
      count: rows.length, total: total, sectors: names.length,
      top: top, topShare: top && total ? sectors[top] / total : null,
      unlisted: unlisted, breakdown: names.map(function (n) {
        return { sector: n, value: sectors[n],
                 share: total ? sectors[n] / total : 0 }; })
    };
  }

  function slab(label, value, unit) {
    return '<div class="tl-slab"><div class="l">' + esc(label) + "</div>"
      + '<div class="v">' + value + "</div>"
      + (unit ? '<div class="u">' + esc(unit) + "</div>" : "") + "</div>";
  }

  function portfolioTool(data) {
    var R = ref(data);
    var rows = ensureRows();
    var sum = holdingsSummary(data);
    var sectorOpts = (R.sectors || []).map(function (s) {
      return '<option value="' + esc(s) + '">'; }).join("");
    var symbolOpts = (R.symbols || []).slice(0, 600).map(function (s) {
      return '<option value="' + esc(s.symbol) + '">' + esc(s.name)
        + "</option>"; }).join("");

    var body = '<datalist id="tl-symbols">' + symbolOpts + "</datalist>"
      + '<datalist id="tl-sectors">' + sectorOpts + "</datalist>"
      + '<table class="tl-table"><thead><tr>'
      + "<th>Company or symbol</th><th>Sector</th>"
      + "<th class=\"n\">Market value</th><th class=\"n\">Quantity</th>"
      + "<th></th></tr></thead><tbody>"
      + rows.map(function (r) {
          var errs = rowErrors(r);
          var touched = String(r.symbol).trim() || String(r.value).trim();
          var bad = touched && errs.length;
          return '<tr data-row="' + r.id + '"' + (bad ? ' class="bad"' : "")
            + ">"
            + '<td><input list="tl-symbols" data-f="symbol" value="'
            + esc(r.symbol) + '" placeholder="e.g. RELIANCE"'
            + (touched && errs.indexOf("symbol") >= 0 ? ' class="err"' : "")
            + "></td>"
            + '<td><input list="tl-sectors" data-f="sector" value="'
            + esc(r.sector) + '" placeholder="auto from symbol"></td>'
            + '<td class="n"><input data-f="value" type="number" min="0" '
            + 'step="any" value="' + esc(r.value) + '" placeholder="0.00"'
            + (touched && errs.indexOf("value") >= 0 ? ' class="err"' : "")
            + "></td>"
            + '<td class="n"><input data-f="quantity" type="number" min="0" '
            + 'step="any" value="' + esc(r.quantity) + '" placeholder="—"'
            + (errs.indexOf("quantity") >= 0 ? ' class="err"' : "")
            + "></td>"
            + '<td><button class="tl-x" data-del="' + r.id
            + '" title="Remove this holding">×</button></td></tr>';
        }).join("")
      + "</tbody></table>"
      + '<div class="tl-actions">'
      + '<button class="tl-ghost" id="tl-add">Add holding</button>'
      + '<button class="tl-ghost" id="tl-clear">Clear all</button>'
      + '<label class="tl-file">Import CSV'
      + '<input type="file" id="tl-csv" accept=".csv,text/csv"></label>'
      + '<button class="tl-primary" id="portfolio-go">Calculate exposure'
      + "</button></div>";

    if (IMPORT_ERR) {
      body += '<p class="tl-err">' + esc(IMPORT_ERR) + "</p>";
    }

    var valid = sum.count > 0
      && filledRows().every(function (r) { return !rowErrors(r).length; });
    body += '<div class="tl-slabs">'
      + slab("Holdings", String(sum.count), "entered")
      + slab("Total value", sum.total
          ? sum.total.toLocaleString(undefined, { maximumFractionDigits: 0 })
          : "—", "as entered")
      + slab("Sectors", String(sum.sectors), "represented")
      + slab("Largest sector", sum.top ? esc(sum.top) : "—",
          sum.topShare != null ? (sum.topShare * 100).toFixed(0)
            + "% of value" : "")
      + slab("Not in the NSE 500", String(sum.unlisted),
          "accepted, flagged")
      + "</div>";

    if (sum.breakdown.length) {
      var max = Math.max.apply(null, sum.breakdown.map(function (b) {
        return b.share; }));
      body += '<div class="tl-bars">' + sum.breakdown
        .sort(function (a, b) { return b.share - a.share; })
        .map(function (b) {
          return '<div class="r"><span class="k">' + esc(b.sector)
            + '</span><span class="bar"><i style="width:'
            + (b.share / (max || 1) * 100).toFixed(1) + '%"></i></span>'
            + '<span class="n">' + (b.share * 100).toFixed(1)
            + "%</span></div>"; }).join("") + "</div>";
    }

    if (!valid) {
      body += '<p class="tl-hint">Enter at least one holding with a symbol '
        + "and a positive market value to calculate exposure.</p>";
    }

    body += '<details class="tl-adv"><summary>Advanced import (JSON)'
      + "</summary><p>The original input. A list of objects with "
      + "<code>symbol</code>, <code>value</code>, and optionally "
      + "<code>sector</code> and <code>quantity</code>. Loading it fills "
      + "the table above; the calculation is identical either way.</p>"
      + '<textarea id="holdings" placeholder=\'[{"symbol":"RELIANCE",'
      + '"value":250000,"sector":"Oil Gas &amp; Consumable Fuels"}]\'>'
      + "</textarea>"
      + '<button class="tl-ghost" id="tl-load-json">Load into the table'
      + "</button></details>";

    body += stressPanel(data);

    return panel("Portfolio exposure",
      "Enter what you hold. SERAPH reports what those holdings are exposed "
      + "to at the selected observation; it does not price them or value "
      + "them for you.", body);
  }

  /* ---- historical stress ------------------------------------------------
     What these holdings actually did between two dates that have already
     happened. It is a backtest and the panel says so in its own title,
     because this is the one surface in SERAPH a viewer will instinctively
     read as a prediction.

     Everything is computed here, from the artefact already in the payload,
     so entering a holding and seeing the answer costs no round trip. */
  var STRESS_WINDOW = null;

  function stressData(data) {
    return ((data || {}).workspaces || {}).stress || {};
  }

  function currentWindow(st) {
    var list = st.windows || [];
    if (!list.length) return null;
    var want = list.filter(function (w) { return w.key === STRESS_WINDOW; })[0];
    /* COVID is the default because it is the deepest and the one a viewer
       has lived through; any of the five is one click away. */
    return want || list.filter(function (w) {
      return w.key === "covid-2020"; })[0] || list[0];
  }

  /* Weight each held instrument's path by its share of portfolio value.
     An instrument the window has no prices for is NOT treated as flat —
     that would quietly dilute the fall. It is excluded and counted. */
  function runStress(win, rows) {
    var priced = [], missing = [], total = 0;
    rows.forEach(function (r) {
      var symbol = String(r.symbol).trim().toUpperCase();
      var value = Number(r.value);
      if (!symbol || !(value > 0)) return;
      var path = (win.paths || {})[symbol];
      if (!path) { missing.push({ symbol: symbol, value: value }); return; }
      priced.push({ symbol: symbol, value: value, path: path });
      total += value;
    });
    if (!priced.length || !total) {
      return { ok: false, missing: missing, covered: 0,
               totalEntered: rows.reduce(function (a, r) {
                 return a + (Number(r.value) || 0); }, 0) };
    }
    var n = priced[0].path.length;
    var series = [];
    for (var i = 0; i < n; i++) {
      var v = 0;
      for (var j = 0; j < priced.length; j++) {
        /* Paths are basis points indexed to the window's first session,
           so 10000 is unchanged. */
        v += priced[j].value * (priced[j].path[i] / 10000);
      }
      series.push(v / total);
    }
    var trough = Math.min.apply(null, series);
    var troughAt = series.indexOf(trough);
    var holdings = priced.map(function (p) {
      var ret = p.path[p.path.length - 1] / 10000 - 1;
      return { symbol: p.symbol, value: p.value, weight: p.value / total,
               ret: ret, contribution: (p.value / total) * ret };
    }).sort(function (a, b) { return a.contribution - b.contribution; });
    return { ok: true, series: series, total: total,
             end: series[series.length - 1] - 1, trough: trough - 1,
             troughAt: troughAt, holdings: holdings, missing: missing,
             covered: priced.length };
  }

  /* An area chart of the portfolio against the benchmark, drawn from zero
     so a fall reads as a fall. */
  function stressChart(res, win) {
    var w = 860, h = 240, pad = { l: 52, r: 14, t: 14, b: 24 };
    var iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
    var pf = res.series.map(function (v) { return v - 1; });
    var bm = (win.benchmark && win.benchmark.path)
      ? win.benchmark.path.map(function (v) { return v / 10000 - 1; }) : null;
    var all = pf.concat(bm || []);
    var lo = Math.min.apply(null, all.concat([0]));
    var hi = Math.max.apply(null, all.concat([0]));
    var span = (hi - lo) || 0.01;
    lo -= span * 0.1; hi += span * 0.1;
    var n = pf.length;
    function X(i) { return pad.l + (n < 2 ? iw / 2 : iw * i / (n - 1)); }
    function Y(v) { return pad.t + ih - ih * (v - lo) / (hi - lo); }

    var out = '<svg viewBox="0 0 ' + w + " " + h + '" '
      + 'preserveAspectRatio="xMidYMid meet" class="pf-chart">';
    /* Gridlines at round percentages. */
    for (var g = Math.ceil(lo * 10) / 10; g <= hi; g += 0.1) {
      if (Math.abs(g) < 1e-9) continue;
      out += '<line class="gl" x1="' + pad.l + '" y1="' + Y(g).toFixed(1)
        + '" x2="' + (w - pad.r) + '" y2="' + Y(g).toFixed(1) + '"/>'
        + '<text x="' + (pad.l - 7) + '" y="' + (Y(g) + 3).toFixed(1)
        + '" text-anchor="end" font-size="9.5">'
        + (g * 100).toFixed(0) + "%</text>";
    }
    out += '<line class="zero" x1="' + pad.l + '" y1="' + Y(0).toFixed(1)
      + '" x2="' + (w - pad.r) + '" y2="' + Y(0).toFixed(1) + '"/>'
      + '<text x="' + (pad.l - 7) + '" y="' + (Y(0) + 3).toFixed(1)
      + '" text-anchor="end" font-size="9.5">0%</text>';

    function line(values) {
      var dpath = "";
      values.forEach(function (v, i) {
        dpath += (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1) + " ";
      });
      return dpath;
    }
    if (bm) {
      out += '<path class="bm" d="' + line(bm) + '"/>';
    }
    var area = line(pf) + "L" + X(n - 1).toFixed(1) + " " + Y(0).toFixed(1)
      + "L" + X(0).toFixed(1) + " " + Y(0).toFixed(1) + "Z";
    out += '<path class="pf-area" d="' + area + '"/>'
      + '<path class="pf-line" d="' + line(pf) + '"/>';
    /* The trough, named. */
    var tx = X(res.troughAt), ty = Y(res.trough);
    out += '<line class="trough" x1="' + tx.toFixed(1) + '" y1="'
      + pad.t + '" x2="' + tx.toFixed(1) + '" y2="' + (pad.t + ih) + '"/>'
      + '<circle class="trough-dot" cx="' + tx.toFixed(1) + '" cy="'
      + ty.toFixed(1) + '" r="4"/>'
      + '<text class="trough-tag" x="' + (tx + (res.troughAt > n * 0.7
          ? -8 : 8)).toFixed(1) + '" y="' + (ty - 10).toFixed(1)
      + '" text-anchor="' + (res.troughAt > n * 0.7 ? "end" : "start")
      + '">deepest ' + (res.trough * 100).toFixed(1) + "%</text>";
    /* Month labels. */
    var labels = win.labels || [];
    var seen = {};
    labels.forEach(function (m, i) {
      if (seen[m]) return;
      seen[m] = 1;
      out += '<text x="' + X(i).toFixed(1) + '" y="' + (h - 6)
        + '" text-anchor="middle" font-size="9.5">' + esc(m) + "</text>";
    });
    return out + "</svg>";
  }

  function stressPanel(data) {
    var st = stressData(data);
    if (!st.available) {
      return '<div class="pf-stress"><h5 class="tl-h">How these holdings '
        + "behaved in past stress</h5>"
        + '<p class="tl-hint">' + esc(st.reason || "not built") + "</p></div>";
    }
    var win = currentWindow(st);
    var rows = filledRows().filter(function (r) { return !rowErrors(r).length; });
    var chips = (st.windows || []).map(function (wd) {
      return '<button class="pf-chip' + (wd.key === win.key ? " on" : "")
        + '" data-win="' + esc(wd.key) + '" title="' + esc(wd.note) + '">'
        + esc(wd.title) + "</button>";
    }).join("");

    var head = '<div class="pf-stress"><div class="pf-head">'
      + '<div><h5 class="tl-h">How these holdings behaved in past stress'
      + "</h5>"
      + '<p class="pf-sub">' + esc(win.title) + " · "
      + esc(win.start) + " to " + esc(win.end) + " · " + win.sessions
      + " sessions. " + esc(win.note) + "</p></div></div>"
      + '<div class="pf-chips">' + chips + "</div>";

    if (!rows.length) {
      return head + '<p class="tl-hint">Enter holdings above and this fills '
        + "in. Nothing is sent anywhere: the price history is already on "
        + "this machine.</p></div>";
    }
    var res = runStress(win, rows);
    if (!res.ok) {
      return head + '<p class="tl-err">None of these holdings has prices '
        + "in this window. " + (res.missing.length ? esc(res.missing.map(
            function (m) { return m.symbol; }).join(", ")) + " " : "")
        + "did not trade between " + esc(win.start) + " and "
        + esc(win.end) + ", so there is nothing to report rather than a "
        + "flat line.</p></div>";
    }

    var bm = win.benchmark || {};
    var vs = (bm.total_return != null)
      ? (res.end - bm.total_return) : null;
    var slabs = '<div class="pf-slabs">'
      + '<div class="pf-big ' + (res.end < 0 ? "down" : "up") + '">'
      + '<div class="l">Portfolio over the window</div>'
      + '<div class="v" data-count="' + (res.end * 100).toFixed(1) + '">'
      + (res.end >= 0 ? "+" : "") + (res.end * 100).toFixed(1) + "%</div>"
      + '<div class="u">' + esc(win.start) + " → " + esc(win.end)
      + "</div></div>"
      + slab("Deepest point", (res.trough * 100).toFixed(1) + "%",
             "worst close in the window")
      + slab("NIFTY 500", bm.total_return != null
          ? (bm.total_return >= 0 ? "+" : "")
            + (bm.total_return * 100).toFixed(1) + "%"
          : "Not available", bm.unavailable ? "no index series" : "same window")
      + (vs != null ? slab("Difference",
          (vs >= 0 ? "+" : "") + (vs * 100).toFixed(1) + " pts",
          vs >= 0 ? "ahead of the index" : "behind the index") : "")
      + slab("Priced", res.covered + " of " + (res.covered + res.missing.length),
             "holdings in this window")
      + "</div>";

    var worst = res.holdings.slice(0, 8);
    var scale = Math.max.apply(null, res.holdings.map(function (hd) {
      return Math.abs(hd.contribution); }).concat([1e-6]));
    var bars = '<div class="pf-bars"><div class="pf-bars-h">What moved it '
      + "— each holding's share of the portfolio move</div>"
      + worst.map(function (hd) {
          var pct = Math.abs(hd.contribution) / scale * 100;
          return '<div class="r"><span class="k">' + esc(hd.symbol)
            + '</span><span class="track"><i class="'
            + (hd.contribution < 0 ? "neg" : "pos") + '" style="width:'
            + pct.toFixed(1) + '%"></i></span>'
            + '<span class="n">' + (hd.ret * 100).toFixed(1) + "%</span>"
            + '<span class="w">' + (hd.weight * 100).toFixed(0)
            + "% of book</span></div>";
        }).join("") + "</div>";

    var caveat = '<p class="pf-caveat"><b>This is a record, not a '
      + "forecast.</b> It is what these instruments did between two dates "
      + "that have already passed. SERAPH has no demonstrated predictive "
      + "skill, and nothing here says this portfolio will behave this way "
      + "again.</p>";
    var gaps = res.missing.length
      ? '<p class="tl-hint">' + res.missing.length + " holding"
        + (res.missing.length === 1 ? "" : "s") + " had no price in this "
        + "window and " + (res.missing.length === 1 ? "is" : "are")
        + " excluded rather than counted as flat: "
        + esc(res.missing.map(function (m) { return m.symbol; }).join(", "))
        + ". Companies listed after " + esc(win.start)
        + " cannot have behaved in it.</p>"
      : "";

    return head + slabs
      + '<div class="pf-chartwrap">' + stressChart(res, win)
      + '<div class="pf-legend"><span><i class="pf-sw-pf"></i>These '
      + "holdings</span>"
      + (bm.path ? '<span><i class="pf-sw-bm"></i>NIFTY 500</span>' : "")
      + '<span><i class="pf-sw-tr"></i>deepest point</span></div></div>'
      + bars + gaps + caveat + "</div>";
  }

  /* ---- stress test ----------------------------------------------------- */
  function pillarAvailability(data) {
    var out = {};
    var order = ["hawkes", "rmt", "hamilton"];
    var mask = null;
    try { mask = data.workspaces.gauge.archived.mask; } catch (e) { mask = null; }
    order.forEach(function (name, i) {
      var item = (data.pillars || {})[name] || {};
      var inMask = mask ? !!mask[i] : null;
      out[name] = {
        used: inMask === null ? !!item.score_eligible : inMask,
        reason: item.reason || ""
      };
    });
    return out;
  }

  function stressTool(data) {
    var avail = pillarAvailability(data);
    var f = F();
    var opts = Object.keys(avail).map(function (name) {
      var a = avail[name];
      return '<option value="' + name + '"' + (a.used ? "" : " disabled")
        + ">" + esc(f ? f.value(name) : name)
        + (a.used ? "" : " — not used for this observation")
        + "</option>";
    }).join("");
    var any = Object.keys(avail).some(function (n) { return avail[n].used; });

    var body = '<div class="tl-form">'
      + '<label class="tl-field"><span class="fl">Model input to stress'
      + "</span>"
      + '<select id="shock-pillar">' + opts + "</select>"
      + '<span class="fh">Only inputs that contributed to the selected '
      + "observation can be stressed.</span></label>"
      + '<label class="tl-field"><span class="fl">Shock magnitude</span>'
      + '<span class="tl-slider"><input id="magnitude-range" type="range" '
      + 'min="-1" max="1" step="0.05" value="0.1">'
      + '<input id="magnitude" type="number" min="-1" max="1" step="0.05" '
      + 'value="0.1"></span>'
      + '<span class="fh">A shift in the input’s standardised rank, '
      + "on a −1 to +1 scale. +0.10 moves it ten percentile points "
      + "up its own historical distribution.</span></label>"
      + '<label class="tl-field"><span class="fl">Horizon</span>'
      + '<input id="horizon" type="number" min="1" max="60" value="5">'
      + '<span class="fh">Sessions the shock is held for.</span></label>'
      + "</div>"
      + '<div class="tl-actions"><button class="tl-primary" id="shock-go"'
      + (any ? "" : " disabled") + ">Run stress test</button></div>";

    if (!any) {
      body += '<p class="tl-err">No model input contributed to this '
        + "observation, so there is nothing to stress. Choose an "
        + "observation where at least one component was used.</p>";
    }
    var excluded = Object.keys(avail).filter(function (n) {
      return !avail[n].used; });
    if (excluded.length) {
      body += '<p class="tl-hint"><b>'
        + excluded.map(function (n) { return esc(f ? f.value(n) : n); })
          .join(", ")
        + "</b> did not contribute to this observation and stay excluded. "
        + "A shock applied to an excluded input cannot change the score, "
        + "which is a property of the model, not a limitation of this "
        + "page.</p>";
    }
    body += shockResult(data);
    return panel("Stress test simulator",
      "Explore how a hypothetical change to one model input would move the "
      + "systemic risk assessment. The result is hypothetical and is never "
      + "stored as an observation.", body);
  }

  function shockResult(data) {
    var r = data.result;
    if (!r || r.kind !== "shock" || !Array.isArray(r.value) || !r.value.length) {
      return "";
    }
    var base = null;
    try { base = data.workspaces.gauge.archived.csrs; } catch (e) { base = null; }
    var last = r.value[r.value.length - 1];
    var f = F();
    var delta = (base != null && last.csrs != null) ? last.csrs - base : null;
    return '<div class="tl-result"><h5>Simulated outcome</h5>'
      + '<div class="tl-slabs">'
      + slab("Observed score", base != null ? Number(base).toFixed(3)
          : "—", "as recorded")
      + slab("Simulated score", last.csrs != null
          ? Number(last.csrs).toFixed(3) : "—", "hypothetical")
      + slab("Change", delta != null
          ? (delta >= 0 ? "+" : "") + delta.toFixed(3) : "—",
          "score units")
      + slab("Risk level", esc(f ? f.value(last.alert_level)
          : last.alert_level), "simulated")
      + "</div>"
      + (r.basis ? '<p class="tl-hint">' + esc(r.basis) + "</p>" : "")
      + "</div>";
  }

  /* ---- playbook -------------------------------------------------------- */
  function playbookTool(data) {
    var p = (data.view || {}).playbook;
    if (!p) {
      return panel("Defensive playbook",
        "No defensive guidance is attached to this observation.",
        '<p class="tl-hint">Nothing to show.</p>');
    }
    var f = F();
    var status = p.status || "";
    var validated = /calibrat|await|pending/i.test(status)
      ? "Not yet validated" : (status ? (f ? f.value(status) : status)
                                      : "Status not recorded");
    var drawdown = p.drawdownReductionPct;
    var body = '<div class="tl-badge">' + esc(validated) + "</div>"
      + '<h5 class="tl-h">Suggested consideration</h5>'
      + "<p class=\"tl-prose\">"
      + esc(f ? f.value(p.action) : (p.action || "Not recorded")) + "</p>"
      + '<div class="tl-slabs">'
      + slab("Expected drawdown reduction",
          drawdown == null ? "Not established"
            : Number(drawdown).toFixed(1) + "%",
          drawdown == null ? "no completed back-test" : "back-tested")
      + slab("Validation", esc(validated), "C10 back-test")
      + "</div>"
      + '<p class="tl-hint">This is guidance, not an evaluated result. '
      + "Effectiveness and cost have not been established by a completed "
      + "historical back-test, so no expected return is shown. Open MY "
      + "WORKSPACE to run a saved defensive comparison against supplied "
      + "historical prices and costs.</p>"
      + '<details class="tech"><summary>Technical detail</summary>'
      + (window.SERAPH_FMT ? "" : "")
      + '<pre>' + esc(JSON.stringify(p, null, 2)) + "</pre></details>";
    return panel("Defensive playbook",
      "What the system suggests considering, and how far that suggestion "
      + "has been tested.", body);
  }

  /* ---- the rest -------------------------------------------------------- */
  function policyTool() {
    return panel("Policy path scenario",
      "Run an explicit hypothetical regime path. Equal or excluded weights "
      + "may leave the score unchanged, which is a correct result rather "
      + "than a failure.",
      '<label class="tl-field"><span class="fl">Regime probability path'
      + "</span>"
      + '<textarea id="xi-path">[[0.8,0.15,0.05],[0.2,0.5,0.3]]</textarea>'
      + '<span class="fh">One row per step: the three regime probabilities, '
      + "which should sum to one.</span></label>"
      + '<div class="tl-actions"><button class="tl-primary" id="policy-go">'
      + "Run scenario</button></div>");
  }

  function journalTool(data) {
    return panel("Action journal",
      "Record a supervisory annotation against this historical alert. "
      + "Nothing here executes a trade or a circuit breaker.",
      '<div class="tl-form">'
      + '<label class="tl-field"><span class="fl">Operation</span>'
      + '<select id="action-op"><option>create</option><option>update'
      + "</option><option>delete</option></select></label>"
      + '<label class="tl-field"><span class="fl">Annotation</span>'
      + '<select id="action-value"><option value="none">None</option>'
      + '<option value="soft_warning">Soft warning</option>'
      + '<option value="circuit_breaker">Circuit breaker</option>'
      + "</select></label></div>"
      + '<div class="tl-actions"><button class="tl-primary" id="action-go">'
      + "Record annotation</button></div>"
      + '<h5 class="tl-h">Recorded annotations</h5>'
      + (window.SERAPH_FMT
          ? window.SERAPH_FMT.details(data.action_log)
          : '<pre>' + esc(JSON.stringify(data.action_log, null, 2))
            + "</pre>"));
  }

  function panel(title, lede, body) {
    return '<div class="tl-panel"><h4>' + esc(title) + "</h4>"
      + (lede ? '<p class="tl-lede">' + esc(lede) + "</p>" : "") + body
      + "</div>";
  }

  /* ---- shell ----------------------------------------------------------- */
  function render(data, helpers) {
    var tools = catalogue(data);
    if (!TOOL || !tools.some(function (t) { return t.id === TOOL; })) {
      TOOL = tools[0].id;
    }
    var rail = '<nav class="tl-rail">' + tools.map(function (t) {
      return '<button data-tool="' + t.id + '"'
        + (t.id === TOOL ? ' class="on"' : "") + "><b>" + esc(t.name)
        + "</b><span>" + esc(t.blurb) + "</span></button>";
    }).join("") + "</nav>";

    var body;
    if (TOOL === "portfolio") body = portfolioTool(data);
    else if (TOOL === "stress") body = stressTool(data);
    else if (TOOL === "playbook") body = playbookTool(data);
    else if (TOOL === "flow") {
      body = panel("Institutional flow",
        "Institutional and residual flow decomposition for this "
        + "observation.", helpers.flowHTML());
    } else if (TOOL === "policy") body = policyTool();
    else if (TOOL === "journal") body = journalTool(data);
    else {
      body = panel("Last operation",
        "The most recent result the backend returned for this run, date "
        + "and role.",
        '<div id="req-status"></div>' + helpers.discardedView()
        + helpers.resultView(data.result));
    }
    return '<div class="tl-wrap">' + rail + '<div class="tl-body">' + body
      + "</div></div>";
  }

  /* ---- binding --------------------------------------------------------- */
  function bind(data, helpers) {
    var root = document.getElementById("extra-content");
    if (!root) return;
    root.querySelectorAll("[data-tool]").forEach(function (b) {
      b.onclick = function () { TOOL = b.dataset.tool; helpers.rerender(); };
    });

    /* holdings editor */
    root.querySelectorAll("tr[data-row] input").forEach(function (inp) {
      var id = Number(inp.closest("tr").dataset.row);
      var field = inp.dataset.f;
      inp.oninput = function () {
        var row = ensureRows().filter(function (r) { return r.id === id; })[0];
        if (!row) return;
        row[field] = inp.value;
        /* Filling the sector from the symbol is the one thing this editor
           does on the user's behalf, and only from NSE's own list. */
        if (field === "symbol" && !String(row.sector).trim()) {
          var want = String(inp.value).trim().toUpperCase();
          var hit = ((ref(data).symbols) || []).filter(function (s) {
            return s.symbol === want; })[0];
          if (hit && hit.sector) { row.sector = hit.sector; helpers.rerender(); }
        }
      };
      inp.onchange = function () { helpers.rerender(); };
    });
    root.querySelectorAll("[data-del]").forEach(function (b) {
      b.onclick = function () {
        var id = Number(b.dataset.del);
        ROWS = ensureRows().filter(function (r) { return r.id !== id; });
        if (!ROWS.length) ROWS = [blankRow()];
        helpers.rerender();
      };
    });
    var add = document.getElementById("tl-add");
    if (add) add.onclick = function () { ensureRows().push(blankRow());
      helpers.rerender(); };
    root.querySelectorAll("[data-win]").forEach(function (b) {
      b.onclick = function () {
        STRESS_WINDOW = b.dataset.win;
        helpers.rerender();
      };
    });
    var clear = document.getElementById("tl-clear");
    if (clear) clear.onclick = function () { ROWS = null; IMPORT_ERR = "";
      helpers.rerender(); };

    var loadJson = document.getElementById("tl-load-json");
    if (loadJson) {
      loadJson.onclick = function () {
        var ta = document.getElementById("holdings");
        IMPORT_ERR = "";
        try {
          var parsed = JSON.parse(ta.value);
          if (!Array.isArray(parsed)) throw new Error("expected a list");
          ROWS = parsed.map(function (h) {
            return { id: ++SEQ, symbol: h.symbol || "",
                     sector: h.sector || "", value: h.value == null ? ""
                       : h.value, quantity: h.quantity == null ? ""
                       : h.quantity };
          });
          if (!ROWS.length) ROWS = [blankRow()];
        } catch (e) {
          IMPORT_ERR = "That JSON could not be read: " + e.message;
        }
        helpers.rerender();
      };
    }

    var csv = document.getElementById("tl-csv");
    if (csv) {
      csv.onchange = function () {
        var file = csv.files && csv.files[0];
        if (!file) return;
        var reader = new FileReader();
        reader.onload = function () {
          IMPORT_ERR = "";
          try {
            ROWS = parseCsv(String(reader.result));
            if (!ROWS.length) {
              ROWS = [blankRow()];
              IMPORT_ERR = "No rows with a symbol and a value were found.";
            }
          } catch (e) {
            IMPORT_ERR = "That file could not be read: " + e.message;
          }
          helpers.rerender();
        };
        reader.readAsText(file);
      };
    }

    /* The magnitude slider and the number field are one value. */
    var range = document.getElementById("magnitude-range");
    var mag = document.getElementById("magnitude");
    if (range && mag) {
      range.oninput = function () { mag.value = range.value; };
      mag.oninput = function () { range.value = mag.value; };
    }
  }

  /* A forgiving CSV reader: header row, any column order, extra columns
     ignored. It does not guess a value from a column it cannot name. */
  function parseCsv(text) {
    var lines = text.split(/\r?\n/).filter(function (l) { return l.trim(); });
    if (!lines.length) return [];
    var head = lines[0].split(",").map(function (h) {
      return h.trim().toLowerCase().replace(/^"|"$/g, ""); });
    var col = function (names) {
      for (var i = 0; i < head.length; i++) {
        if (names.indexOf(head[i]) >= 0) return i;
      }
      return -1;
    };
    var iS = col(["symbol", "ticker", "instrument", "tradingsymbol"]);
    var iV = col(["value", "market value", "current value", "amount"]);
    var iQ = col(["quantity", "qty", "units", "shares"]);
    var iSec = col(["sector", "industry"]);
    if (iS < 0) throw new Error("no symbol column was found");
    var out = [];
    for (var r = 1; r < lines.length; r++) {
      var cells = lines[r].split(",").map(function (c) {
        return c.trim().replace(/^"|"$/g, ""); });
      var sym = cells[iS] || "";
      if (!sym) continue;
      out.push({ id: ++SEQ, symbol: sym,
                 sector: iSec >= 0 ? (cells[iSec] || "") : "",
                 value: iV >= 0 ? (cells[iV] || "") : "",
                 quantity: iQ >= 0 ? (cells[iQ] || "") : "" });
    }
    return out;
  }

  window.SERAPH_TOOLS = {
    render: render,
    bind: bind,
    /* The payload the `portfolio` op is sent, built from the table instead
       of parsed from a textarea. Identical shape. */
    holdings: holdingsPayload,
    reset: function () { ROWS = null; TOOL = null; IMPORT_ERR = ""; }
  };
})();
