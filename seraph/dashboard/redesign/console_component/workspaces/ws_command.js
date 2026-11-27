/* C12 — Global Systemic Risk Command Centre (FR39-FR42).
   ======================================================================
   A full-bleed geographic environment, not a globe in a dashboard card.

   WHAT IS REAL HERE, AND WHAT IS DELIBERATELY NOT DRAWN
   -----------------------------------------------------
   SERAPH does not measure geographic risk. There is no per-country stress
   index in this system, so this surface does not colour countries by risk
   and does not draw a heat field. What it draws instead are two quantities
   that are facts of the record:

     * which jurisdictions SERAPH has **registered sources** in, from
       `MasterData.origin_of(source_id)` with the registry's own `basis`
       string carried through ("jurisdiction", "issuing_office"); and
     * how many **stories** those sources have filed.

   Country outlines are the polygons already embedded in the console
   (`window.SERAPH_GEO`), so no geography is duplicated or invented, and the
   13 sources with no registered jurisdiction are listed as unplaced rather
   than quietly dropped or assigned a plausible capital.

   The projection is orthographic, drawn on a 2D canvas: a real globe, drag
   to rotate, with no second 3D dependency beside the console's own.
   ====================================================================== */
(function () {
  "use strict";
  if (!window.SERAPH_WS) return;

  var U = window.SERAPH_WS.u;
  var esc = U.esc, num = U.num, slab = U.slab, slabs = U.slabs, kv = U.kv;
  var note = U.note, empty = U.empty;

  var C = { ocean: "#07070a", land: "#17171a", landLine: "#242428",
            live: "#c9a63a", home: "#e3c76a", arc: "#8b6bd0",
            txt: "#cfcdc8", dim: "#8a867d", faint: "#4d4b46" };

  var STATE = { lon: 74, lat: 18, dragging: false, auto: true,
                sel: null, raf: null };

  function geo() {
    try { return window.SERAPH_GEO || null; } catch (e) { return null; }
  }

  /* ----------------------------------------------------------- projection */
  function makeProj(w, h, lon0, lat0) {
    var R = Math.min(w, h) * 0.46;
    var cx = w / 2, cy = h / 2;
    var rad = Math.PI / 180;
    var sl0 = Math.sin(lat0 * rad), cl0 = Math.cos(lat0 * rad);
    return {
      R: R, cx: cx, cy: cy,
      at: function (lon, lat) {
        var dl = (lon - lon0) * rad, la = lat * rad;
        var sla = Math.sin(la), cla = Math.cos(la);
        var cosc = sl0 * sla + cl0 * cla * Math.cos(dl);
        if (cosc < 0) return null;                  /* far side of the globe */
        return [cx + R * cla * Math.sin(dl),
                cy - R * (cl0 * sla - sl0 * cla * Math.cos(dl))];
      },
      /* Inverse, for click hit-testing against a country polygon. */
      inv: function (x, y) {
        var dx = (x - cx) / R, dy = (cy - y) / R;
        var rho = Math.sqrt(dx * dx + dy * dy);
        if (rho > 1) return null;
        var c = Math.asin(rho), sc = Math.sin(c), cc = Math.cos(c);
        if (rho < 1e-9) return [lon0, lat0];
        var lat = Math.asin(cc * sl0 + dy * sc * cl0 / rho) / rad;
        var lon = lon0 + Math.atan2(dx * sc,
          rho * cl0 * cc - dy * sl0 * sc) / rad;
        return [lon, lat];
      }
    };
  }

  function drawRings(g, p) {
    g.beginPath();
    g.arc(p.cx, p.cy, p.R, 0, Math.PI * 2);
    g.fillStyle = C.ocean; g.fill();
    g.strokeStyle = "#1c1c20"; g.lineWidth = 1; g.stroke();
    /* Graticule every 20 degrees: enough to read rotation, sparse enough
       not to compete with the outlines. */
    g.strokeStyle = "#121215"; g.lineWidth = 0.6;
    for (var lat = -60; lat <= 60; lat += 20) {
      g.beginPath(); var open = false;
      for (var lon = -180; lon <= 180; lon += 3) {
        var q = p.at(lon, lat);
        if (!q) { open = false; continue; }
        if (open) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]);
        open = true;
      }
      g.stroke();
    }
    for (var lo = -180; lo < 180; lo += 20) {
      g.beginPath(); var op2 = false;
      for (var la = -88; la <= 88; la += 3) {
        var q2 = p.at(lo, la);
        if (!q2) { op2 = false; continue; }
        if (op2) g.lineTo(q2[0], q2[1]); else g.moveTo(q2[0], q2[1]);
        op2 = true;
      }
      g.stroke();
    }
  }

  function drawShapes(g, p, shapes, fill, stroke, lw) {
    g.lineWidth = lw == null ? 0.7 : lw;
    shapes.forEach(function (s) {
      (s.r || []).forEach(function (ring) {
        var started = false, any = false;
        g.beginPath();
        for (var i = 0; i < ring.length; i++) {
          var q = p.at(ring[i][0], ring[i][1]);
          if (!q) { started = false; continue; }
          if (started) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]);
          started = true; any = true;
        }
        if (!any) return;
        g.closePath();
        if (fill) { g.fillStyle = fill; g.fill(); }
        if (stroke) { g.strokeStyle = stroke; g.stroke(); }
      });
    });
  }

  /* A great circle, so a link between two jurisdictions follows the sphere
     rather than cutting across the projection as a straight line. */
  function arc(g, p, a, b, colour, dashPhase) {
    var rad = Math.PI / 180;
    function vec(ll) {
      var la = ll[1] * rad, lo = ll[0] * rad;
      return [Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo),
              Math.sin(la)];
    }
    var v0 = vec(a), v1 = vec(b);
    var dot = Math.max(-1, Math.min(1, v0[0] * v1[0] + v0[1] * v1[1]
      + v0[2] * v1[2]));
    var om = Math.acos(dot);
    if (om < 1e-6) return;
    g.strokeStyle = colour; g.lineWidth = 1;
    g.setLineDash([4, 5]);
    g.lineDashOffset = -dashPhase;
    g.beginPath();
    var open = false;
    for (var t = 0; t <= 1.0001; t += 1 / 54) {
      var s0 = Math.sin((1 - t) * om) / Math.sin(om);
      var s1 = Math.sin(t * om) / Math.sin(om);
      var x = v0[0] * s0 + v1[0] * s1;
      var y = v0[1] * s0 + v1[1] * s1;
      var z = v0[2] * s0 + v1[2] * s1;
      var n = Math.sqrt(x * x + y * y + z * z);
      var lat = Math.asin(z / n) / rad;
      var lon = Math.atan2(y / n, x / n) / rad;
      var q = p.at(lon, lat);
      if (!q) { open = false; continue; }
      if (open) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]);
      open = true;
    }
    g.stroke();
    g.setLineDash([]);
  }

  function pointInRing(pt, ring) {
    var inside = false;
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      var xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
      if (((yi > pt[1]) !== (yj > pt[1]))
          && (pt[0] < (xj - xi) * (pt[1] - yi) / ((yj - yi) || 1e-12) + xi)) {
        inside = !inside;
      }
    }
    return inside;
  }

  /* ------------------------------------------------------------- drawing */
  function paint(canvas, cmd, tick) {
    var fit = U.fitCanvas(canvas, 900, 600);
    var g = fit.g, w = fit.w, h = fit.h;

    var p = makeProj(w, h, STATE.lon, STATE.lat);
    drawRings(g, p);

    var G = geo();
    var places = cmd.places || [];
    var byIso = {};
    places.forEach(function (pl) { if (pl.iso) byIso[pl.iso] = pl; });
    var maxStories = Math.max.apply(null,
      places.map(function (pl) { return pl.stories; }).concat([1]));

    if (G && G.world) {
      /* Countries with no registered source: dim land, no implication. */
      drawShapes(g, p, G.world.filter(function (c) { return !byIso[c.i]; }),
                 C.land, C.landLine, 0.6);
      /* Countries that host a registered source: brass, intensity by the
         number of stories filed. This is acquisition coverage, which is
         what the legend says it is. */
      G.world.filter(function (c) { return byIso[c.i]; }).forEach(function (c) {
        var pl = byIso[c.i];
        var t = Math.sqrt(pl.stories / maxStories);
        drawShapes(g, p, [c],
          "rgba(201,166,58," + (0.16 + 0.5 * t).toFixed(3) + ")",
          STATE.sel === pl.place_id ? C.home : "#6a5a2c",
          STATE.sel === pl.place_id ? 1.6 : 0.8);
      });
    }
    if (G && G.india) {
      drawShapes(g, p, G.india, "rgba(227,199,106,.10)", "#4a4028", 0.5);
    }

    /* Links from every placed jurisdiction to the home market. SERAPH's
       universe is NSE, so the home market is the reference point; the line
       says "this source files about a market we measure here", which is a
       relationship of the registry, not a measured transmission channel. */
    var home = cmd.home || { lat: 22, lon: 79 };
    places.forEach(function (pl) {
      if (pl.lat == null || pl.place_id === "in") return;
      arc(g, p, [pl.lon, pl.lat], [home.lon, home.lat],
          STATE.sel === pl.place_id ? "rgba(240,224,168,.75)"
                                    : "rgba(139,107,208,.34)",
          (tick || 0) / 26);
    });

    /* Markers last, so they sit above both land and arcs. */
    places.forEach(function (pl) {
      if (pl.lat == null) return;
      var q = p.at(pl.lon, pl.lat);
      if (!q) return;
      var r = 3 + 9 * Math.sqrt(pl.stories / maxStories);
      var on = STATE.sel === pl.place_id;
      g.beginPath(); g.arc(q[0], q[1], r, 0, Math.PI * 2);
      g.fillStyle = on ? C.home : "rgba(201,166,58,.72)"; g.fill();
      g.strokeStyle = "#0a0a0b"; g.lineWidth = 1.4; g.stroke();
      if (on || pl.stories > maxStories * 0.18) {
        g.font = "10px " + (getComputedStyle(document.body).getPropertyValue(
          "--mono") || "monospace");
        g.fillStyle = on ? C.home : C.dim;
        g.textAlign = "left";
        g.fillText(pl.name + "  " + pl.stories, q[0] + r + 5, q[1] + 3.5);
      }
    });
    return p;
  }

  /* ------------------------------------------------------------- panels */
  function gaugePanel(ws) {
    var G = ws.gauge || {};
    var live = G.live || {}, arch = G.archived || {};
    var colours = { red: "#b7362a", amber: "#d2922e", green: "#4f9e6a" };
    var g1 = window.SERAPH_WS.gauge({
      available: !!live.available, value: live.csrs,
      withheldLabel: live.withheld ? "WITHHELD" : "NO LIVE VALUE",
      reason: live.reason || "the live runtime published no composite",
      caption: "LIVE · " + (live.ts ? U.day(live.ts) : "no vintage"),
      r: 46, stroke: 8
    });
    var g2 = window.SERAPH_WS.gauge({
      available: !!arch.available, value: arch.csrs, ci: arch.ci,
      colour: colours[arch.alert_level] || "#c9a63a",
      alert: arch.alert_level ? String(arch.alert_level).toUpperCase() : "",
      reason: "the archived run published no composite",
      caption: "ARCHIVED · " + (arch.date || "—"),
      r: 46, stroke: 8
    });
    return { html: '<div class="sw-cmd-side"><h5>Composite systemic risk</h5>'
      + g1.html + '<div style="height:12px"></div>' + g2.html
      + '<div style="margin-top:9px">' + kv([
          ["mode", esc(arch.reconciliation_mode || "—")],
          ["mask", (arch.mask || []).map(function (m, i) {
            return (["hawkes", "rmt", "hamilton"][i] || "?")
              + (m ? " ✓" : " ✗"); }).join("  ")],
          ["weights", esc(String(arch.weights_artefact_id || "").slice(0, 16)
            || "—")]
        ]) + "</div></div>",
      animate: function (host) { g1.animate(host); g2.animate(host); } };
  }

  function ledger(cmd) {
    var rows = (cmd.places || []).map(function (pl) {
      return '<div class="r' + (STATE.sel === pl.place_id ? " on" : "")
        + '" data-place="' + esc(pl.place_id) + '">'
        + "<b>" + esc(pl.name) + '</b><span class="n">' + pl.stories
        + "</span>"
        + '<span class="s">' + esc(pl.kind) + " · " + pl.sources.length
        + " source" + (pl.sources.length === 1 ? "" : "s") + " · basis: "
        + esc(pl.basis || "unstated") + "</span></div>";
    }).join("");
    var unplaced = (cmd.unplaced || []);
    var unStories = unplaced.reduce(function (a, u) { return a + u.stories; }, 0);
    return '<div class="sw-cmd-side"><h5>Registered jurisdictions</h5>'
      + '<div class="sw-ledger" id="sw-ledger">' + rows + "</div>"
      + '<h5 style="margin-top:14px">No registered jurisdiction</h5>'
      + '<div class="sw-ledger">' + unplaced.map(function (u) {
          return '<div class="r" style="cursor:default"><b>'
            + esc(u.provider) + '</b><span class="n">' + u.stories
            + "</span></div>"; }).join("") + "</div>"
      + note("<b>" + unplaced.length + " of "
        + (unplaced.length + (cmd.places || []).length) + " sources</b> have "
        + "no place in the registry, covering " + unStories.toLocaleString()
        + " stories. They are listed, not placed: assigning them a plausible "
        + "capital would put geography on screen that the registry does not "
        + "hold.")
      + "</div>";
  }

  function detail(cmd) {
    if (!STATE.sel) return "";
    var pl = (cmd.places || []).filter(function (p) {
      return p.place_id === STATE.sel; })[0];
    if (!pl) return "";
    return '<div class="sw-ov bl"><h5>' + esc(pl.name) + " · "
      + esc(pl.kind) + "</h5>"
      + slabs([
          slab("Stories filed", pl.stories.toLocaleString(), "acquired"),
          slab("Sources", String(pl.sources.length), "registered here"),
          slab("Coordinates", num(pl.lat, 2) + ", " + num(pl.lon, 2),
               "registry", { small: true }),
          slab("Basis", esc(pl.basis || "—"), "registry field",
               { small: true })
        ])
      + '<div class="sw-ledger">' + pl.sources.map(function (s) {
          return '<div class="r" style="cursor:default"><b>'
            + esc(s.provider) + '</b><span class="n">' + s.stories
            + '</span><span class="s">' + esc(s.kind) + "</span></div>";
        }).join("") + "</div></div>";
  }

  /* ----------------------------------------------------------- overview */
  function overview(ws) {
    var cmd = ws.command || {}, feed = ws.feed || {};
    var G = ws.gauge || {};
    var arch = G.archived || {};
    var totals = feed.totals || {};
    var placed = (cmd.places || []).reduce(function (a, p) {
      return a + p.stories; }, 0);
    var out = slabs([
      slab("Composite (archived)", num(arch.csrs, 3),
           arch.alert_level ? String(arch.alert_level).toUpperCase()
             : "no level",
           { colour: ({ red: "#b7362a", amber: "#d2922e",
                        green: "#4f9e6a" })[arch.alert_level] }),
      slab("Pillars in the mask",
           String((arch.mask || []).filter(Boolean).length) + " of 3",
           "availability mask"),
      slab("Reconciliation", esc(arch.reconciliation_mode || "—"),
           "mode", { small: true }),
      slab("Stories acquired", (totals.stories || 0).toLocaleString(),
           "flow F2"),
      slab("Event clusters", (totals.clusters || 0).toLocaleString(),
           "syndication groups"),
      slab("Sources", String(totals.sources || 0), "registered"),
      slab("Placed jurisdictions", String((cmd.places || []).length),
           "with coordinates"),
      slab("Stories placed", placed.toLocaleString(), "of "
           + (totals.stories || 0).toLocaleString())
    ]);
    out += '<div class="sw-grid2">';
    out += '<div class="sw-panel"><h4>Decision in force</h4>'
      + '<p class="sub">The composite the console is showing, and the audit '
      + "trail that makes it falsifiable.</p>"
      + kv([
        ["session", esc(arch.date || "—")],
        ["evaluated at", esc(arch.ts || "—")],
        ["CSRS", num(arch.csrs, 6)],
        ["95% CI", arch.ci && arch.ci[0] != null
          ? num(arch.ci[0], 4) + " – " + num(arch.ci[1], 4) : "—"],
        ["variance", num(arch.variance, 6)],
        ["ξ mode", esc(arch.xi_mode || "—")],
        ["weights artefact", esc(arch.weights_artefact_id || "—")],
        ["mask", (arch.mask || []).map(function (m, i) {
          return (["hawkes", "rmt", "hamilton"][i] || "?") + "="
            + (m ? "in" : "out"); }).join("  ")],
        ["Shapley", (arch.shapley || []).map(function (v, i) {
          return (["hawkes", "rmt", "hamilton"][i] || "?") + " "
            + num(v, 3); }).join("   ")]
      ])
      + note("Every <code>CsrsPoint</code> carries its mask and its "
        + "weights-artefact id. That pair is what lets an ablation row be "
        + "checked against the run that produced it, which is why neither "
        + "is ever simplified away.")
      + "</div>";
    out += '<div class="sw-panel"><h4>What this surface does not claim</h4>'
      + '<p class="sub">Stated here rather than in a footnote, because a '
      + 'command centre is exactly the kind of screen that invites the '
      + 'wrong reading.</p>'
      + (ws.limits || []).map(function (l) {
          return note(esc(l)); }).join("")
      + "</div></div>";
    return out;
  }

  /* ------------------------------------------------- mountable globe ----
     RISK MAP and this workspace were two globes over the same geography,
     which is the duplication the navigation audit found. The acquisition
     globe is published here so RISK MAP can host it as one more mode
     beside INDIA / GLOBAL / ASSETS, rather than living behind a second
     entry point of its own.

     `mount` takes a canvas and a host for the side panel, and owns the
     paint loop and the pointer bindings until `unmount` is called. It is
     the same `paint()` the workspace used, so there is one renderer. */
  var MOUNTED = null;

  function mount(canvas, panelHost, data) {
    unmount();
    var cmd = ((data || {}).workspaces || {}).command || {};
    if (!cmd.available || !geo()) {
      if (panelHost) {
        panelHost.innerHTML = '<div class="sw-cmd-side"><h5>Source '
          + "geography</h5><p class=\"rd-reason\">"
          + esc(cmd.reason || "the registry or the outlines are unavailable")
          + "</p></div>";
      }
      return false;
    }
    if (panelHost) panelHost.innerHTML = ledger(cmd);

    var proj = null, tick = 0, raf = null, last = null;
    function frame() {
      if (!document.body.contains(canvas)) { raf = null; return; }
      if (STATE.auto && !STATE.dragging) STATE.lon += 0.055;
      tick += 1;
      proj = paint(canvas, cmd, tick);
      raf = requestAnimationFrame(frame);
    }
    /* First paint is synchronous, so the globe is correct even where
       requestAnimationFrame never fires (measured: it does not, in this
       component's iframe on at least one host). */
    proj = paint(canvas, cmd, 0);
    if (!U.reduced()) frame();

    function onDown(e) {
      STATE.dragging = true; STATE.auto = false;
      last = [e.clientX, e.clientY];
      try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    }
    function onMove(e) {
      if (!STATE.dragging || !last) return;
      STATE.lon -= (e.clientX - last[0]) * 0.32;
      STATE.lat = U.clamp(STATE.lat + (e.clientY - last[1]) * 0.26, -82, 82);
      last = [e.clientX, e.clientY];
      if (!raf) proj = paint(canvas, cmd, tick);
    }
    function onUp(e) {
      STATE.dragging = false; last = null;
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) {}
    }
    function onClick(e) {
      if (!proj) return;
      var box = canvas.getBoundingClientRect();
      var x = e.clientX - box.left, y = e.clientY - box.top;
      var hit = null, best = 1e9;
      (cmd.places || []).forEach(function (pl) {
        if (pl.lat == null) return;
        var q = proj.at(pl.lon, pl.lat);
        if (!q) return;
        var dd = Math.hypot(q[0] - x, q[1] - y);
        if (dd < 16 && dd < best) { best = dd; hit = pl.place_id; }
      });
      STATE.sel = (hit === STATE.sel) ? null : hit;
      if (panelHost) {
        panelHost.innerHTML = ledger(cmd) + detail(cmd);
        bindLedger(panelHost, cmd, function () {
          if (!raf) proj = paint(canvas, cmd, tick);
        });
      }
      if (!raf) proj = paint(canvas, cmd, tick);
    }
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("click", onClick);
    if (panelHost) {
      bindLedger(panelHost, cmd, function () {
        if (!raf) proj = paint(canvas, cmd, tick);
      });
    }

    MOUNTED = function () {
      if (raf) cancelAnimationFrame(raf);
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("click", onClick);
      MOUNTED = null;
    };
    return true;
  }

  function unmount() { if (MOUNTED) MOUNTED(); }

  /* Shared by the mounted globe and the workspace: selecting a row flies
     the globe to it and opens its detail. */
  function bindLedger(host, cmd, repaint) {
    host.querySelectorAll("#sw-ledger .r[data-place]").forEach(function (r) {
      r.onclick = function () {
        var id = r.dataset.place;
        STATE.sel = (STATE.sel === id) ? null : id;
        var pl = (cmd.places || []).filter(function (p) {
          return p.place_id === id; })[0];
        if (pl && pl.lat != null && STATE.sel) {
          STATE.auto = false;
          STATE.lon = pl.lon; STATE.lat = pl.lat;
        }
        host.innerHTML = ledger(cmd) + detail(cmd);
        bindLedger(host, cmd, repaint);
        if (repaint) repaint();
      };
    });
  }

  window.SERAPH_CMD_GLOBE = { mount: mount, unmount: unmount };

  /* ------------------------------------------------------------ register */
  window.SERAPH_WS.register({
    id: "command",
    kind: "GLOBAL RISK COMMAND CENTRE",
    title: "Acquisition geography and the decision in force",
    sections: [
      { id: "globe", label: "GLOBE" },
      { id: "overview", label: "SYSTEMIC OVERVIEW" }
    ],
    render: function (host, ws, ctx) {
      var cmd = ws.command || {};
      if (ctx.section === "overview") {
        host.innerHTML = '<div style="padding:0">' + overview(ws) + "</div>";
        return;
      }
      if (!cmd.available) {
        host.innerHTML = empty("geography unavailable",
          "<p>" + esc(cmd.reason || "the news store could not be read")
          + "</p>");
        return;
      }
      if (!geo()) {
        host.innerHTML = empty("outlines not exposed",
          "<p>The console's country polygons are not published as "
          + "<code>window.SERAPH_GEO</code>, so this view has no geography "
          + "to draw. The systemic overview section still works.</p>");
        return;
      }

      /* Three regions, the globe taking the centre and the largest share.
         The panels used to float over the map at every width, so on a
         laptop they covered the thing they were annotating. */
      var g = gaugePanel(ws);
      host.innerHTML = '<div class="sw-cmd">'
        + '<div class="sw-cmd-left">' + g.html + "</div>"
        + '<div class="sw-cmd-map"><div class="sw-map-wrap">'
        + '<canvas id="sw-globe"></canvas>' + detail(cmd)
        + '<div class="sw-hint">drag to rotate · click a marker or a '
        + "lit country · P for presentation mode</div></div></div>"
        + '<div class="sw-cmd-right">' + ledger(cmd) + "</div>"
        + "</div>";
      g.animate(host);

      var canvas = host.querySelector("#sw-globe");
      var proj = null, tick = 0;

      function frame() {
        if (!document.body.contains(canvas)) { STATE.raf = null; return; }
        if (STATE.auto && !STATE.dragging) STATE.lon += 0.055;
        tick += 1;
        proj = paint(canvas, cmd, tick);
        STATE.raf = requestAnimationFrame(frame);
      }
      if (STATE.raf) cancelAnimationFrame(STATE.raf);
      if (U.reduced()) { STATE.auto = false; proj = paint(canvas, cmd, 0); }
      else frame();

      /* Drag to rotate. Pointer events so a trackpad, a mouse and a touch
         screen all behave the same. */
      var last = null;
      canvas.addEventListener("pointerdown", function (e) {
        STATE.dragging = true; STATE.auto = false;
        last = [e.clientX, e.clientY];
        try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
      });
      canvas.addEventListener("pointermove", function (e) {
        if (!STATE.dragging || !last) return;
        STATE.lon -= (e.clientX - last[0]) * 0.32;
        STATE.lat = U.clamp(STATE.lat + (e.clientY - last[1]) * 0.26, -82, 82);
        last = [e.clientX, e.clientY];
        if (U.reduced()) paint(canvas, cmd, 0);
      });
      canvas.addEventListener("pointerup", function (e) {
        STATE.dragging = false; last = null;
        try { canvas.releasePointerCapture(e.pointerId); } catch (err) {}
      });

      function reselect() {
        var sel = detail(cmd);
        var old = host.querySelector(".sw-ov.bl");
        if (old) old.remove();
        if (sel) {
          host.querySelector(".sw-map-wrap").insertAdjacentHTML(
            "beforeend", sel);
        }
        host.querySelectorAll("#sw-ledger .r").forEach(function (r) {
          r.classList.toggle("on", r.dataset.place === STATE.sel);
        });
      }

      canvas.addEventListener("click", function (e) {
        if (!proj) return;
        var box = canvas.getBoundingClientRect();
        var x = e.clientX - box.left, y = e.clientY - box.top;
        /* Markers win over countries: they are the smaller target and the
           more specific answer. */
        var hit = null, best = 1e9;
        (cmd.places || []).forEach(function (pl) {
          if (pl.lat == null) return;
          var q = proj.at(pl.lon, pl.lat);
          if (!q) return;
          var d = Math.hypot(q[0] - x, q[1] - y);
          if (d < 16 && d < best) { best = d; hit = pl.place_id; }
        });
        if (!hit) {
          var ll = proj.inv(x, y);
          var G2 = geo();
          if (ll && G2 && G2.world) {
            for (var i = 0; i < G2.world.length; i++) {
              var c = G2.world[i];
              for (var j = 0; j < (c.r || []).length; j++) {
                if (pointInRing(ll, c.r[j])) {
                  var match = (cmd.places || []).filter(function (p) {
                    return p.iso === c.i; })[0];
                  if (match) hit = match.place_id;
                  break;
                }
              }
              if (hit) break;
            }
          }
        }
        STATE.sel = (hit === STATE.sel) ? null : hit;
        reselect();
      });

      host.querySelectorAll("#sw-ledger .r[data-place]").forEach(function (r) {
        r.onclick = function () {
          var id = r.dataset.place;
          STATE.sel = (STATE.sel === id) ? null : id;
          /* Fly the globe to the selection rather than teleporting: the
             rotation is what tells the viewer where it went. */
          var pl = (cmd.places || []).filter(function (p) {
            return p.place_id === id; })[0];
          if (pl && pl.lat != null && STATE.sel) {
            STATE.auto = false;
            if (U.reduced()) { STATE.lon = pl.lon; STATE.lat = pl.lat; }
            else {
              var l0 = STATE.lon, a0 = STATE.lat, t0 = null;
              /* Take the short way round the meridian. */
              var dl = ((pl.lon - l0 + 540) % 360) - 180;
              (function fly(ts) {
                if (t0 == null) t0 = ts;
                var p = U.clamp((ts - t0) / 620, 0, 1);
                var e2 = 1 - Math.pow(1 - p, 3);
                STATE.lon = l0 + dl * e2;
                STATE.lat = a0 + (pl.lat - a0) * e2;
                if (p < 1) requestAnimationFrame(fly);
              })(performance.now());
            }
          }
          reselect();
        };
      });
    }
  });
})();
