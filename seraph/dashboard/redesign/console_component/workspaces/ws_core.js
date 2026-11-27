/* C12 — Added workspaces: shell, shared gauge and plot primitives.
   ======================================================================
   ADDITIVE AND FAILURE-ISOLATED, by construction:

   * The only thing this file needs from the console is one call —
     `SERAPH_WS.data(payload)` — made from a guarded line in bridge.js. It
     reads the payload and never writes it.
   * Every workspace registers itself. A module that throws while loading
     simply never registers, and its button then says so instead of the
     console breaking.
   * `open()` renders inside a try/catch and paints the error into the
     workspace. Nothing here can propagate into the fourteen-view console.
   * Removing the <link>/<script> tags removes all of it. Nothing else in
     the component calls into this file.

   Scale note: the component's iframe is sized by the host (1050px). Where a
   plot needs pixels it measures its own container rather than assuming the
   viewport, so presentation mode and 1440p need no separate layout.
   ====================================================================== */
(function () {
  "use strict";

  var REG = {};           /* id -> definition                     */
  var DATA = null;        /* the last payload the console handed us */
  var OPEN = null;        /* id of the open workspace, or null     */
  var SECTION = {};       /* id -> last section opened in it       */
  var PRESENT = false;

  var REDUCED = false;
  try {
    REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch (e) { REDUCED = false; }

  /* ---------------------------------------------------------------- util */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c];
    });
  }
  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }
  /* A number, or an em dash. Never 0 standing in for absence: a gauge or a
     readout showing 0.00 where the system has no value is reporting calm
     it has not measured. */
  function num(v, dp) {
    if (v == null || v === "" || (typeof v === "number" && !isFinite(v))) {
      return "—";
    }
    var f = Number(v);
    return isFinite(f) ? f.toFixed(dp == null ? 3 : dp) : esc(v);
  }
  function pct(v, dp) {
    return v == null || !isFinite(Number(v))
      ? "—" : (Number(v) * 100).toFixed(dp == null ? 2 : dp) + "%";
  }
  function day(ts) { return ts ? String(ts).slice(0, 10) : "—"; }
  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }

  /* Size a canvas to its box and hand back a context already scaled for the
     device pixel ratio.

     The clamp is not defensive decoration. A canvas is a replaced element:
     with `width:auto` its used width comes from the width ATTRIBUTE, so a
     paint loop that sets `canvas.width = clientWidth * dpr` each frame
     multiplies the element by the pixel ratio every frame unless CSS pins
     its size. That happened here and ran the intelligence graph's canvas up
     to 22 million pixels across, at which point it drew nothing. The CSS is
     fixed; this makes a future slip visible as a small canvas rather than
     as a blank one. */
  function fitCanvas(canvas, fallbackW, fallbackH) {
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = clamp(canvas.clientWidth || fallbackW || 900, 120, 4096);
    var h = clamp(canvas.clientHeight || fallbackH || 600, 120, 4096);
    var pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (canvas.width !== pw || canvas.height !== ph) {
      canvas.width = pw;
      canvas.height = ph;
    }
    var g = canvas.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    return { g: g, w: w, h: h };
  }

  function slab(label, value, unit, opts) {
    var o = opts || {};
    var none = value === "—" || value == null;
    return '<div class="sw-slab"><div class="l">' + esc(label) + '</div>'
      + '<div class="v' + (o.small ? " sm" : "") + (none ? " none" : "") + '"'
      + (o.colour ? ' style="color:' + o.colour + '"' : "") + '>'
      + (none ? "—" : value) + "</div>"
      + (unit ? '<div class="u">' + esc(unit) + "</div>" : "") + "</div>";
  }
  function slabs(rows) { return '<div class="sw-slabs">' + rows.join("") + "</div>"; }
  function kv(pairs) {
    return '<dl class="sw-kv">' + pairs.map(function (p) {
      return "<dt>" + esc(p[0]) + "</dt><dd>" + (p[2] ? p[1] : esc(p[1])) + "</dd>";
    }).join("") + "</dl>";
  }
  function note(html, kind) {
    return '<p class="sw-note' + (kind ? " sw-" + kind : "") + '">' + html + "</p>";
  }
  function empty(head, body) {
    return '<div class="sw-empty"><div class="h">' + esc(head) + "</div>"
      + body + "</div>";
  }

  /* --------------------------------------------------------------- plots */
  /* Deliberately hand-rolled SVG. The repository has no charting dependency
     and the shapes here (a spectral histogram against an analytic density,
     a stacked regime ribbon, a force graph) are not what a generic chart
     library draws well anyway. */
  var PLOT = {};

  function axes(w, h, pad) {
    return { w: w, h: h, l: pad.l, r: w - pad.r, t: pad.t, b: h - pad.b,
             iw: w - pad.l - pad.r, ih: h - pad.t - pad.b };
  }
  function svgOpen(w, h) {
    return '<svg viewBox="0 0 ' + w + " " + h + '" '
      + 'preserveAspectRatio="xMidYMid meet" role="img">';
  }
  function gridY(a, ticks, fmt) {
    var out = "";
    ticks.forEach(function (t) {
      var y = t.y;
      out += '<line class="gl" x1="' + a.l + '" y1="' + y + '" x2="' + a.r
        + '" y2="' + y + '"/>'
        + '<text x="' + (a.l - 6) + '" y="' + (y + 3)
        + '" text-anchor="end" font-size="9">' + esc(fmt ? fmt(t.v) : t.v)
        + "</text>";
    });
    return out;
  }

  /* A multi-series line plot over an index axis with date labels. */
  PLOT.line = function (opts) {
    var w = opts.width || 880, h = opts.height || 220;
    var a = axes(w, h, { l: 46, r: 12, t: 10, b: 22 });
    var lo = opts.min, hi = opts.max;
    if (lo == null || hi == null) {
      var all = [];
      opts.series.forEach(function (s) {
        s.values.forEach(function (v) { if (v != null && isFinite(v)) all.push(v); });
      });
      if (!all.length) return '<div class="sw-plot">' + svgOpen(w, h) + "</svg></div>";
      lo = Math.min.apply(null, all); hi = Math.max.apply(null, all);
      var padv = (hi - lo) * 0.08 || 0.01;
      lo -= padv; hi += padv;
    }
    var n = opts.labels ? opts.labels.length : opts.series[0].values.length;
    function X(i) { return a.l + (n < 2 ? a.iw / 2 : a.iw * i / (n - 1)); }
    function Y(v) { return a.b - a.ih * (v - lo) / ((hi - lo) || 1); }

    var ticks = [];
    for (var k = 0; k <= 4; k++) {
      var v = lo + (hi - lo) * k / 4;
      ticks.push({ v: v, y: Y(v) });
    }
    var out = svgOpen(w, h);
    out += gridY(a, ticks, opts.fmtY || function (v) { return v.toFixed(2); });

    /* Shaded bands come first so lines sit on top of them. */
    (opts.bands || []).forEach(function (b) {
      var x1 = X(b.from), x2 = X(b.to);
      out += '<rect x="' + x1 + '" y="' + a.t + '" width="' + Math.max(1, x2 - x1)
        + '" height="' + a.ih + '" fill="' + b.fill + '"/>';
      if (b.label) {
        out += '<text x="' + (x1 + 3) + '" y="' + (a.t + 10)
          + '" font-size="8" fill="' + (b.colour || "#4d4b46") + '">'
          + esc(b.label) + "</text>";
      }
    });
    (opts.rules || []).forEach(function (r) {
      out += '<line x1="' + a.l + '" y1="' + Y(r.at) + '" x2="' + a.r + '" y2="'
        + Y(r.at) + '" stroke="' + r.colour + '" stroke-width="1" '
        + 'stroke-dasharray="3 3"/>'
        + (r.label ? '<text x="' + (a.r - 2) + '" y="' + (Y(r.at) - 4)
          + '" text-anchor="end" font-size="8.5" fill="' + r.colour + '">'
          + esc(r.label) + "</text>" : "");
    });

    opts.series.forEach(function (s) {
      var d = "", open = false;
      s.values.forEach(function (v, i) {
        if (v == null || !isFinite(v)) { open = false; return; }
        d += (open ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1) + " ";
        open = true;
      });
      if (!d) return;
      if (s.fill) {
        out += '<path d="' + d + "L" + X(n - 1) + " " + a.b + "L" + X(0) + " "
          + a.b + 'Z" fill="' + s.fill + '" stroke="none"/>';
      }
      out += '<path d="' + d + '" fill="none" stroke="' + s.colour
        + '" stroke-width="' + (s.width || 1.3) + '" stroke-linejoin="round"'
        + (s.dash ? ' stroke-dasharray="' + s.dash + '"' : "") + "/>";
    });

    out += '<line class="ax" x1="' + a.l + '" y1="' + a.b + '" x2="' + a.r
      + '" y2="' + a.b + '"/>';
    if (opts.labels && opts.labels.length) {
      var step = Math.max(1, Math.ceil(n / (opts.xTicks || 8)));
      for (var i = 0; i < n; i += step) {
        out += '<text x="' + X(i) + '" y="' + (a.b + 13)
          + '" text-anchor="middle" font-size="9">' + esc(opts.labels[i])
          + "</text>";
      }
    }
    out += "</svg>";
    return '<div class="sw-plot">' + out + "</div>";
  };

  /* A stacked ribbon in [0,1]: regime probabilities, which sum to one. */
  PLOT.ribbon = function (opts) {
    var w = opts.width || 880, h = opts.height || 150;
    var a = axes(w, h, { l: 46, r: 12, t: 8, b: 22 });
    var n = opts.labels.length;
    function X(i) { return a.l + (n < 2 ? a.iw / 2 : a.iw * i / (n - 1)); }
    var out = svgOpen(w, h);
    var base = new Array(n);
    for (var i = 0; i < n; i++) base[i] = 0;
    opts.layers.forEach(function (layer) {
      var top = "", bot = "";
      for (var i = 0; i < n; i++) {
        var v = layer.values[i];
        v = (v == null || !isFinite(v)) ? 0 : v;
        var y0 = a.b - a.ih * base[i];
        var y1 = a.b - a.ih * (base[i] + v);
        top += (i ? "L" : "M") + X(i).toFixed(1) + " " + y1.toFixed(1) + " ";
        bot = "L" + X(i).toFixed(1) + " " + y0.toFixed(1) + " " + bot;
        base[i] = base[i] + v;
      }
      out += '<path d="' + top + bot + 'Z" fill="' + layer.colour
        + '" stroke="none" opacity="' + (layer.opacity || 0.85) + '"/>';
    });
    out += gridY(a, [{ v: 0.5, y: a.b - a.ih * 0.5 }, { v: 1, y: a.t }],
                 function (v) { return v.toFixed(1); });
    out += '<line class="ax" x1="' + a.l + '" y1="' + a.b + '" x2="' + a.r
      + '" y2="' + a.b + '"/>';
    var step = Math.max(1, Math.ceil(n / (opts.xTicks || 8)));
    for (var j = 0; j < n; j += step) {
      out += '<text x="' + X(j) + '" y="' + (a.b + 13)
        + '" text-anchor="middle" font-size="9">' + esc(opts.labels[j])
        + "</text>";
    }
    out += "</svg>";
    return '<div class="sw-plot">' + out + "</div>";
  };

  /* An empirical histogram with an analytic density drawn over it.
     `curve` is [[x, rho], ...] and is NOT derived from `values`: it is the
     Marchenko-Pastur law evaluated independently, which is the whole point
     of the comparison. */
  PLOT.spectrum = function (opts) {
    var w = opts.width || 880, h = opts.height || 260;
    var a = axes(w, h, { l: 46, r: 14, t: 12, b: 26 });
    var vals = opts.values.filter(function (v) { return isFinite(v); });
    var xhi = opts.xMax != null ? opts.xMax
      : Math.max.apply(null, vals.concat([opts.lambdaPlus || 0])) * 1.04;
    var xlo = 0;
    var bins = opts.bins || 70;
    var counts = new Array(bins);
    for (var i = 0; i < bins; i++) counts[i] = 0;
    var bw = (xhi - xlo) / bins;
    vals.forEach(function (v) {
      var k = Math.floor((v - xlo) / bw);
      if (k >= 0 && k < bins) counts[k] += 1;
    });
    /* Density, so the bars and the law share a vertical scale. */
    var dens = counts.map(function (c) { return c / (vals.length * bw); });
    var curve = opts.curve || [];
    var yhi = Math.max(
      Math.max.apply(null, dens.concat([0])),
      curve.length ? Math.max.apply(null, curve.map(function (p) { return p[1]; })) : 0
    ) * 1.08 || 1;

    function X(v) { return a.l + a.iw * (v - xlo) / ((xhi - xlo) || 1); }
    function Y(v) { return a.b - a.ih * v / yhi; }

    var out = svgOpen(w, h);
    var ticks = [];
    for (var k = 0; k <= 4; k++) {
      var v = yhi * k / 4; ticks.push({ v: v, y: Y(v) });
    }
    out += gridY(a, ticks, function (v) { return v.toFixed(1); });

    /* Bars. Those beyond the MP edge are the exceedance F_t counts, so they
       are drawn in the pillar colour and the rest in grey: the distinction
       is the measurement, not decoration. */
    var edge = opts.lambdaPlus;
    for (var b = 0; b < bins; b++) {
      if (!dens[b]) continue;
      var x0 = X(xlo + b * bw), x1 = X(xlo + (b + 1) * bw);
      var beyond = edge != null && (xlo + b * bw) >= edge;
      out += '<rect x="' + x0.toFixed(1) + '" y="' + Y(dens[b]).toFixed(1)
        + '" width="' + Math.max(0.8, x1 - x0 - 0.6).toFixed(1)
        + '" height="' + Math.max(0, a.b - Y(dens[b])).toFixed(1)
        + '" fill="' + (beyond ? (opts.beyondColour || "#e3c76a")
                               : (opts.barColour || "#2a2a2d")) + '"/>';
    }
    if (curve.length) {
      var d = "";
      curve.forEach(function (p, i) {
        if (p[0] < xlo || p[0] > xhi) return;
        d += (d ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1) + " ";
      });
      out += '<path d="' + d + '" fill="none" stroke="' + (opts.curveColour
        || "#cfcdc8") + '" stroke-width="1.6"/>';
    }
    [["lambdaMinus", "λ−"], ["lambdaPlus", "λ+"]].forEach(
      function (pair) {
        var at = opts[pair[0]];
        if (at == null) return;
        out += '<line x1="' + X(at) + '" y1="' + a.t + '" x2="' + X(at)
          + '" y2="' + a.b + '" stroke="#c9a63a" stroke-width="1" '
          + 'stroke-dasharray="4 3"/>'
          + '<text x="' + (X(at) + 4) + '" y="' + (a.t + 10)
          + '" font-size="9" fill="#c9a63a">' + pair[1] + " = "
          + at.toFixed(3) + "</text>";
      });
    out += '<line class="ax" x1="' + a.l + '" y1="' + a.b + '" x2="' + a.r
      + '" y2="' + a.b + '"/>';
    for (var t = 0; t <= 6; t++) {
      var xv = xlo + (xhi - xlo) * t / 6;
      out += '<text x="' + X(xv) + '" y="' + (a.b + 14)
        + '" text-anchor="middle" font-size="9">' + xv.toFixed(1) + "</text>";
    }
    out += '<text x="' + (a.l + a.iw / 2) + '" y="' + (h - 2)
      + '" text-anchor="middle" font-size="9">eigenvalue λ</text>';
    out += "</svg>";
    return '<div class="sw-plot">' + out + "</div>";
  };

  /* ---------------------------------------------------------- the gauge */
  /* One gauge, three places: the Command Centre, the Lab's header and
     presentation mode. It animates between values and it renders absence as
     absence. */
  var GAUGE_SEQ = 0;
  function gauge(spec) {
    var o = spec || {};
    var id = "sw-g" + (++GAUGE_SEQ);
    var R = o.r || 54, SW = o.stroke || 9;
    var cx = R + SW, cy = R + SW, size = (R + SW) * 2;
    var SWEEP = 252;                       /* degrees of arc, 0 at -216deg */
    var START = -216;
    function pt(frac) {
      var ang = (START + SWEEP * frac) * Math.PI / 180;
      return [cx + R * Math.cos(ang), cy + R * Math.sin(ang)];
    }
    function arc(from, to) {
      var p0 = pt(clamp(from, 0, 1)), p1 = pt(clamp(to, 0, 1));
      var large = (SWEEP * (to - from)) > 180 ? 1 : 0;
      return "M" + p0[0].toFixed(2) + " " + p0[1].toFixed(2)
        + "A" + R + " " + R + " 0 " + large + " 1 " + p1[0].toFixed(2)
        + " " + p1[1].toFixed(2);
    }
    var withheld = !o.available;
    var value = o.value;
    var colour = o.colour || "#c9a63a";

    var svg = '<svg width="' + size + '" height="' + size + '" viewBox="0 0 '
      + size + " " + size + '">'
      + '<path d="' + arc(0, 1) + '" fill="none" stroke="'
      + (o.track || "#161617") + '" stroke-width="' + SW
      + '" stroke-linecap="butt"/>';
    /* The interval is drawn behind the needle, as a band on the same arc. */
    if (!withheld && o.ci && o.ci[0] != null && o.ci[1] != null) {
      svg += '<path d="' + arc(o.ci[0], o.ci[1]) + '" fill="none" stroke="'
        + colour + '" stroke-opacity=".26" stroke-width="' + SW + '"/>';
    }
    if (!withheld && value != null) {
      svg += '<path id="' + id + '" d="' + arc(0, 1) + '" fill="none" stroke="'
        + colour + '" stroke-width="' + SW + '" stroke-linecap="butt"/>';
    }
    /* Ticks every 0.25, so the scale is readable without a legend. */
    for (var k = 0; k <= 4; k++) {
      var a0 = pt(k / 4), inner = R - SW / 2 - 4;
      var ang = (START + SWEEP * k / 4) * Math.PI / 180;
      svg += '<line x1="' + (cx + inner * Math.cos(ang)).toFixed(1) + '" y1="'
        + (cy + inner * Math.sin(ang)).toFixed(1) + '" x2="'
        + (cx + (inner - 5) * Math.cos(ang)).toFixed(1) + '" y2="'
        + (cy + (inner - 5) * Math.sin(ang)).toFixed(1)
        + '" stroke="#3a3936" stroke-width="1"/>';
    }
    svg += '<text x="' + cx + '" y="' + (cy + R - 2)
      + '" text-anchor="middle" font-size="8.5" fill="#4d4b46" '
      + 'font-family="var(--sw-mono)">0 — 1</text></svg>';

    var read = withheld
      ? '<div class="n wh">' + esc(o.withheldLabel || "WITHHELD") + "</div>"
        + '<div class="ci">' + esc(o.reason || "no value is published") + "</div>"
      : '<div class="n">' + num(value, 3) + "</div>"
        + (o.ci && o.ci[0] != null
            ? '<div class="ci">95% CI ' + num(o.ci[0], 2) + " – "
              + num(o.ci[1], 2) + "</div>" : "")
        + (o.alert ? '<div class="meta" style="color:' + colour + '">'
            + esc(o.alert) + "</div>" : "");
    read += '<div class="meta">' + esc(o.caption || "") + "</div>";

    return { html: '<div class="sw-gauge">' + svg + '<div class="read">' + read
                   + "</div></div>",
             animate: function (host) {
               if (withheld || value == null) return;
               var path = host.querySelector("#" + id);
               if (!path) return;
               var len = 0;
               try { len = path.getTotalLength(); } catch (e) { return; }
               var target = len * clamp(value, 0, 1);
               path.style.strokeDasharray = len + " " + len;
               if (REDUCED) {
                 path.style.strokeDashoffset = String(len - target);
                 return;
               }
               path.style.strokeDashoffset = String(len);
               var t0 = null, DUR = 760;
               function step(ts) {
                 if (t0 == null) t0 = ts;
                 var p = clamp((ts - t0) / DUR, 0, 1);
                 /* easeOutCubic: fast commitment, quiet settle. */
                 var e = 1 - Math.pow(1 - p, 3);
                 path.style.strokeDashoffset = String(len - target * e);
                 if (p < 1) requestAnimationFrame(step);
               }
               requestAnimationFrame(step);
             } };
  }

  /* ----------------------------------------------------------- the shell */
  function root() {
    var n = document.getElementById("sw-root");
    if (n) return n;
    n = el("div", "sw-root");
    n.id = "sw-root";
    n.hidden = true;
    n.innerHTML =
      '<div class="sw-chrome">'
      + '<div class="sw-id"><div class="k" id="sw-k"></div>'
      + '<div class="t" id="sw-t"></div>'
      + '<div class="sw-crumb" id="sw-c"></div></div>'
      + '<div class="sw-tabs" id="sw-tabs"></div>'
      + '<div class="sw-tools">'
      + '<button id="sw-present" title="Presentation mode (P)">PRESENT</button>'
      + '<button class="sw-exit" id="sw-close" title="Back to the console '
      + '(Esc)">CONSOLE</button></div></div>'
      + '<div class="sw-body" id="sw-body"></div>';
    document.body.appendChild(n);
    n.querySelector("#sw-close").onclick = function () { close(); };
    n.querySelector("#sw-present").onclick = function () { present(!PRESENT); };
    return n;
  }

  function present(on) {
    PRESENT = !!on;
    var n = root();
    n.classList.toggle("sw-present", PRESENT);
    try {
      document.documentElement.classList.toggle("sw-presenting", PRESENT);
    } catch (e) { /* styling only */ }
    var b = n.querySelector("#sw-present");
    if (b) b.textContent = PRESENT ? "EXIT PRESENT" : "PRESENT";
    /* The frame height is owned by bridge.js's `sizeFrame()`, which tracks
       the real browser viewport. Presentation mode used to request its own
       taller frame; now that the ordinary frame is already the viewport
       height there is nothing to ask for, and a second writer would fight
       the first. */
    if (OPEN) render();
  }

  function open(id) {
    var def = REG[id];
    var n = root();
    OPEN = id;
    n.hidden = false;
    var k = n.querySelector("#sw-k"), t = n.querySelector("#sw-t");
    k.textContent = def ? (def.kind || "WORKSPACE") : "WORKSPACE";
    t.textContent = def ? def.title : id;
    buildTabs(def);
    render();
  }

  function close() {
    var n = root();
    if (PRESENT) present(false);
    if (REDUCED) { n.hidden = true; OPEN = null; return; }
    n.classList.add("sw-leaving");
    setTimeout(function () {
      n.classList.remove("sw-leaving");
      n.hidden = true;
      OPEN = null;
    }, 140);
  }

  function buildTabs(def) {
    var host = root().querySelector("#sw-tabs");
    host.innerHTML = "";
    if (!def || !def.sections || !def.sections.length) return;
    var current = SECTION[def.id] || def.sections[0].id;
    SECTION[def.id] = current;
    def.sections.forEach(function (s) {
      var b = el("button", s.id === current ? "on" : "", esc(s.label));
      b.onclick = function () {
        SECTION[def.id] = s.id;
        buildTabs(def);
        render();
      };
      host.appendChild(b);
    });
  }

  function render() {
    var n = root(), body = n.querySelector("#sw-body");
    var def = REG[OPEN];
    var crumb = n.querySelector("#sw-c");
    if (!def) {
      body.innerHTML = '<div class="sw-fail"><h5>workspace unavailable</h5>'
        + "<pre>" + esc(OPEN) + " did not register. Its module failed to "
        + "load, so the console is running without it. Everything else is "
        + "unaffected.</pre></div>";
      return;
    }
    var ws = (DATA && DATA.workspaces) || null;
    var section = SECTION[def.id] || (def.sections[0] || {}).id;
    crumb.textContent = "SERAPH · " + (def.title || "").toUpperCase()
      + (section ? " · " + section.toUpperCase() : "");
    if (!DATA) {
      body.innerHTML = empty("waiting for the console",
        "The host has not sent a payload yet. This workspace reads the same "
        + "payload the fourteen-view console does.");
      return;
    }
    if (!ws) {
      body.innerHTML = empty("adapter did not run",
        "<p>The payload carries no <code>workspaces</code> key, so there is "
        + "nothing to draw. That key is written by "
        + "<code>redesign/workspace_payload.py</code> from one guarded line "
        + "in the host; when it fails the host keeps serving the fourteen "
        + "views, which is what you are seeing.</p>");
      return;
    }
    try {
      body.innerHTML = "";
      def.render(body, ws, { section: section, data: DATA, present: PRESENT });
    } catch (err) {
      /* The error is shown, in the workspace, with its stack. It does not
         propagate: the console behind this overlay is still live. */
      body.innerHTML = '<div class="sw-fail"><h5>this workspace failed to '
        + "render</h5><pre>" + esc((err && err.stack) || String(err))
        + "</pre></div>";
      try { console.error("[seraph-ws] " + def.id, err); } catch (e) {}
    }
  }

  /* ------------------------------------------------------------ bindings */
  function bindEntries() {
    var wrap = document.getElementById("sw-entries");
    if (!wrap) return;
    wrap.querySelectorAll("button[data-ws]").forEach(function (b) {
      b.onclick = function (e) {
        e.preventDefault();
        open(b.dataset.ws);
      };
    });
  }

  document.addEventListener("keydown", function (e) {
    if (!OPEN) return;
    if (e.key === "Escape") {
      if (PRESENT) { present(false); } else { close(); }
      e.stopPropagation();
    } else if ((e.key === "p" || e.key === "P") && !e.metaKey && !e.ctrlKey) {
      var tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      present(!PRESENT);
    }
  }, true);

  window.SERAPH_WS = {
    register: function (def) {
      if (!def || !def.id) return;
      REG[def.id] = def;
      if (OPEN === def.id) { buildTabs(def); render(); }
    },
    /* The console's one call into this file. */
    data: function (payload) {
      DATA = payload;
      bindEntries();
      if (OPEN) render();
    },
    open: open,
    close: close,
    present: present,
    isOpen: function () { return OPEN; },
    /* Shared helpers, so the three workspaces have one set. */
    u: { esc: esc, el: el, num: num, pct: pct, day: day, clamp: clamp,
         slab: slab, slabs: slabs, kv: kv, note: note, empty: empty,
         fitCanvas: fitCanvas,
         reduced: function () { return REDUCED; } },
    plot: PLOT,
    gauge: gauge
  };
})();
