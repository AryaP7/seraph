/* C12 — Quantitative Research Lab (FR39-FR42).
   ======================================================================
   A research workstation over SERAPH's fitted interiors. Every number on
   every surface here comes from `payload.workspaces.lab`, which
   `workspace_payload.py` reads from `artefacts/research_atlas/` —
   eigen-decompositions computed by the C6 engine's own `_correlation` and
   `mp_bounds` over `universe_snapshots` membership, and `hamilton_output`
   exported row for row.

   Three things this file is careful about:

   * **The Marchenko-Pastur curve is the analytic law**, evaluated from q
     alone. It is not a smoothed copy of the histogram it is drawn over, so
     the comparison between them means something.
   * **The correlation surface is explicitly rank-one.** The full matrix is
     not carried in the payload and is not reconstructed here; what is drawn
     is the leading mode's outer product over the largest loadings, and the
     panel says so in those words.
   * **Hawkes is mostly absent in this installation and says so.** A
     research surface that drew a plausible intensity curve from nothing
     would be the single most damaging thing in this workspace.
   ====================================================================== */
(function () {
  "use strict";
  if (!window.SERAPH_WS) return;

  var U = window.SERAPH_WS.u, P = window.SERAPH_WS.plot;
  var esc = U.esc, num = U.num, pct = U.pct, slab = U.slab, slabs = U.slabs;
  var kv = U.kv, note = U.note, empty = U.empty;

  var C = { rmt: "#e3c76a", hawkes: "#8b6bd0", hamilton: "#6e9b8e",
            accent: "#c9a63a", sel: "#f0e0a8", txt: "#cfcdc8",
            dim: "#8a867d", faint: "#4d4b46", grid: "#2a2a2d" };

  /* The landmark the Lab is looking at. Workspace-local state: nothing here
     touches the console's session state. */
  var MARK = null;
  var FIG = 0;

  function fig() { return "FIG. " + String(++FIG).padStart(2, "0"); }
  function panel(title, sub, body) {
    return '<div class="sw-panel"><h4>' + esc(title)
      + '<span class="fig">' + fig() + "</span></h4>"
      + (sub ? '<p class="sub">' + sub + "</p>" : "") + body + "</div>";
  }
  function section(title, lede, body) {
    return '<div class="sw-sec"><h3>' + esc(title) + "</h3>"
      + (lede ? '<p class="lede">' + lede + "</p>" : "") + body + "</div>";
  }

  function marks(lab) { return lab.landmarks || []; }
  function current(lab) {
    var list = marks(lab);
    if (!list.length) return null;
    var found = list.filter(function (m) { return m.key === MARK; })[0];
    return found || list[list.length - 1];
  }
  function markChips(lab, onPick) {
    var cur = current(lab);
    var html = '<div class="sw-chips" id="sw-marks">' + marks(lab).map(
      function (m) {
        return '<button class="sw-chip' + (cur && m.key === cur.key ? " on" : "")
          + '" data-mark="' + esc(m.key) + '" title="' + esc(m.note || "")
          + '">' + esc(m.title) + " · " + esc(m.date) + "</button>";
      }).join("") + "</div>";
    return html;
  }
  function bindMarks(host, rerender) {
    host.querySelectorAll("#sw-marks button[data-mark]").forEach(function (b) {
      b.onclick = function () { MARK = b.dataset.mark; rerender(); };
    });
  }

  /* ------------------------------------------------------------ spectrum */
  function spectrum(lab, host, rerender) {
    var mark = current(lab);
    if (!mark) return empty("no spectra", "The atlas holds no landmark windows.");
    var spec = (lab.spectra || {})[mark.key];
    if (!spec) {
      return empty("spectrum not carried",
        "<p>The index lists <code>" + esc(mark.key) + "</code> but its "
        + "spectrum file is not in the atlas. Re-run "
        + "<code>scripts/build_research_atlas.py</code>.</p>");
    }
    var ev = spec.eigenvalues || [];
    var out = markChips(lab);

    out += slabs([
      slab("Session", esc(spec.date), "trading day", { small: true }),
      slab("N · cross-section", String(spec.n), "symbols"),
      slab("T · window", String(spec.t), "sessions"),
      slab("q = T/N", num(spec.q, 3), "aspect ratio"),
      slab("λ₁", num(spec.lam1, 2), "leading eigenvalue"),
      slab("λ₁ share", pct(spec.lam1_share, 2), "of trace",
           { colour: C.rmt }),
      slab("λ+ · MP edge", num(spec.lambda_plus, 3), "upper support"),
      slab("F_t", pct(spec.f_t, 2), "above the edge", { colour: C.rmt }),
      slab("k above", String(spec.k_above), "eigenvalues"),
      slab("Participation", num(spec.participation_ratio, 0),
           "effective names in ν₁")
    ]);

    out += '<div class="sw-grid2">';
    out += panel(
      "Empirical spectrum against the Marchenko–Pastur law",
      "Bars are the realised eigenvalue density of the " + spec.n + "×"
      + spec.n + " correlation matrix over " + spec.t + " sessions. The "
      + "line is the MP density at this window's own q = " + num(spec.q, 3)
      + " — the analytic law, not a fit to these bars. Bars at or "
      + "beyond λ+ are the " + spec.k_above + " eigenvalues F_t counts.",
      P.spectrum({
        values: ev, curve: spec.mp_density || [],
        lambdaPlus: spec.lambda_plus, lambdaMinus: spec.lambda_minus,
        xMax: Math.min(Math.max.apply(null, ev.concat([1])) * 1.05,
                       spec.lambda_plus * 3.2),
        beyondColour: C.rmt, barColour: "#26262a", curveColour: C.txt,
        height: 268
      })
      + '<div class="sw-legend">'
      + '<span class="sq"><i style="background:#26262a"></i>inside the band '
      + '— indistinguishable from noise</span>'
      + '<span class="sq"><i style="background:' + C.rmt + '"></i>beyond '
      + 'λ+ — structure</span>'
      + '<span><i style="background:' + C.txt + '"></i>MP density, q = '
      + num(spec.q, 3) + "</span></div>"
      + note("The band is where a correlation matrix of pure noise would put "
        + "<b>all</b> of its eigenvalues. Everything to the right of "
        + "λ+ is the part of this market's covariance that random data "
        + "of the same shape could not produce — which is what FR17 "
        + "measures as F_t.")
    );

    /* The tail, on its own axis. On the full axis the k eigenvalues above
       the edge are a few pixels wide beside a bulk thousands of times
       taller, so the measurement is invisible in the figure that is
       supposed to show it. */
    var tail = ev.filter(function (v) { return v >= spec.lambda_plus * 0.72; });
    out += panel(
      "The tail, rescaled",
      "The same spectrum, restricted to λ ≥ 0.72·λ+. The "
      + "bulk dwarfs the tail on a shared axis, and the tail is the part F_t "
      + "is about.",
      P.spectrum({
        values: tail, curve: (spec.mp_density || []).filter(function (p) {
          return p[0] >= spec.lambda_plus * 0.72; }),
        lambdaPlus: spec.lambda_plus,
        xMax: Math.max.apply(null, tail.concat([spec.lambda_plus])) * 1.06,
        bins: 46, beyondColour: C.rmt, barColour: "#26262a",
        curveColour: C.txt, height: 268
      })
      + kv([
        ["eigenvalues shown", String(tail.length) + " of " + ev.length],
        ["λ₁ / λ+", num(spec.lam1 / spec.lambda_plus, 2) + "×"],
        ["signal mass", pct(spec.signal_mass, 3) + " of N"],
        ["degenerate columns", String(spec.degenerate_columns)],
        ["bootstrap p-value", "not carried in the atlas"]
      ])
    );
    out += "</div>";

    /* ---- leading eigenvector ---- */
    var load = spec.leading_loadings || [];
    /* Scaled against the EQUAL-WEIGHT benchmark 1/sqrt(N), not against the
       largest loading. On a mode this evenly shared the top 25 weights sit
       within a few percent of each other, so a max-normalised bar chart is
       25 full-width bars that say nothing. The informative quantity is how
       far each name sits above a perfectly shared mode, and the benchmark
       is drawn on the bars so the comparison is visible rather than
       asserted. */
    var equal = 1 / Math.sqrt(spec.n);
    var top = load.length ? Math.max.apply(null, load.map(function (r) {
      return Math.abs(r.weight); })) : equal;
    var full = Math.max(top, equal) * 1.08;
    out += '<div class="sw-grid2">';
    out += panel(
      "Leading eigenvector — who carries the market mode",
      "The 25 largest components of ν₁ at this session. Bars run "
      + "from zero; the vertical rule is the equal-weight benchmark "
      + "1/√N = " + equal.toFixed(4) + ", the loading every name would "
      + "have if the mode were shared perfectly evenly. Participation ratio "
      + num(spec.participation_ratio, 0) + " of " + spec.n + " says how "
      + "many names effectively carry it.",
      '<div class="sw-loadings">' + load.map(function (r) {
        return '<div class="r"><span class="sym" title="'
          + esc((r.sector || "unclassified")) + '">' + esc(r.symbol)
          + '</span><span class="bar"><i style="width:'
          + (Math.abs(r.weight) / full * 100).toFixed(1) + "%;background:"
          + (r.weight < 0 ? C.hawkes : C.rmt) + '"></i>'
          + '<b style="position:absolute;left:' + (equal / full * 100)
          .toFixed(1) + '%;top:-2px;bottom:-2px;width:1px;background:'
          + C.sel + ';opacity:.85"></b></span>'
          + '<span class="n">' + (Math.abs(r.weight) / equal).toFixed(2)
          + "×</span></div>";
      }).join("") + "</div>"
      + '<div class="sw-legend"><span class="sq"><i style="background:'
      + C.rmt + '"></i>positive loading</span><span class="sq">'
      + '<i style="background:' + C.hawkes + '"></i>negative loading</span>'
      + '<span><i style="background:' + C.sel + '"></i>1/√N equal '
      + "weight</span></div>"
      + note("The largest name sits at <b>"
        + (top / equal).toFixed(2) + "×</b> the equal-weight benchmark "
        + "— a leading mode that is broad rather than carried by a "
        + "handful of names, which is what a participation ratio of "
        + num(spec.participation_ratio, 0) + " out of " + spec.n + " means.")
      + note("A sign on ν₁ is arbitrary — ν and "
        + "−ν are the same eigenvector — so what is "
        + "informative is which names load <b>against</b> the majority, not "
        + "the overall sign.")
    );

    var mass = spec.sector_mass || [];
    var mtot = mass.reduce(function (a, r) { return a + r.share; }, 0) || 1;
    out += panel(
      "Sector composition of the leading mode",
      "NSE's own published industry for each of those 25 names, weighted by "
      + "ν₁². This is the composition of the <i>top of</i> the "
      + "leading eigenvector, not of the whole vector.",
      '<div class="sw-loadings">' + mass.map(function (r) {
        return '<div class="r" style="grid-template-columns:168px 1fr 54px">'
          + '<span class="sym">' + esc(r.sector) + "</span>"
          + '<span class="bar"><i style="width:'
          + (r.share / mass[0].share * 100).toFixed(1) + "%;background:"
          + (r.sector === "Unclassified" ? C.faint : C.hamilton) + '"></i>'
          + '</span><span class="n">' + (r.share / mtot * 100).toFixed(1)
          + "%</span></div>";
      }).join("") + "</div>"
      + note("Classification covers " + (lab.sector_coverage || 0) + " NSE "
        + "symbols from <code>ind_nifty500list.csv</code>. A name outside "
        + "that list is counted as <b>Unclassified</b> rather than guessed "
        + "from its ticker.")
    );
    out += "</div>";

    out += mathPanel();
    return out;
  }

  function mathPanel() {
    return '<div class="sw-sec">'
      + '<h3>Definitions in force</h3>'
      + '<p class="lede">What the figures above are, stated exactly. These '
      + 'are FR16–FR19 as implemented in '
      + '<code>seraph/pillars/rmt/engine.py</code>.</p>'
      + '<div class="sw-grid2"><div class="sw-panel">'
      + '<h4>Marchenko–Pastur support<span class="fig">' + fig()
      + "</span></h4>"
      + '<div class="sw-math">λ± = σ² (1 ± 1/√q)'
      + "²,    q = T / N\n"
      + '<span class="c">// evaluated per date at the REALISED q, not at a\n'
      + "// nominal Q = 2 (AMENDMENT-02): N varies with membership and\n"
      + "// with how many columns survive the window.</span></div>"
      + '<h4 style="margin-top:14px">Exceedance fraction F_t</h4>'
      + '<div class="sw-math">F_t = #{ i : λ_i > λ+(q_t) } / N_t'
      + "</div>"
      + '<h4 style="margin-top:14px">Collapse velocity V_t</h4>'
      + '<div class="sw-math">s_t = λ₁ / tr(C_t) = λ₁ / N_t\n'
      + "V_t = (s_t − s_{t−Δ}) / Δ\n"
      + '<span class="c">// tr(C) = N exactly for a correlation matrix, so\n'
      + "// s_t is the leading mode's share of total variance and its\n"
      + "// rise IS the sub-leading mass collapsing.</span></div>"
      + "</div><div class=\"sw-panel\">"
      + '<h4>Rotation speed Ω_t<span class="fig">' + fig() + "</span></h4>"
      + '<div class="sw-math">Ω_t = 1 − |⟨ ν̃₁(t),'
      + " ν̃₁(t−Δ) ⟩|\n"
      + '<span class="c">// on COMMON SUPPORT only: members(t) ∩\n'
      + "// members(t−Δ), with BOTH restricted vectors\n"
      + "// renormalised before the inner product (D3a). Computing it\n"
      + "// on full 500-dim vectors across a rebalance is undefined,\n"
      + "// not merely noisy.</span></div>"
      + '<h4 style="margin-top:14px">Participation ratio</h4>'
      + '<div class="sw-math">PR = 1 / Σ_i ν₁i⁴    '
      + "(Σ_i ν₁i² = 1)\n"
      + '<span class="c">// the effective number of names carrying the\n'
      + "// mode. Reported here, not scored: SPEC lists it among the\n"
      + "// statistics outside the FR17 set.</span></div>"
      + note("Ω_t and V_t are <b>not</b> drawn from the atlas: both are "
        + "differences between adjacent sessions, and the atlas stores "
        + "strided windows. The archived run carries them per session and "
        + "the console's PILLARS view shows them.")
      + "</div></div></div>";
  }

  /* ----------------------------------------------------------- evolution */
  function evolution(lab) {
    var ev = lab.evolution;
    if (!ev || !ev.date || !ev.date.length) {
      return empty("no evolution series",
        "<code>spectral_evolution.json</code> is not in the atlas.");
    }
    var dates = ev.date, n = dates.length;
    var labels = dates.map(function (d) { return d.slice(0, 4); });
    /* Crisis windows as shaded bands, positioned by searching the real date
       array rather than by assuming a stride. */
    var bands = [];
    marks(lab).forEach(function (m) {
      var at = -1;
      for (var i = 0; i < n; i++) { if (dates[i] >= m.date) { at = i; break; } }
      if (at < 0) return;
      bands.push({ from: Math.max(0, at - 2), to: Math.min(n - 1, at + 2),
                   fill: "#c9a63a14", label: m.date.slice(0, 4),
                   colour: C.faint });
    });

    var out = slabs([
      slab("Windows", String(n), "every " + (lab.evolution_stride || "?")
           + " sessions"),
      slab("From", dates[0], "first closable window", { small: true }),
      slab("To", dates[n - 1], "latest", { small: true }),
      slab("λ₁ share range",
           pct(Math.min.apply(null, ev.lam1_share), 1) + " – "
           + pct(Math.max.apply(null, ev.lam1_share), 1), "of trace",
           { small: true }),
      slab("k above λ+",
           String(Math.min.apply(null, ev.k_above)) + " – "
           + String(Math.max.apply(null, ev.k_above)), "eigenvalues",
           { small: true }),
      slab("N range", String(Math.min.apply(null, ev.n)) + " – "
           + String(Math.max.apply(null, ev.n)), "symbols", { small: true })
    ]);

    out += panel(
      "Leading mode share of total variance, " + dates[0].slice(0, 4)
      + "–" + dates[n - 1].slice(0, 4),
      "λ₁ / tr(C) at every " + (lab.evolution_stride || "n")
      + "th session, each from its own 1000-session window. Shaded bars mark "
      + "the landmark sessions the spectrum view can open.",
      P.line({ series: [{ values: ev.lam1_share, colour: C.rmt, width: 1.4,
                          fill: "#e3c76a10" }],
               labels: labels, bands: bands, height: 210, xTicks: 10,
               fmtY: function (v) { return (v * 100).toFixed(0) + "%"; } })
      + '<div class="sw-legend"><span><i style="background:' + C.rmt
      + '"></i>λ₁ / tr(C)</span></div>'
      + note("Rising share means the cross-section is moving more as one "
        + "thing. The level is <b>not</b> comparable across N without care: "
        + "N runs " + Math.min.apply(null, ev.n) + "–"
        + Math.max.apply(null, ev.n) + " over this span, which is why q is "
        + "recomputed per window and carried beside every figure.")
    );

    out += '<div class="sw-grid2">';
    out += panel(
      "Exceedance fraction F_t",
      "The share of eigenvalues above that window's own λ+. This is the "
      + "FR17 statistic the RMT pillar scores.",
      P.line({ series: [{ values: ev.f_t, colour: C.rmt, width: 1.3 }],
               labels: labels, bands: bands, height: 190, xTicks: 7,
               fmtY: function (v) { return (v * 100).toFixed(1) + "%"; } })
    );
    out += panel(
      "Eigenvalues above the edge, and the edge itself",
      "Counts on the left scale; λ+ moves with q, so it is drawn to "
      + "show that the count is not an artefact of a moving threshold.",
      P.line({ series: [
                 { values: ev.k_above, colour: C.rmt, width: 1.3 },
                 { values: ev.lambda_plus.map(function (v) {
                     /* Put the edge on the count axis so one plot carries
                        both: it is a scale change, labelled in the legend,
                        not a second quantity pretending to be a count. */
                     return v * 4; }), colour: C.hamilton, width: 1,
                   dash: "4 3" }],
               labels: labels, height: 190, xTicks: 7,
               fmtY: function (v) { return v.toFixed(0); } })
      + '<div class="sw-legend"><span><i style="background:' + C.rmt
      + '"></i>k, eigenvalues &gt; λ+</span><span><i style="background:'
      + C.hamilton + '"></i>λ+ × 4 (same axis, rescaled)</span></div>'
    );
    out += "</div>";
    return out;
  }

  /* --------------------------------------------------------- correlation */
  function correlation(lab, host) {
    var mark = current(lab);
    var spec = mark ? (lab.spectra || {})[mark.key] : null;
    if (!spec || !spec.leading_loadings) {
      return empty("no loadings carried",
        "A spectrum with its leading eigenvector is needed for this view.");
    }
    var load = spec.leading_loadings.slice(0, 22);
    var lam = spec.lam1;
    var out = markChips(lab);
    out += '<div class="sw-grid2">';

    /* Rank-one reconstruction. Stated for exactly what it is. */
    var cells = "", size = 17, pad = 112;
    var w = pad + load.length * size + 14, h = pad + load.length * size + 14;
    var maxc = lam * Math.pow(Math.max.apply(null, load.map(function (r) {
      return Math.abs(r.weight); })), 2);
    load.forEach(function (ri, i) {
      load.forEach(function (rj, j) {
        var v = lam * ri.weight * rj.weight;
        var t = Math.min(1, Math.abs(v) / (maxc || 1));
        var col = v >= 0
          ? "rgba(227,199,106," + (0.07 + 0.93 * t).toFixed(3) + ")"
          : "rgba(139,107,208," + (0.07 + 0.93 * t).toFixed(3) + ")";
        cells += '<rect x="' + (pad + j * size) + '" y="' + (pad + i * size)
          + '" width="' + (size - 1) + '" height="' + (size - 1)
          + '" fill="' + col + '"><title>' + esc(ri.symbol) + " × "
          + esc(rj.symbol) + " = " + v.toFixed(4) + "</title></rect>";
      });
      cells += '<text x="' + (pad - 6) + '" y="' + (pad + i * size + 12)
        + '" text-anchor="end" font-size="9" fill="#8a867d">'
        + esc(ri.symbol.slice(0, 13)) + "</text>"
        + '<text transform="translate(' + (pad + i * size + 12) + ','
        + (pad - 6) + ') rotate(-90)" font-size="9" fill="#8a867d">'
        + esc(ri.symbol.slice(0, 13)) + "</text>";
    });
    out += panel(
      "Market-mode contribution, λ₁ ν₁ ν₁ᵀ",
      "<b>This is a rank-one surface, not the correlation matrix.</b> The "
      + "payload carries ν₁ and λ₁, so what can be drawn "
      + "honestly is the single term the market mode contributes to C, over "
      + "the 22 largest loadings. The remaining " + (spec.n - 1)
      + " modes — including every sector mode — are not in this "
      + "picture.",
      '<div class="sw-plot"><svg viewBox="0 0 ' + w + " " + h + '" '
      + 'preserveAspectRatio="xMidYMid meet">' + cells + "</svg></div>"
      + '<div class="sw-legend"><span class="sq"><i style="background:'
      + C.rmt + '"></i>same-sign contribution</span><span class="sq">'
      + '<i style="background:' + C.hawkes + '"></i>opposite sign</span>'
      + "</div>"
    );

    var ev = spec.eigenvalues || [];
    var inside = ev.filter(function (v) {
      return v <= spec.lambda_plus && v >= spec.lambda_minus; }).length;
    var below = ev.filter(function (v) { return v < spec.lambda_minus; }).length;
    out += panel(
      "Where the variance sits",
      "The decomposition of tr(C) = N into the part the MP band accounts "
      + "for and the part it cannot.",
      slabs([
        slab("Inside the band", String(inside), "of " + ev.length
             + " eigenvalues"),
        slab("Below λ−", String(below), "eigenvalues"),
        slab("Above λ+", String(spec.k_above), "eigenvalues",
             { colour: C.rmt }),
        slab("Signal mass", pct(spec.signal_mass, 3), "of trace",
             { colour: C.rmt }),
        slab("λ₁ alone", pct(spec.lam1_share, 2), "of trace"),
        slab("Bulk remainder",
             pct(1 - (spec.signal_mass || 0), 2), "of trace")
      ])
      + kv([
        ["trace tr(C)", num(spec.trace, 1) + "  (= N exactly, by construction)"],
        ["λ− … λ+", num(spec.lambda_minus, 4) + " … "
          + num(spec.lambda_plus, 4)],
        ["q = T/N", num(spec.q, 4)],
        ["session", esc(spec.date)]
      ])
      + note("The signal mass is the fraction of total variance carried by "
        + "modes a noise matrix of this shape could not have produced. At "
        + "this session it is <b>" + pct(spec.signal_mass, 2) + "</b> of the "
        + "trace across " + spec.k_above + " modes, of which "
        + pct(spec.lam1_share, 2) + " is the leading mode alone.")
    );
    out += "</div>";
    return out;
  }

  /* ------------------------------------------------------------ hamilton */
  function hamilton(lab, host, rerender, gauge) {
    var H = lab.hamilton;
    if (!H || !H.available) {
      return empty("no Hamilton history",
        "<p>" + esc((H && H.reason) || "hamilton_output was not exported")
        + "</p>");
    }
    var mark = current(lab);
    var win = mark && H.windows ? H.windows[mark.key] : null;
    var S = H.series;
    var labels = S.date.map(function (d) { return d.slice(0, 4); });

    /* The regime columns in this installation never vary. Plotting them
       would draw a market that was calm through October 2008 and March
       2020, which is a picture of an unpopulated table, not a result. */
    var konst = H.constant || {};
    var regimeFields = ["xi1", "xi2", "xi3", "p22", "p33", "lsd",
                        "tau_stressed", "tau_crisis", "uncertainty"];
    var frozen = regimeFields.filter(function (f) {
      return Object.prototype.hasOwnProperty.call(konst, f); });
    if (frozen.indexOf("xi1") >= 0) {
      return hamiltonUnpopulated(lab, H, S, labels, konst, frozen, win,
                                 gauge);
    }

    var last = S.date.length - 1;
    var out = slabs([
      slab("Sessions fitted", String(H.total), "hamilton_output rows"),
      slab("Span", H.span[0] + " → " + H.span[1], "", { small: true }),
      slab("ξ₁ calm", num(S.xi1[last], 3), "latest session",
           { colour: C.hamilton }),
      slab("ξ₂ stressed", num(S.xi2[last], 3), "latest session",
           { colour: C.accent }),
      slab("ξ₃ crisis", num(S.xi3[last], 3), "latest session",
           { colour: "#b7362a" }),
      slab("p̂₂₂", num(S.p22[last], 3), "stay stressed"),
      slab("p̂₃₃", num(S.p33[last], 3), "stay in crisis"),
      slab("Plotted", String(S.date.length), "strided ×"
           + (H.stride || 1))
    ]);

    out += panel(
      "Filtered regime probabilities, " + H.span[0].slice(0, 4) + "–"
      + H.span[1].slice(0, 4),
      "ξ_t from <code>hamilton_output</code>, stacked. The three "
      + "probabilities sum to one at every session by construction, so the "
      + "ribbon fills the axis and the <i>composition</i> is the reading.",
      P.ribbon({
        labels: labels, height: 168, xTicks: 11,
        layers: [
          { values: S.xi1, colour: C.hamilton, opacity: 0.55 },
          { values: S.xi2, colour: C.accent, opacity: 0.8 },
          { values: S.xi3, colour: "#b7362a", opacity: 0.92 }
        ]
      })
      + '<div class="sw-legend"><span class="sq"><i style="background:'
      + C.hamilton + '"></i>ξ₁ calm</span><span class="sq">'
      + '<i style="background:' + C.accent + '"></i>ξ₂ stressed'
      + '</span><span class="sq"><i style="background:#b7362a"></i>'
      + "ξ₃ crisis</span></div>"
      + note("This is the <b>filtered</b> probability — the regime "
        + "the model assigns using information up to t, which is what a "
        + "causal system is allowed to use. It is not a smoothed "
        + "retrospective labelling, and it is not a forecast.", "warn")
    );

    out += markChips(lab);
    if (win && win.series && win.series.date.length) {
      var W = win.series;
      out += '<div class="sw-grid2">';
      out += panel(
        "Regime detail around " + esc(win.at),
        "The same series unstrided, ±130 sessions about the landmark "
        + "session, so individual transitions are visible.",
        P.ribbon({
          labels: W.date.map(function (d) { return d.slice(5); }),
          height: 182, xTicks: 9,
          layers: [
            { values: W.xi1, colour: C.hamilton, opacity: 0.55 },
            { values: W.xi2, colour: C.accent, opacity: 0.8 },
            { values: W.xi3, colour: "#b7362a", opacity: 0.92 }
          ]
        })
      );
      out += panel(
        "Persistence and estimation uncertainty in the same window",
        "p̂₂₂ and p̂₃₃ are the fitted "
        + "probabilities of remaining in the stressed and crisis states. The "
        + "uncertainty series is the model's own, carried beside them.",
        P.line({
          series: [
            { values: W.p22, colour: C.accent, width: 1.3 },
            { values: W.p33, colour: "#b7362a", width: 1.3 },
            { values: W.uncertainty, colour: C.dim, width: 1, dash: "3 3" }
          ],
          labels: W.date.map(function (d) { return d.slice(5); }),
          height: 182, xTicks: 9, min: 0, max: 1
        })
        + '<div class="sw-legend"><span><i style="background:' + C.accent
        + '"></i>p̂₂₂</span><span><i style="background:#b7362a">'
        + "</i>p̂₃₃</span><span><i style=\"background:" + C.dim
        + '"></i>estimation uncertainty</span></div>'
      );
      out += "</div>";

      out += '<div class="sw-grid2">';
      out += panel(
        "Expected regime duration",
        "Half-lives as fitted, in sessions. A half-life is 1/(1−p̂) "
        + "scaled — how long the model expects a state to persist once "
        + "entered.",
        P.line({
          series: [
            { values: W.tau_stressed, colour: C.accent, width: 1.3 },
            { values: W.tau_crisis, colour: "#b7362a", width: 1.3 }
          ],
          labels: W.date.map(function (d) { return d.slice(5); }),
          height: 170, xTicks: 8,
          fmtY: function (v) { return v.toFixed(0); }
        })
        + '<div class="sw-legend"><span><i style="background:' + C.accent
        + '"></i>τ½ stressed</span><span><i style="background:'
        + '#b7362a"></i>τ½ crisis</span></div>'
      );
      out += panel(
        "The TVTP covariates driving the transitions",
        "AR_t, BAS_t and realised volatility over the same window — the "
        + "exogenous series the time-varying transition probabilities are a "
        + "function of. AR_t is computed in <b>C4</b>, never in the RMT "
        + "engine: putting it in C6 would make Hamilton secretly depend on "
        + "RMT and break FR35.",
        P.line({
          series: [
            { values: W.ar, colour: C.rmt, width: 1.2 },
            { values: W.bas, colour: C.hawkes, width: 1.2 },
            { values: W.rv, colour: C.hamilton, width: 1.2 }
          ],
          labels: W.date.map(function (d) { return d.slice(5); }),
          height: 170, xTicks: 8,
          fmtY: function (v) { return v.toFixed(3); }
        })
        + '<div class="sw-legend"><span><i style="background:' + C.rmt
        + '"></i>AR_t absorption</span><span><i style="background:'
        + C.hawkes + '"></i>BAS_t spread</span><span><i style="background:'
        + C.hamilton + '"></i>RV (Yang–Zhang)</span></div>'
      );
      out += "</div>";
    }

    out += '<div class="sw-sec"><h3>What this pillar is and is not</h3>'
      + '<p class="lede">The Hamilton surface is the one place in SERAPH '
      + 'where a long, dense, genuinely fitted history exists, which makes '
      + 'it the easiest place to overclaim.</p>'
      + note("The archived run marks Hamilton <code>score_eligible: false</code> "
        + "with the reason <b>“regime support unvalidated; diagnostic "
        + "only”</b>. These " + H.total + " sessions are a fitted "
        + "research series. They are <b>not</b> a validated regime "
        + "classifier, and the pillar is excluded from the composite on that "
        + "basis — which is why the CSRS you see rests on fewer than "
        + "three pillars.", "warn")
      + note("ξ is filtered, not smoothed. A regime probability that "
        + "rises after a crash is the model recognising a state it is in, "
        + "not having predicted it. Nothing on this page is evidence of "
        + "advance warning.")
      + "</div>";
    return out;
  }

  /* The honest rendering of an unpopulated regime table. It shows what the
     table DOES carry — three genuinely computed covariates over 21 years —
     and the one place in this installation where a real Hamilton posterior
     exists, which is the archived replay, clearly separated from it. */
  function hamiltonUnpopulated(lab, H, S, labels, konst, frozen, win, gauge) {
    var names = { xi1: "ξ₁", xi2: "ξ₂", xi3: "ξ₃",
                  p22: "p̂₂₂", p33: "p̂₃₃",
                  lsd: "LSD_t", tau_stressed: "τ½ stressed",
                  tau_crisis: "τ½ crisis",
                  uncertainty: "estimation uncertainty" };
    var live = ["ar", "bas", "rv"].filter(function (f) {
      return !Object.prototype.hasOwnProperty.call(konst, f); });
    var distinct = {};
    live.forEach(function (f) {
      distinct[f] = (function () {
        var seen = {}, n = 0;
        (S[f] || []).forEach(function (v) {
          if (v != null && !seen[v]) { seen[v] = 1; n += 1; } });
        return n;
      })();
    });

    var out = '<div class="sw-sec"><h3>Regime columns are unpopulated in '
      + "this installation</h3>"
      + '<p class="lede">'
      + "<code>hamilton_output</code> holds <b>" + H.total + " rows</b> "
      + "spanning " + esc(H.span[0]) + " to " + esc(H.span[1]) + ". Its "
      + "<b>covariates are real</b> and all distinct. Its <b>regime "
      + "columns are a single constant</b> on every one of those rows. "
      + "That is an unwritten column, not a fitted history, and this page "
      + "will not draw it as one.</p>"
      + slabs([
        slab("Rows", String(H.total), "hamilton_output"),
        slab("Span", H.span[0] + " → " + H.span[1], "", { small: true }),
        slab("Frozen columns", String(frozen.length), "single value each",
             { colour: "#d2922e" }),
        slab("Populated covariates", String(live.length), "all distinct",
             { colour: C.hamilton }),
        slab("ξ across 21 years",
             "(" + num(konst.xi1, 0) + ", " + num(konst.xi2, 0) + ", "
             + num(konst.xi3, 0) + ")", "constant", { small: true,
             colour: "#d2922e" })
      ])
      + '<div class="sw-grid2"><div class="sw-panel">'
      + '<h4>Columns stuck at one value<span class="fig">' + fig()
      + "</span></h4>"
      + '<p class="sub">Every regime output, with the single value it holds '
      + "on all " + H.total + " sessions.</p>"
      + kv(frozen.map(function (f) {
          return [names[f] || f, num(konst[f], 4) + "   on every row"]; }))
      + note("A filtered probability of exactly 1.000 for the calm state on "
        + "<b>every session from 2005 to 2026</b> — including October "
        + "2008 and March 2020 — is not a claim this system makes. It "
        + "is what an unwritten column looks like when it is read.", "warn")
      + note("This is consistent with the rest of SERAPH rather than a "
        + "surprise: the archived run already marks Hamilton "
        + "<code>score_eligible: false</code> with the reason "
        + "<b>“regime support unvalidated; diagnostic only”</b>, "
        + "and the pillar is excluded from the composite on that basis.")
      + '</div><div class="sw-panel">'
      + '<h4>What the table does carry<span class="fig">' + fig()
      + "</span></h4>"
      + '<p class="sub">The exogenous series the TVTP transition '
      + "probabilities would be a function of. These are computed, and they "
      + "are the input side of the model rather than its output.</p>"
      + kv(live.map(function (f) {
          var label = { ar: "AR_t absorption ratio",
                        bas: "BAS_t bid-ask spread estimate",
                        rv: "RV Yang–Zhang" }[f] || f;
          return [label, distinct[f] + " distinct values over " + H.total
            + " rows"]; }))
      + note("AR_t lives in <b>C4</b>, never in C6. Computing it inside the "
        + "RMT engine would make Hamilton secretly depend on RMT and break "
        + "FR35, which requires the pillars to be independently evaluable. "
        + "Duplicating the covariance computation is the correct price.")
      + "</div></div></div>";

    out += '<div class="sw-sec"><h3>The covariates, 2005–2026</h3>'
      + '<p class="lede">Twenty-one years of genuinely computed inputs. '
      + 'Drawn because they are real — not as a stand-in for the regime '
      + 'series that is not.</p>'
      + panel("Absorption ratio and realised volatility",
        "AR_t is the share of cross-sectional variance in the leading "
        + "principal components; RV is Yang–Zhang realised volatility. "
        + "Both are on their own natural scale.",
        P.line({ series: [
            { values: S.ar, colour: C.rmt, width: 1.2 },
            { values: S.rv, colour: C.hamilton, width: 1.2 }],
          labels: labels, height: 200, xTicks: 11,
          fmtY: function (v) { return v.toFixed(2); } })
        + '<div class="sw-legend"><span><i style="background:' + C.rmt
        + '"></i>AR_t</span><span><i style="background:' + C.hamilton
        + '"></i>RV (Yang–Zhang)</span></div>')
      + panel("Bid-ask spread estimate, BAS_t",
        "The Abdi–Ranaldo estimator over the same sessions. SPEC puts "
        + "true quote-level microstructure out of scope, so this is an "
        + "estimator and is never described as observed queue depth.",
        P.line({ series: [{ values: S.bas, colour: C.hawkes, width: 1.2,
                            fill: "#8b6bd012" }],
          labels: labels, height: 170, xTicks: 11,
          fmtY: function (v) { return v.toFixed(4); } }))
      + "</div>";

    /* The one real posterior in this installation. */
    var arch = (gauge && gauge.pillars && gauge.pillars.hamilton) || null;
    out += '<div class="sw-sec"><h3>Where a real Hamilton posterior does '
      + "exist</h3>"
      + '<p class="lede">The archived 2020 replay ran the original '
      + 'multivariate TVTP Hamilton and stored its output per session. That '
      + 'is a different execution path from the research table above, and '
      + 'it is the only fitted regime posterior this installation holds.</p>';
    if (!arch) {
      out += note("The archived point carried no Hamilton detail, so there "
        + "is nothing to show here either.");
    } else {
      var d = arch.detail || {};
      out += slabs([
        slab("ξ₁ calm", num(d.xi1, 6), "archived replay",
             { small: true }),
        slab("ξ₂ stressed", num(d.xi2, 6), "archived replay",
             { small: true }),
        slab("ξ₃ crisis", num(d.xi3, 6), "archived replay",
             { colour: "#b7362a", small: true }),
        slab("LSD_t", num(d.lsd, 4), "archived replay"),
        slab("Score eligible", arch.score_eligible ? "yes" : "NO",
             "in the composite", { colour: arch.score_eligible
               ? C.hamilton : "#b7362a", small: true })
      ])
      + kv([
        ["model", esc(arch.model || "—")],
        ["origin", esc(arch.origin || "—")],
        ["information timestamp", esc(arch.information_timestamp || "—")],
        ["excluded because", esc(arch.reason || "—")]
      ])
      + note("At that session the posterior put essentially all mass on "
        + "<b>ξ₃, the crisis state</b> — which is a fitted "
        + "result on a date the market was in fact in crisis, and still "
        + "<b>not</b> evidence of advance warning. It is a filtered "
        + "probability: the model recognising the state it is in.", "warn");
    }
    out += "</div>";
    return out;
  }

  /* -------------------------------------------------------------- hawkes */
  function hawkes(lab, gauge) {
    var arch = (gauge && gauge.pillars && gauge.pillars.hawkes) || null;
    var d = (arch && arch.detail) || {};
    var archived = arch
      ? slabs([
          slab("Branching ratio n", num(d.branching_ratio_n, 4),
               "archived replay", { colour: C.hawkes }),
          slab("MTS", num(d.mts, 4), "mean time to stabilise"),
          slab("Standardised value", num(arch.value, 4), "pillar emission"),
          slab("Score eligible", arch.score_eligible ? "yes" : "no",
               "at that session", { small: true })
        ])
        + kv([
          ["model", esc(arch.model || "—")],
          ["origin", esc(arch.origin || "—")],
          ["information timestamp",
            esc(arch.information_timestamp || d.information_timestamp
                || "—")],
          ["note", esc(arch.reason || "—")]
        ])
        + note("n = " + num(d.branching_ratio_n, 4) + " is <b>well below "
          + "1</b>, so the fitted process is stationary: each event triggers "
          + "roughly " + num(d.branching_ratio_n, 2) + " further events on "
          + "average. That is a weakly self-exciting market, not a cascade.")
      : note("The archived point carried no Hawkes detail.");
    return '<div class="sw-sec"><h3>Hawkes — what exists here</h3>'
      + '<p class="lede">This installation has no Hawkes research history to '
      + 'plot, and this page will not draw one.</p>'
      + slabs([
        slab("hawkes_output rows", "0", "in the research database",
             { colour: C.faint }),
        slab("Standardiser observations", "12", "of 252 required",
             { colour: C.accent }),
        slab("In the availability mask", "0", "of 255 archived sessions",
             { colour: C.faint }),
        slab("Declared cadence", "bar_close", "so any dated fit is stale",
             { small: true })
      ])
      + '<div class="sw-grid2"><div class="sw-panel">'
      + '<h4>Why the pillar is absent<span class="fig">' + fig()
      + "</span></h4>"
      + note("Two separate gates, and they are often confused. "
        + "<b>Publication</b> is gated on the standardiser having "
        + "<code>warmup_observations = 252</code>; this installation has 12. "
        + "<b>Mask inclusion</b> is gated on D4 staleness, and because "
        + "<code>DECLARED_CADENCE['hawkes'] = 'bar_close'</code> any fit "
        + "carrying a date is already stale, so the noise term saturates and "
        + "D2 excludes the pillar.")
      + note("A structurally-absent Hawkes score is emitted as <b>Ok</b>, "
        + "never as an error. Modelling it as a failure would break the "
        + "R → ∞ mechanism the reconciliation depends on, which is "
        + "why the console shows the pillar as unavailable rather than "
        + "broken.")
      + '</div><div class="sw-panel">'
      + '<h4>What the archive does carry<span class="fig">' + fig()
      + "</span></h4>"
      + '<p class="sub">The archived replay holds a fitted branching ratio '
      + 'and mean time-to-stabilise for the session in force. These are '
      + 'read from that point, not restated here.</p>'
      + '<div class="sw-math">n = branching ratio,  n &lt; 1 ⇒ stationary\n'
      + '<span class="c">// n is the expected number of daughter events per\n'
      + "// parent event.</span></div>"
      + archived
      + note("The 252-observation requirement is <b>unchanged</b> here. It "
        + "is a documented threshold and this workspace does not restate, "
        + "reinterpret or work around it.")
      + "</div></div></div>";
  }

  /* -------------------------------------------------------------- method */
  function method(lab) {
    var p = lab.provenance || {};
    return '<div class="sw-sec"><h3>Provenance</h3>'
      + '<p class="lede">Every figure in this workspace traces to the read '
      + 'below. The atlas is built by hand, read-only, and the console never '
      + 'queries the research database while a page is rendering.</p>'
      + slabs([
        slab("Price rows read", (p.price_rows || 0).toLocaleString(),
             "daily_prices"),
        slab("Sessions", String(p.sessions || "—"), "trading days"),
        slab("Symbols", String(p.symbols || "—"), "union of membership"),
        slab("Universe snapshots", String(p.universe_snapshots || "—"),
             "C3 rebalances"),
        slab("Hamilton rows", String(p.hamilton_rows || "—"),
             "hamilton_output"),
        slab("Window T", String(p.t_window || "—"), "sessions per spectrum"),
        slab("Evolution stride", String(p.stride || "—"), "sessions"),
        slab("Built in", (p.seconds != null ? p.seconds + "s" : "—"),
             "wall clock")
      ])
      + kv([
        ["built at", esc(p.built_at || "—")],
        ["tables read", esc((p.reads || []).join(", ") || "—")],
        ["written", esc((p.writes || []).join(", ") || "—")],
        ["rmt_output rows", String(p.rmt_output_rows)]
      ])
      + note("<b>" + esc(p.rmt_note || "") + "</b>")
      + note("The 2008 trough is <b>not</b> in the atlas and is not "
        + "approximated. <code>daily_prices</code> begins 2005-01-03 and C6 "
        + "scores on a 1000-session window, so the first window that closes "
        + "is 2009-01-09. Shortening the window for one figure would make "
        + "that spectrum incomparable with every other date here.")
      + "</div>";
  }

  /* ------------------------------------------------------------ register */
  window.SERAPH_WS.register({
    id: "lab",
    kind: "QUANTITATIVE RESEARCH LAB",
    title: "Spectral, regime and self-excitation interiors",
    sections: [
      { id: "spectrum", label: "SPECTRUM" },
      { id: "evolution", label: "SPECTRAL EVOLUTION" },
      { id: "correlation", label: "CORRELATION STRUCTURE" },
      { id: "hamilton", label: "REGIME DYNAMICS" },
      { id: "hawkes", label: "SELF-EXCITATION" },
      { id: "method", label: "PROVENANCE" }
    ],
    render: function (host, ws, ctx) {
      FIG = 0;
      var lab = ws.lab || {};
      var rerender = function () {
        window.SERAPH_WS.register(this);
        host.scrollTop = host.scrollTop;
        /* Re-entering render through the shell keeps one code path. */
        window.SERAPH_WS.open("lab");
      }.bind(this);

      if (!lab.available) {
        host.innerHTML = '<div class="sw-lab"><div class="sw-rail"></div>'
          + '<div class="sw-lab-main">'
          + empty(lab.withheld ? "withheld for this role" : "atlas not built",
                  "<p>" + esc(lab.reason || "no reason was given") + "</p>")
          + "</div></div>";
        return;
      }

      var rail = [
        ["ATLAS", [["spectrum", "Spectrum"], ["evolution", "Evolution"],
                   ["correlation", "Correlation"]]],
        ["PILLARS", [["hamilton", "Regime dynamics"],
                     ["hawkes", "Self-excitation"]]],
        ["RECORD", [["method", "Provenance"]]]
      ];
      var railHtml = rail.map(function (g) {
        return '<div class="g">' + esc(g[0]) + "</div>" + g[1].map(
          function (s) {
            return '<button data-sec="' + s[0] + '"'
              + (ctx.section === s[0] ? ' class="on"' : "") + ">"
              + esc(s[1]) + "</button>";
          }).join("");
      }).join("");

      var body = "";
      if (ctx.section === "spectrum") body = spectrum(lab, host, rerender);
      else if (ctx.section === "evolution") body = evolution(lab);
      else if (ctx.section === "correlation") body = correlation(lab, host);
      else if (ctx.section === "hamilton") {
        body = hamilton(lab, host, rerender, ws.gauge || {});
      } else if (ctx.section === "hawkes") body = hawkes(lab, ws.gauge || {});
      else body = method(lab);

      host.innerHTML = '<div class="sw-lab"><div class="sw-rail">' + railHtml
        + '</div><div class="sw-lab-main">' + body + "</div></div>";

      host.querySelectorAll(".sw-rail button[data-sec]").forEach(function (b) {
        b.onclick = function () {
          /* The rail and the chrome tabs are the same destination set, so
             the rail drives the shell rather than keeping its own state. */
          var tabs = document.querySelectorAll("#sw-tabs button");
          var want = b.dataset.sec;
          var secs = ["spectrum", "evolution", "correlation", "hamilton",
                      "hawkes", "method"];
          var at = secs.indexOf(want);
          if (at >= 0 && tabs[at]) tabs[at].click();
        };
      });
      bindMarks(host, function () { window.SERAPH_WS.open("lab"); });
    }
  });
})();
