/* C12 — SERAPH Intelligence Feed and Intelligence Graph (FR39-FR42).
   ======================================================================
   An event-investigation environment over flow F2, not a scrolling list.

   The honesty rules this file is built around
   ------------------------------------------
   * **Clusters are the acquisition layer's syndication groups.** They come
     from `seraph.news.model.syndication_key` with `syndication_rebuilds`
     taking precedence. Nothing here is a semantic similarity model and the
     surface never calls it one.
   * **Entity links are string matches**, and every one of them carries the
     basis "registry name match in headline". 58 curated entities against
     19,840 headlines.
   * **Lifecycle states are facts about the record**, not judgements about
     the world: how many independent sources filed, whether filing spanned
     days, whether a later observation superseded an earlier state of the
     same document.
   * **Display rights are already enforced in the adapter.** A body that
     arrives `null` with `body_withheld` set is a source that permits
     fetching and processing but not display; the panel says so and links to
     the original instead.
   * **No numeric systemic-impact score exists** and none is invented. The
     assessment panel reports observable evidence and stops.
   * **The market bridge is structural, never causal.** An entity's NSE
     symbol is checked against the leading eigenvector's largest loadings.
     That is a statement about where variance sits, not about the event
     having moved anything, and the panel says it in those words.
   ====================================================================== */
(function () {
  "use strict";
  if (!window.SERAPH_WS) return;

  var U = window.SERAPH_WS.u, P = window.SERAPH_WS.plot;
  var esc = U.esc, num = U.num, slab = U.slab, slabs = U.slabs, kv = U.kv;
  var note = U.note, empty = U.empty;

  var C = { accent: "#c9a63a", sel: "#f0e0a8", txt: "#cfcdc8", dim: "#8a867d",
            faint: "#4d4b46", news: "#a8705e", ent: "#6e9b8e",
            src: "#8b6bd0", place: "#d2922e", sector: "#b08a52" };

  var F = { kind: null, life: null, rank: null, q: "", sel: null };
  var GRAPH = { sel: null, stack: [], hide: {}, sim: null, q: "" };

  /* ----------------------------------------------------------- filtering */
  function visible(feed) {
    var rows = feed.clusters || [];
    var q = F.q.trim().toLowerCase();
    return rows.filter(function (c) {
      if (F.kind && (c.kinds || []).indexOf(F.kind) < 0) return false;
      if (F.life && c.lifecycle.state !== F.life) return false;
      if (F.rank && c.rank !== F.rank) return false;
      if (q) {
        var hay = (c.headline + " " + (c.items || []).map(function (i) {
          return i.title + " " + i.provider; }).join(" ")).toLowerCase();
        if (hay.indexOf(q) < 0) return false;
      }
      return true;
    });
  }

  function counts(rows, key) {
    var out = {};
    rows.forEach(function (c) {
      var vals = key === "kinds" ? (c.kinds || [])
        : key === "life" ? [c.lifecycle.state] : [c.rank];
      vals.forEach(function (v) { out[v] = (out[v] || 0) + 1; });
    });
    return out;
  }

  function filters(feed) {
    var all = feed.clusters || [];
    var kinds = counts(all, "kinds"), lives = counts(all, "life");
    var ranks = counts(all, "rank");
    function group(title, field, map, labels) {
      return '<div class="g">' + esc(title) + "</div>"
        + Object.keys(map).sort(function (a, b) { return map[b] - map[a]; })
          .map(function (k) {
            return '<label><input type="radio" name="f-' + field
              + '" data-field="' + field + '" data-val="' + esc(k) + '"'
              + (F[field] === k ? " checked" : "") + ">"
              + esc((labels && labels[k]) || k.replace(/_/g, " "))
              + '<span class="n">' + map[k] + "</span></label>";
          }).join("")
        + '<label><input type="radio" name="f-' + field + '" data-field="'
        + field + '" data-val=""' + (F[field] ? "" : " checked")
        + '>any<span class="n">' + all.length + "</span></label>";
    }
    return '<div class="sw-filters">'
      + '<div class="g">Search headlines</div>'
      + '<input class="sw-search" id="sw-q" placeholder="e.g. auction, '
      + 'tariff, bank" value="' + esc(F.q) + '">'
      + group("Source class", "kind", kinds)
      + group("Record state", "life", lives, {
          developing: "developing",
          corroborated: "corroborated",
          "single-source": "single source",
          revised: "document revised", retracted: "retracted" })
      + group("Surfaced by", "rank", ranks, {
          corroborated: "independent sources", volume: "filing volume",
          recent: "recency" })
      + note("Clusters are ranked three ways and all three are carried, "
        + "because ranking by corroboration alone filled the feed with one "
        + "source class. " + (feed.totals || {}).clusters
        + " groups exist in the store; "
        + (feed.clusters || []).length + " are carried here.")
      + "</div>";
  }

  /* ------------------------------------------------------------- clusters */
  /* Evidence quality, derived from the record rather than scored. How
     many independent sources filed is a fact; "high confidence" would be
     an estimate, and nothing here estimates one. */
  function evidenceGrade(c, srcIndex) {
    var reviewed = (c.items || []).filter(function (it) {
      return (srcIndex[it.source_id] || {}).rights_reviewed; }).length;
    if (c.independent_sources >= 3) {
      return { label: "Corroborated", tone: "ok",
               why: c.independent_sources + " independent sources filed" };
    }
    if (c.independent_sources === 2) {
      return { label: "Two sources", tone: "",
               why: "two independent sources filed" };
    }
    return { label: "Single source", tone: "warn",
             why: reviewed ? "one source, rights reviewed"
                           : "one source has filed so far" };
  }

  /* A card answers five questions in a fixed order: what happened, how
     well evidenced it is, when, who filed it, and what it concerns. */
  function clusterList(rows, feed) {
    if (!rows.length) {
      return '<div class="sw-clusters">' + empty("nothing matches",
        "<p>No cluster matches these filters.</p>") + "</div>";
    }
    var srcIndex = {};
    ((feed || {}).sources || []).forEach(function (s) {
      srcIndex[s.source_id] = s; });
    return '<div class="sw-clusters" id="sw-cl">' + rows.map(function (c) {
      var grade = evidenceGrade(c, srcIndex);
      var providers = [];
      (c.items || []).forEach(function (it) {
        if (providers.indexOf(it.provider) < 0) providers.push(it.provider);
      });
      var tags = (c.entities || []).slice(0, 2).map(function (e) {
        return '<span class="cl-tag cl-tag--ent">' + esc(e.name)
          + "</span>"; });
      (c.topics || []).slice(0, 2).forEach(function (t) {
        tags.push('<span class="cl-tag">' + esc(String(t).replace(/_/g, " "))
          + "</span>");
      });
      return '<div class="sw-cl' + (F.sel === c.cluster_id ? " on" : "")
        + '" data-cl="' + esc(c.cluster_id) + '">'
        + '<p class="t">' + esc(c.headline) + "</p>"
        + '<div class="cl-meta">'
        + '<span class="cl-ev cl-ev--' + grade.tone + '" title="'
        + esc(grade.why) + '">' + esc(grade.label) + "</span>"
        + '<span class="cl-when">' + esc(U.day(c.last_seen_at)) + "</span>"
        + "</div>"
        + '<div class="cl-who">' + esc(providers.slice(0, 2).join(", "))
        + (providers.length > 2 ? " and " + (providers.length - 2) + " more"
                                : "")
        + "</div>"
        + (tags.length ? '<div class="cl-tags">' + tags.join("") + "</div>"
                       : "")
        + "</div>";
    }).join("") + "</div>";
  }

  /* --------------------------------------------------------------- detail */
  function assessment(c, feed, lab) {
    var srcIndex = {};
    (feed.sources || []).forEach(function (s) { srcIndex[s.source_id] = s; });
    var reviewed = 0, displayable = 0, providers = {};
    (c.items || []).forEach(function (it) {
      var s = srcIndex[it.source_id] || {};
      providers[it.source_id] = s;
      if (s.rights_reviewed) reviewed += 1;
      if (s.display_permitted) displayable += 1;
    });
    var topics = c.topics || [];
    var out = '<div class="sw-panel"><h4>Assessment</h4>'
      + '<p class="sub">Observed facts, the classification they support, '
      + "and nothing beyond it. There is no numeric systemic-impact score "
      + "in SERAPH and none is shown.</p>"
      + slabs([
        slab("Independent sources", String(c.independent_sources), "filed"),
        slab("Total filings", String(c.stories), "in this group"),
        slab("Record state", esc(c.lifecycle.state), "observable"),
        slab("Rights reviewed", reviewed + " / " + (c.items || []).length,
             "of carried sources"),
        slab("Body displayable", displayable + " / " + (c.items || []).length,
             "by licence"),
        slab("First filed", esc(U.day(c.first_seen_at)), "acquired"),
        slab("Last filed", esc(U.day(c.last_seen_at)), "acquired"),
        slab("Jurisdictions", String((c.places || []).length), "registered")
      ])
      + kv([
        ["basis for state", esc(c.lifecycle.basis)],
        ["source classes", esc((c.kinds || []).join(", ") || "—")],
        ["declared topic coverage", esc(topics.join(", ") || "—")],
        ["surfaced by", esc(c.rank || "—")],
        ["cluster key", esc(String(c.cluster_id).slice(0, 44))]
      ])
      + note("<b>Classification is the source registry's own.</b> The topic "
        + "list above is what each publisher's registration declares it "
        + "covers — it is not a classifier reading this headline.")
      + "</div>";

    /* The market bridge: structural, explicitly not causal. */
    var ents = c.entities || [];
    var symbols = ents.filter(function (e) { return e.symbol; });
    var spec = null, markKey = null;
    try {
      var keys = Object.keys((lab && lab.spectra) || {});
      markKey = keys.indexOf("latest") >= 0 ? "latest" : keys[keys.length - 1];
      spec = markKey ? lab.spectra[markKey] : null;
    } catch (e) { spec = null; }
    var loadIndex = {};
    if (spec) {
      (spec.leading_loadings || []).forEach(function (r, i) {
        loadIndex[r.symbol] = { rank: i + 1, weight: r.weight,
                                sector: r.sector };
      });
    }
    out += '<div class="sw-panel"><h4>Entities, and the market structure '
      + "they sit in</h4>"
      + '<p class="sub">Registry entities found in these headlines, then '
      + "whether their NSE symbol is among the largest loadings of the "
      + "leading eigenvector at " + esc(spec ? spec.date : "the latest window")
      + ".</p>";
    if (!ents.length) {
      out += note("No registry entity appears in the carried headlines of "
        + "this cluster. The registry is 58 curated entities, so this is "
        + "common and is not a failure.");
    } else {
      out += '<div class="sw-ledger">' + ents.map(function (e) {
        var hit = e.symbol ? loadIndex[e.symbol] : null;
        return '<div class="r" style="cursor:default"><b>' + esc(e.name)
          + '</b><span class="n">' + esc(e.symbol || "no symbol")
          + "</span>"
          + '<span class="s">' + esc(e.kind) + " · matched on “"
          + esc(e.matched) + "” · " + esc(e.basis)
          + (hit ? " · ν₁ rank #" + hit.rank + ", weight "
              + hit.weight.toFixed(4) : "")
          + "</span></div>";
      }).join("") + "</div>";
      if (symbols.length) {
        var inMode = symbols.filter(function (e) {
          return loadIndex[e.symbol]; });
        out += note(inMode.length
          ? "<b>" + inMode.length + " of " + symbols.length
            + " symbols</b> appear in the top loadings of the market mode. "
            + "That says those names carry a measurable share of "
            + "cross-sectional variance at that session. It does <b>not</b> "
            + "say this event moved them, and the two timestamps are not "
            + "evidence of a link."
          : "None of these symbols is among the 25 largest ν₁ "
            + "loadings at that session.");
      }
      out += note("A temporal coincidence between a filing time and a "
        + "market measurement is <b>not</b> causation, and SERAPH does not "
        + "estimate one. News is flow F2 and never enters a pillar score.",
        "warn");
    }
    out += "</div>";
    return out;
  }

  function articles(c, feed) {
    var srcIndex = {};
    (feed.sources || []).forEach(function (s) { srcIndex[s.source_id] = s; });
    return '<div class="sw-panel" style="padding:0"><h4 style="padding:14px '
      + '16px 8px">Filings · ' + c.carried + " carried of " + c.stories
      + "</h4>"
      + (c.items || []).map(function (it) {
          var s = srcIndex[it.source_id] || {};
          var pubDiff = "";
          if (it.published_at && it.first_seen_at) {
            var d = (new Date(it.first_seen_at) - new Date(it.published_at))
              / 60000;
            if (isFinite(d)) {
              pubDiff = "seen " + (d >= 0 ? "+" : "") + Math.round(d)
                + " min after publication";
            }
          }
          return '<div class="sw-art"><p class="h">' + esc(it.title) + "</p>"
            + '<div class="m"><span>' + esc(it.provider) + "</span>"
            + "<span>" + esc(s.kind || "unknown") + "</span>"
            + "<span>published " + esc(it.published_at || "not stated")
            + "</span>"
            + "<span>first seen " + esc(it.first_seen_at) + "</span>"
            + (pubDiff ? "<span>" + esc(pubDiff) + "</span>" : "")
            + (it.scheduled ? "<span>publication scheduled ahead</span>" : "")
            + (it.corrects ? "<span>supersedes " + esc(String(it.corrects)
                .slice(0, 18)) + "</span>" : "")
            + "<span>" + esc(it.language) + "</span></div>"
            + (it.body ? '<p class="b">' + esc(it.body)
                + (it.body_truncated ? "…" : "") + "</p>" : "")
            + (it.body_withheld
                ? '<div class="wh">BODY WITHHELD — '
                  + esc(s.provider || it.source_id) + " permits fetching and "
                  + "processing but not display. Headline, link, timestamps "
                  + "and hash only.</div>"
                : "")
            + '<div class="m" style="margin-top:6px"><a href="'
            + esc(it.url) + '" target="_blank" rel="noopener">open the '
            + "original ↗</a></div></div>";
        }).join("") + "</div>";
  }

  function timelineOf(c) {
    var items = (c.items || []).slice().sort(function (a, b) {
      return String(a.first_seen_at).localeCompare(String(b.first_seen_at)); });
    if (items.length < 2) return "";
    var t0 = new Date(items[0].first_seen_at).getTime();
    var t1 = new Date(items[items.length - 1].first_seen_at).getTime();
    var span = Math.max(1, t1 - t0);
    return '<div class="sw-panel"><h4>Filing sequence</h4>'
      + '<p class="sub">Acquisition order within this group. Publication '
      + "time and first-seen time are different facts and both are "
      + "carried.</p>"
      + '<div class="sw-plot" style="padding:14px 16px">'
      + items.map(function (it, i) {
          var at = (new Date(it.first_seen_at).getTime() - t0) / span * 100;
          return '<div style="margin:0 0 9px"><div style="font:10px '
            + "var(--sw-mono);color:#8a867d;letter-spacing:.05em\">"
            + esc(it.provider) + " · " + esc(it.first_seen_at)
            + '</div><div style="height:5px;background:#121213;'
            + 'position:relative;margin-top:4px"><i style="position:absolute;'
            + "left:" + at.toFixed(1) + "%;top:-2px;width:9px;height:9px;"
            + 'border-radius:50%;background:' + C.news + ';transform:'
            + 'translateX(-50%)"></i></div></div>';
        }).join("")
      + "</div>"
      + kv([["span", Math.round(span / 60000) + " minutes from first to last "
             + "filing"]])
      + "</div>";
  }

  function detail(feed, lab) {
    var rows = visible(feed);
    var c = rows.filter(function (r) { return r.cluster_id === F.sel; })[0]
      || rows[0];
    if (!c) {
      return '<div class="sw-detail">' + empty("no cluster selected",
        "<p>Pick an event on the left.</p>") + "</div>";
    }
    F.sel = c.cluster_id;
    return '<div class="sw-detail">'
      + '<div class="sw-panel"><h4>' + esc(c.lifecycle.state) + " · "
      + c.independent_sources + " independent source"
      + (c.independent_sources === 1 ? "" : "s") + "</h4>"
      + '<p class="sub" style="font-size:13px;color:var(--sw-txt);'
      + 'line-height:1.5">' + esc(c.headline) + "</p></div>"
      + assessment(c, feed, lab) + timelineOf(c) + articles(c, feed) + "</div>";
  }

  /* ------------------------------------------------------------- entities */
  function entities(feed, lab) {
    var E = feed.entities || {};
    if (!E.available) {
      return empty("no entity index",
        "<p>" + esc(E.reason || "the registry was unavailable") + "</p>");
    }
    var spec = null;
    try {
      var keys = Object.keys((lab && lab.spectra) || {});
      spec = keys.length ? lab.spectra[keys.indexOf("latest") >= 0 ? "latest"
        : keys[keys.length - 1]] : null;
    } catch (e) { spec = null; }
    var loadIndex = {};
    if (spec) {
      (spec.leading_loadings || []).forEach(function (r, i) {
        loadIndex[r.symbol] = i + 1; });
    }
    var withSym = E.rows.filter(function (r) { return r.symbol; }).length;
    var out = slabs([
      slab("Registry size", String(E.registry_size), "curated entities"),
      slab("Matched", String(E.matched), "appear in a headline",
           { colour: C.ent }),
      slab("Headlines scanned", E.scanned.toLocaleString(), "all stories"),
      slab("With an NSE symbol", String(withSym), "of " + E.matched),
      slab("Total mentions",
           E.rows.reduce(function (a, r) { return a + r.mentions; }, 0)
             .toLocaleString(), "name occurrences")
    ]);
    out += note("<b>" + esc(E.basis) + ".</b> A curated 58-entity registry "
      + "matched against " + E.scanned.toLocaleString() + " headlines. It "
      + "finds a named institution; it does not resolve references, "
      + "disambiguate homonyms, or read the sentence.");
    out += '<div class="sw-grid2">';
    out += '<div class="sw-panel" style="padding:0"><h4 style="padding:14px '
      + '16px 8px">Entities by mention</h4><div class="sw-ledger" '
      + 'style="padding:0 16px 16px">'
      + E.rows.slice(0, 44).map(function (r) {
          var rank = r.symbol ? loadIndex[r.symbol] : null;
          return '<div class="r" style="cursor:default"><b>' + esc(r.name)
            + '</b><span class="n">' + r.mentions + "</span>"
            + '<span class="s">' + esc(r.kind)
            + (r.symbol ? " · " + esc(r.symbol) : " · no symbol")
            + (r.sector ? " · " + esc(r.sector) : "")
            + " · " + r.clusters.length + " cluster"
            + (r.clusters.length === 1 ? "" : "s")
            + " · " + r.sources.length + " source"
            + (r.sources.length === 1 ? "" : "s")
            + (rank ? " · ν₁ #" + rank : "")
            + "</span></div>";
        }).join("") + "</div></div>";
    out += '<div class="sw-panel"><h4>Where the market mode and the news '
      + "corpus overlap</h4>"
      + '<p class="sub">Entities whose NSE symbol is among the 25 largest '
      + "leading-eigenvector loadings at "
      + esc(spec ? spec.date : "the latest window") + ". This is the only "
      + "bridge between F2 and market structure this workspace draws, and it "
      + "is structural.</p>"
      + (function () {
          var both = E.rows.filter(function (r) {
            return r.symbol && loadIndex[r.symbol]; });
          if (!both.length) {
            return note("No matched entity's symbol is in the top loadings "
              + "at that session. Given a 58-entity registry and 25 carried "
              + "loadings out of " + (spec ? spec.n : "~500")
              + " names, an empty overlap is the expected case.");
          }
          return '<div class="sw-ledger">' + both.map(function (r) {
            return '<div class="r" style="cursor:default"><b>' + esc(r.name)
              + '</b><span class="n">#' + loadIndex[r.symbol] + "</span>"
              + '<span class="s">' + esc(r.symbol) + " · " + r.mentions
              + " mentions · " + esc(r.sector || "unclassified")
              + "</span></div>"; }).join("") + "</div>";
        })()
      + note("Co-occurrence of a name in a headline and a loading in "
        + "ν₁ is <b>not</b> a causal relationship and is not "
        + "evidence of one. SERAPH estimates no news-to-market impact.",
        "warn")
      + "</div></div>";
    return out;
  }

  /* ------------------------------------------------------------- sources */
  function sources(feed) {
    var rows = feed.sources || [];
    var t = feed.totals || {};
    var out = slabs([
      slab("Sources", String(rows.length), "registered"),
      slab("Stories", (t.stories || 0).toLocaleString(), "acquired"),
      slab("Clusters", (t.clusters || 0).toLocaleString(),
           "syndication groups"),
      slab("Document revisions", (t.revisions || 0).toLocaleString(),
           "observed state changes"),
      slab("Rights reviewed",
           String(rows.filter(function (r) { return r.rights_reviewed; })
             .length) + " / " + rows.length, "sources"),
      slab("Display permitted",
           String(rows.filter(function (r) { return r.display_permitted; })
             .length) + " / " + rows.length, "sources")
    ]);
    out += '<div class="sw-panel" style="padding:0"><h4 style="padding:14px '
      + '16px 8px">Source register</h4><div class="sw-ledger" '
      + 'style="padding:0 16px 16px">'
      + rows.map(function (s) {
          return '<div class="r" style="cursor:default"><b>'
            + esc(s.provider) + '</b><span class="n">'
            + s.stories.toLocaleString() + "</span>"
            + '<span class="s">' + esc(s.kind) + " · "
            + (s.place ? esc(s.place.name || s.place.place_id)
                + " (" + esc(s.place.basis || "basis unstated") + ")"
                : "no registered jurisdiction")
            + " · display " + (s.display_permitted ? "permitted"
                : "REFUSED")
            + " · redistribute " + (s.redistribute_permitted
                ? "permitted" : "refused")
            + " · rights " + (s.rights_reviewed ? "reviewed"
                : "not reviewed at this granularity")
            + (s.poll_minutes ? " · polled every " + s.poll_minutes
                + " min" : "")
            + ((s.topics || []).length ? " · " + esc(s.topics.join(", "))
                : "")
            + "</span></div>";
        }).join("") + "</div></div>";
    out += note("Display and redistribution are <b>separate permissions</b> "
      + "and both are enforced before the text reaches this page. A source "
      + "that refuses display contributes its headline, link, timestamps "
      + "and content hash and nothing else — which is exactly what "
      + "publishers like the RBI grant.");
    return out;
  }

  /* ------------------------------------------------------------ timeline */
  function timeline(feed) {
    var d = feed.daily || [];
    if (!d.length) return empty("no collection record", "<p>Nothing yet.</p>");
    var t = feed.totals || {};
    var out = slabs([
      slab("Collection days", String(d.length), "with at least one filing"),
      slab("Busiest day",
           String(Math.max.apply(null, d.map(function (r) {
             return r.stories; }))), "filings"),
      slab("Span", esc(U.day((t.span || [])[0])) + " → "
           + esc(U.day((t.span || [])[1])), "", { small: true }),
      slab("Mean per day",
           String(Math.round(d.reduce(function (a, r) {
             return a + r.stories; }, 0) / d.length)), "filings")
    ]);
    out += '<div class="sw-panel"><h4>Acquisition volume</h4>'
      + '<p class="sub">Filings seen per calendar day, and how many '
      + "distinct sources contributed. This is a record of <b>collection</b> "
      + "— it measures SERAPH's own reach, not the amount of news in "
      + "the world.</p>"
      + P.line({
          series: [{ values: d.map(function (r) { return r.stories; }),
                     colour: C.news, width: 1.5, fill: "#a8705e18" }],
          labels: d.map(function (r) { return r.day.slice(5); }),
          height: 210, xTicks: Math.min(14, d.length),
          fmtY: function (v) { return v.toFixed(0); } })
      + '<div class="sw-legend"><span><i style="background:' + C.news
      + '"></i>filings per day</span></div>';
    out += P.line({
        series: [{ values: d.map(function (r) { return r.sources; }),
                   colour: C.src, width: 1.4 }],
        labels: d.map(function (r) { return r.day.slice(5); }),
        height: 150, xTicks: Math.min(14, d.length),
        fmtY: function (v) { return v.toFixed(0); } })
      + '<div class="sw-legend"><span><i style="background:' + C.src
      + '"></i>distinct sources contributing</span></div>'
      + note("A day with fewer sources is a collection gap, not a quiet "
        + "market. The console's HEALTH view carries the worker heartbeat "
        + "and the gap record.")
      + "</div>";
    return out;
  }

  /* ================================================================ graph */
  function buildGraph(feed, lab, rows) {
    var nodes = {}, edges = [];
    function add(id, type, label, extra) {
      if (!nodes[id]) {
        nodes[id] = { id: id, type: type, label: label, deg: 0,
                      x: 0, y: 0, vx: 0, vy: 0, extra: extra || {} };
      }
      return nodes[id];
    }
    function link(a, b, rel) {
      if (!nodes[a] || !nodes[b]) return;
      edges.push({ a: a, b: b, rel: rel });
      nodes[a].deg += 1; nodes[b].deg += 1;
    }
    var srcIndex = {};
    (feed.sources || []).forEach(function (s) { srcIndex[s.source_id] = s; });

    /* Entity-bearing clusters first. The graph can only show about 34
       clusters before the layout stops being readable, and taking them in
       feed order gave a graph of 34 trade notices with one entity in it —
       technically the filtered set, and useless as an investigation
       surface. This is a selection for legibility, declared in the panel,
       not a change to what the filters matched. */
    var pick = rows.slice().sort(function (a, b) {
      return ((b.entities || []).length - (a.entities || []).length)
        || (b.independent_sources - a.independent_sources);
    });
    pick.slice(0, 34).forEach(function (c) {
      var cid = "c:" + c.cluster_id;
      add(cid, "event", c.headline, c);
      (c.items || []).forEach(function (it) {
        var sid = "s:" + it.source_id;
        var s = srcIndex[it.source_id] || {};
        add(sid, "source", s.provider || it.source_id, s);
        link(cid, sid, "reported by");
        if (s.place && s.place.place_id) {
          var pid = "p:" + s.place.place_id;
          add(pid, "place", s.place.name || s.place.place_id, s.place);
          link(sid, pid, s.place.basis || "registered in");
        }
      });
      (c.entities || []).forEach(function (e) {
        var eid = "e:" + e.entity_id;
        add(eid, "entity", e.name, e);
        link(cid, eid, "name match in headline");
        if (e.sector) {
          var secid = "k:" + e.sector;
          add(secid, "sector", e.sector, { sector: e.sector });
          link(eid, secid, "belongs to sector");
        }
      });
    });

    /* The one structural bridge, drawn only where the loading exists. */
    try {
      var keys = Object.keys((lab && lab.spectra) || {});
      var key = keys.indexOf("latest") >= 0 ? "latest" : keys[keys.length - 1];
      var spec = key ? lab.spectra[key] : null;
      if (spec) {
        var mode = add("m:nu1", "mode",
          "ν₁ leading mode · " + spec.date, spec);
        (spec.leading_loadings || []).forEach(function (r, i) {
          Object.keys(nodes).forEach(function (id) {
            var n = nodes[id];
            if (n.type === "entity" && n.extra && n.extra.symbol === r.symbol) {
              link(n.id, mode.id, "loads on ν₁ (#" + (i + 1) + ")");
            }
          });
        });
        if (mode.deg === 0) delete nodes["m:nu1"];
      }
    } catch (e) { /* the bridge is optional */ }

    var list = Object.keys(nodes).map(function (k) { return nodes[k]; });
    /* Seed on a circle: a deterministic start means the same graph twice
       looks the same, which matters when it is being demonstrated. */
    list.forEach(function (n, i) {
      var a = i / list.length * Math.PI * 2;
      n.x = Math.cos(a) * (140 + (i % 7) * 22);
      n.y = Math.sin(a) * (140 + (i % 5) * 26);
    });
    return { nodes: list, edges: edges,
             index: nodes };
  }

  var NODE_STYLE = {
    event: { c: "#a8705e", r: 6.5, label: "Event cluster" },
    source: { c: "#8b6bd0", r: 5.5, label: "Source" },
    entity: { c: "#6e9b8e", r: 5.5, label: "Entity" },
    place: { c: "#d2922e", r: 5, label: "Jurisdiction" },
    sector: { c: "#b08a52", r: 4.5, label: "Sector" },
    mode: { c: "#e3c76a", r: 9, label: "Leading mode ν₁" }
  };

  function graphView(host, feed, lab) {
    /* Tear down the previous instance's observer before building a new
       one, so repeated opens cannot accumulate watchers on dead canvases. */
    if (GRAPH.cleanup) GRAPH.cleanup();
    var rows = visible(feed);
    var G = buildGraph(feed, lab, rows);
    var shown = function (n) { return !GRAPH.hide[n.type]; };

    host.innerHTML = '<div class="sw-graph"><canvas id="sw-gc"></canvas>'
      + '<div class="sw-gpanel"><h5>Intelligence graph</h5>'
      + '<input class="sw-search" id="sw-gq" placeholder="search nodes" '
      + 'value="' + esc(GRAPH.q) + '" style="margin-bottom:9px">'
      + Object.keys(NODE_STYLE).map(function (t) {
          var n = G.nodes.filter(function (x) { return x.type === t; }).length;
          if (!n) return "";
          return '<label style="display:flex;align-items:center;gap:7px;'
            + 'font:10.5px var(--sw-mono);color:#8a867d;cursor:pointer;'
            + 'padding:2px 0"><input type="checkbox" data-type="' + t + '"'
            + (GRAPH.hide[t] ? "" : " checked")
            + '><i style="width:8px;height:8px;border-radius:50%;background:'
            + NODE_STYLE[t].c + '"></i>' + esc(NODE_STYLE[t].label)
            + '<span style="margin-left:auto;color:#4d4b46">' + n
            + "</span></label>";
        }).join("")
      + '<div class="sw-gbtns"><button id="sw-greset">RESET VIEW</button>'
      + '<button id="sw-gzin">+</button><button id="sw-gzout">−</button>'
      + "</div>"
      + '<div style="font:10px var(--sw-mono);color:#4d4b46;margin-top:9px;'
      + 'line-height:1.65">' + G.nodes.filter(shown).length + " nodes · "
      + G.edges.length + " edges<br>" + Math.min(34, rows.length) + " of "
      + rows.length + " clusters, entity-bearing first<br>"
      + "drag to pan · scroll to zoom</div>"
      + "</div>" + graphSel(G) + "</div>";

    var canvas = host.querySelector("#sw-gc");
    var view = { x: 0, y: 0, k: 1 };

    /* ---- the force layout ----------------------------------------------
       Rewritten after it was found to be the cause of the graph "flying
       away and going white".

       The previous version clamped DISPLACEMENT but not VELOCITY. Two nodes
       that happened to land close together produced a repulsion of
       2600/0.01 = 260,000, which accumulated in `vx` across frames while
       the 0.0022 centring pull was far too weak to recover it. Every node
       then drifted at the clamp limit of 9px per frame in a fixed
       direction: after a few hundred frames the whole graph was thousands
       of pixels off-canvas, which is exactly the reported symptom.

       Three changes make it stable:
         * repulsion is computed on a FLOORED distance, so it has a finite
           maximum however close two nodes are;
         * velocity itself is clamped and cooled by an alpha that decays to
           zero, so the simulation provably comes to rest;
         * positions are held inside a bounding box, so nothing can leave
           the canvas even if the forces were wrong.
    */
    var MIN_D = 14;          /* distance floor: caps the repulsion term   */
    var V_MAX = 14;          /* per-axis velocity clamp                   */
    var BOUND = 1500;        /* half-width of the box nodes live in       */

    function layout(alpha) {
      var vis = G.nodes.filter(shown);
      var byId = {};
      vis.forEach(function (n) { byId[n.id] = n; });
      var eds = G.edges.filter(function (e) {
        return byId[e.a] && byId[e.b]; });
      var i, j;
      for (i = 0; i < vis.length; i++) {
        var a = vis[i];
        a.vx *= 0.82; a.vy *= 0.82;
        for (j = i + 1; j < vis.length; j++) {
          var b = vis[j];
          var dx = a.x - b.x, dy = a.y - b.y;
          var d = Math.sqrt(dx * dx + dy * dy);
          if (d < 1e-6) {
            /* Exactly coincident: nudge deterministically by index rather
               than at random, so the same graph lays out the same way. */
            dx = ((i % 7) - 3) || 1; dy = ((j % 5) - 2) || 1;
            d = Math.sqrt(dx * dx + dy * dy);
          }
          var dd = Math.max(d, MIN_D);
          var f = 2600 / (dd * dd) * alpha;
          a.vx += dx / d * f; a.vy += dy / d * f;
          b.vx -= dx / d * f; b.vy -= dy / d * f;
        }
        a.vx -= a.x * 0.012 * alpha; a.vy -= a.y * 0.012 * alpha;
      }
      eds.forEach(function (e) {
        var p = byId[e.a], q2 = byId[e.b];
        var dx = q2.x - p.x, dy = q2.y - p.y;
        var d = Math.sqrt(dx * dx + dy * dy) || 1e-6;
        var f = (d - 92) * 0.05 * alpha;
        p.vx += dx / d * f; p.vy += dy / d * f;
        q2.vx -= dx / d * f; q2.vy -= dy / d * f;
      });
      vis.forEach(function (n) {
        n.vx = U.clamp(n.vx, -V_MAX, V_MAX);
        n.vy = U.clamp(n.vy, -V_MAX, V_MAX);
        n.x = U.clamp(n.x + n.vx, -BOUND, BOUND);
        n.y = U.clamp(n.y + n.vy, -BOUND, BOUND);
        /* A NaN here would silently blank the canvas, so it is corrected
           at the one place it could enter the drawing code. */
        if (!isFinite(n.x)) { n.x = 0; n.vx = 0; }
        if (!isFinite(n.y)) { n.y = 0; n.vy = 0; }
      });
      return eds;
    }

    /* Run the simulation to rest BEFORE the first paint.

       `requestAnimationFrame` was measured firing zero times inside this
       component's iframe in at least one host, which left the graph as a
       correctly-sized, entirely blank canvas. Settling synchronously means
       the layout is finished and correct by the time anything is drawn, so
       animation is polish rather than a requirement for the graph to work
       at all. 220 iterations over ~85 nodes is a few milliseconds. */
    function settleNow() {
      for (var k = 0; k < 220; k++) layout(1 - k / 220);
      /* Fit what we settled on into the viewport, so the opening view is
         the whole graph rather than wherever the nodes happened to land. */
      fitToView();
    }

    function fitToView() {
      var vis = G.nodes.filter(shown);
      if (!vis.length) { view.x = 0; view.y = 0; view.k = 1; return; }
      var xs = vis.map(function (n) { return n.x; });
      var ys = vis.map(function (n) { return n.y; });
      var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs);
      var y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
      var w = canvas.clientWidth || 900, h = canvas.clientHeight || 600;
      var pad = 90;
      var k = Math.min((w - pad * 2) / Math.max(1, x1 - x0),
                       (h - pad * 2) / Math.max(1, y1 - y0));
      view.k = U.clamp(isFinite(k) ? k : 1, 0.3, 1.6);
      view.x = -((x0 + x1) / 2) * view.k;
      view.y = -((y0 + y1) / 2) * view.k;
    }

    /* Render only. The simulation finished in `settleNow()` before the
       first draw, so panning, zooming, selecting and filtering are pure
       redraws and cannot move a node. */
    function paint() {
      var fit = U.fitCanvas(canvas, 900, 600);
      var g = fit.g, w = fit.w, h = fit.h;
      g.save();
      g.translate(w / 2 + view.x, h / 2 + view.y);
      g.scale(view.k, view.k);

      var byId = {};
      G.nodes.filter(shown).forEach(function (n) { byId[n.id] = n; });
      var eds = G.edges.filter(function (e) {
        return byId[e.a] && byId[e.b]; });
      var q = GRAPH.q.trim().toLowerCase();
      var sel = GRAPH.sel ? G.index[GRAPH.sel] : null;
      var near = {};
      if (sel) {
        near[sel.id] = true;
        eds.forEach(function (e) {
          if (e.a === sel.id) near[e.b] = true;
          if (e.b === sel.id) near[e.a] = true;
        });
      }

      eds.forEach(function (e) {
        var a = G.index[e.a], b = G.index[e.b];
        var hot = sel && (e.a === sel.id || e.b === sel.id);
        g.strokeStyle = hot ? "rgba(240,224,168,.6)" : "rgba(60,60,66,.55)";
        g.lineWidth = hot ? 1.5 / view.k : 0.7 / view.k;
        g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
      });

      G.nodes.filter(shown).forEach(function (n) {
        var st = NODE_STYLE[n.type] || { c: "#8a867d", r: 4 };
        var match = q && n.label.toLowerCase().indexOf(q) >= 0;
        var dim = (sel && !near[n.id]) || (q && !match);
        g.globalAlpha = dim ? 0.22 : 1;
        var r = st.r * (1 + Math.min(0.75, n.deg * 0.07));
        g.beginPath(); g.arc(n.x, n.y, r, 0, Math.PI * 2);
        g.fillStyle = st.c; g.fill();
        if (n.id === GRAPH.sel || match) {
          g.strokeStyle = "#f0e0a8";
          g.lineWidth = 2 / view.k; g.stroke();
        }
        if (!dim && (n.deg > 2 || n.type === "mode" || n.id === GRAPH.sel
                     || match)) {
          g.font = (11 / view.k).toFixed(1) + "px monospace";
          g.fillStyle = n.id === GRAPH.sel ? "#f0e0a8" : "#8a867d";
          g.textAlign = "left";
          var text = n.label.length > 34 ? n.label.slice(0, 33) + "…"
            : n.label;
          g.fillText(text, n.x + r + 4 / view.k, n.y + 3.5 / view.k);
        }
        g.globalAlpha = 1;
      });
      g.restore();
    }

    /* Settle, fit, draw. No animation loop runs afterwards, which is the
       point: there is no loop to leak when the user navigates away, no two
       loops competing after a re-render, and nothing that silently stops
       working where requestAnimationFrame is throttled. */
    settleNow();
    paint();
    function wake() { paint(); }

    /* A canvas that changes size loses its contents, so redraw on resize.
       This is also what makes the graph survive entering presentation mode
       and the browser window being resized mid-demo. */
    var ro = null;
    if (typeof ResizeObserver === "function") {
      ro = new ResizeObserver(function () { paint(); });
      ro.observe(canvas);
      GRAPH.cleanup = function () {
        try { ro.disconnect(); } catch (e) { /* already gone */ }
        GRAPH.cleanup = null;
      };
    }

    var dragging = false, last = null;
    canvas.addEventListener("pointerdown", function (e) {
      dragging = true; last = [e.clientX, e.clientY];
      try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!dragging) return;
      view.x += e.clientX - last[0]; view.y += e.clientY - last[1];
      last = [e.clientX, e.clientY];
      wake();
    });
    canvas.addEventListener("pointerup", function (e) {
      dragging = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) {}
    });
    canvas.addEventListener("wheel", function (e) {
      e.preventDefault();
      view.k = U.clamp(view.k * (e.deltaY < 0 ? 1.12 : 0.89), 0.3, 3.4);
      wake();
    }, { passive: false });

    canvas.addEventListener("click", function (e) {
      var box = canvas.getBoundingClientRect();
      var w = canvas.clientWidth, h = canvas.clientHeight;
      var x = (e.clientX - box.left - w / 2 - view.x) / view.k;
      var y = (e.clientY - box.top - h / 2 - view.y) / view.k;
      var hit = null, best = 1e9;
      G.nodes.filter(shown).forEach(function (n) {
        var d = Math.hypot(n.x - x, n.y - y);
        if (d < 16 && d < best) { best = d; hit = n; }
      });
      if (hit) {
        if (GRAPH.sel && GRAPH.sel !== hit.id) GRAPH.stack.push(GRAPH.sel);
        GRAPH.sel = hit.id;
      } else {
        GRAPH.sel = null; GRAPH.stack = [];
      }
      refreshSel(G, host, feed, lab);
      wake();
    });

    var reset = host.querySelector("#sw-greset");
    if (reset) {
      reset.onclick = function () { fitToView(); paint(); };
    }
    function zoomBy(factor) {
      view.k = U.clamp(view.k * factor, 0.3, 3.4);
      paint();
    }
    var zin = host.querySelector("#sw-gzin");
    if (zin) zin.onclick = function () { zoomBy(1.25); };
    var zout = host.querySelector("#sw-gzout");
    if (zout) zout.onclick = function () { zoomBy(0.8); };

    host.querySelectorAll("[data-type]").forEach(function (b) {
      b.onchange = function () {
        GRAPH.hide[b.dataset.type] = !b.checked;
        graphView(host, feed, lab);
      };
    });
    var gq = host.querySelector("#sw-gq");
    if (gq) {
      gq.oninput = function () { GRAPH.q = gq.value; wake(); };
    }
    bindSel(G, host, feed, lab, wake);
  }

  function graphSel(G) {
    var n = GRAPH.sel ? G.index[GRAPH.sel] : null;
    if (!n) {
      return '<div class="sw-gsel"><h5>Nothing selected</h5>'
        + '<p style="font:11px/1.6 var(--sw-sans);color:#8a867d;margin:0">'
        + "Click a node to open it. Edges carry the relationship that "
        + "produced them — <i>reported by</i>, <i>name match in "
        + "headline</i>, <i>registered in</i>, <i>loads on "
        + "ν₁</i> — and no edge is drawn without one."
        + "</p></div>";
    }
    var neigh = [];
    G.edges.forEach(function (e) {
      if (e.a === n.id) neigh.push([G.index[e.b], e.rel]);
      else if (e.b === n.id) neigh.push([G.index[e.a], e.rel]);
    });
    var st = NODE_STYLE[n.type] || {};
    var body = "";
    if (n.type === "event") {
      var c = n.extra;
      body = kv([
        ["state", esc(c.lifecycle.state)],
        ["basis", esc(c.lifecycle.basis)],
        ["filings", String(c.stories)],
        ["independent sources", String(c.independent_sources)],
        ["first seen", esc(c.first_seen_at)],
        ["last seen", esc(c.last_seen_at)],
        ["source classes", esc((c.kinds || []).join(", "))]
      ]);
    } else if (n.type === "source") {
      body = kv([
        ["class", esc(n.extra.kind || "—")],
        ["stories", String(n.extra.stories || 0)],
        ["display", n.extra.display_permitted ? "permitted" : "REFUSED"],
        ["redistribute", n.extra.redistribute_permitted ? "permitted"
          : "refused"],
        ["rights reviewed", n.extra.rights_reviewed ? "yes" : "not at this "
          + "granularity"],
        ["topics", esc((n.extra.topics || []).join(", ") || "—")]
      ]);
    } else if (n.type === "entity") {
      body = kv([
        ["kind", esc(n.extra.kind || "—")],
        ["NSE symbol", esc(n.extra.symbol || "none in the registry")],
        ["sector", esc(n.extra.sector || "—")],
        ["matched on", esc(n.extra.matched || "—")],
        ["basis", esc(n.extra.basis || "—")]
      ]);
    } else if (n.type === "place") {
      body = kv([
        ["kind", esc(n.extra.kind || "—")],
        ["ISO", esc(n.extra.iso || "—")],
        ["coordinates", num(n.extra.lat, 2) + ", " + num(n.extra.lon, 2)],
        ["registry basis", esc(n.extra.basis || "—")]
      ]);
    } else if (n.type === "mode") {
      body = kv([
        ["session", esc(n.extra.date || "—")],
        ["N", String(n.extra.n)],
        ["λ₁ share", U.pct(n.extra.lam1_share, 2)],
        ["participation ratio", num(n.extra.participation_ratio, 0)]
      ]) + note("An edge into this node means the entity's symbol is among "
        + "the 25 largest ν₁ loadings. It is a statement about "
        + "variance, not about this event.", "warn");
    }
    return '<div class="sw-gsel"><h5><span style="color:' + (st.c || "#c9a63a")
      + '">' + esc(st.label || n.type) + "</span>"
      + (GRAPH.stack.length ? '<button class="back" id="sw-gback">← '
          + "BACK</button>" : "") + "</h5>"
      + '<p style="font:12px/1.5 var(--sw-sans);color:#cfcdc8;margin:0 0 10px">'
      + esc(n.label) + "</p>" + body
      + '<h5 style="margin-top:13px">Connected · ' + neigh.length
      + "</h5>"
      + neigh.slice(0, 40).map(function (pair) {
          if (!pair[0]) return "";
          return '<button class="lk" data-go="' + esc(pair[0].id) + '">'
            + '<span class="e">' + esc(pair[1]) + "</span>"
            + esc(pair[0].label.length > 46
                ? pair[0].label.slice(0, 45) + "…" : pair[0].label)
            + "</button>";
        }).join("")
      + "</div>";
  }

  function refreshSel(G, host, feed, lab) {
    var old = host.querySelector(".sw-gsel");
    if (old) old.remove();
    host.querySelector(".sw-graph").insertAdjacentHTML("beforeend",
      graphSel(G));
    bindSel(G, host, feed, lab, function () {});
  }

  function bindSel(G, host, feed, lab, wake) {
    host.querySelectorAll(".sw-gsel [data-go]").forEach(function (b) {
      b.onclick = function () {
        if (GRAPH.sel) GRAPH.stack.push(GRAPH.sel);
        GRAPH.sel = b.dataset.go;
        refreshSel(G, host, feed, lab);
        wake();
      };
    });
    var back = host.querySelector("#sw-gback");
    if (back) {
      back.onclick = function () {
        GRAPH.sel = GRAPH.stack.pop() || null;
        refreshSel(G, host, feed, lab);
        wake();
      };
    }
  }

  /* ------------------------------------------------------------ register */
  window.SERAPH_WS.register({
    id: "feed",
    kind: "SERAPH INTELLIGENCE FEED",
    title: "Event clusters, entities and the relationships between them",
    sections: [
      { id: "events", label: "EVENTS" },
      { id: "graph", label: "INTELLIGENCE GRAPH" },
      { id: "entities", label: "ENTITIES" },
      { id: "timeline", label: "COLLECTION" },
      { id: "sources", label: "SOURCE REGISTER" }
    ],
    render: function (host, ws, ctx) {
      var feed = ws.feed || {}, lab = ws.lab || {};
      /* LIFECYCLE: this workspace is a news surface, so it is one of the
         two places allowed to ask the host to build the channel. The
         Intelligence Feed reads the adapter's own store directly, so it
         works whether or not the F2 branch exists; the request is for the
         console's news panels, which do depend on it. */
      try { if (window.SERAPH_NEWS_ENSURE) window.SERAPH_NEWS_ENSURE(); }
      catch (e) { /* the console owns that request */ }
      if (!feed.available) {
        host.innerHTML = empty("the news store is unavailable",
          "<p>" + esc(feed.reason || "no reason was given") + "</p>"
          + "<p>Flow F2 is independent of the pillars by design, so the "
          + "fourteen-view console and the other workspaces are unaffected."
          + "</p>");
        return;
      }
      /* Leaving the graph for any other section releases its observer. */
      if (ctx.section !== "graph" && GRAPH.cleanup) GRAPH.cleanup();
      if (ctx.section === "graph") { graphView(host, feed, lab); return; }
      if (ctx.section === "entities") {
        host.innerHTML = entities(feed, lab); return;
      }
      if (ctx.section === "sources") { host.innerHTML = sources(feed); return; }
      if (ctx.section === "timeline") {
        host.innerHTML = timeline(feed); return;
      }

      var rows = visible(feed);
      host.innerHTML = '<div class="sw-feed">' + filters(feed)
        + clusterList(rows, feed) + detail(feed, lab) + "</div>";

      host.querySelectorAll("#sw-cl .sw-cl").forEach(function (n) {
        n.onclick = function () {
          F.sel = n.dataset.cl;
          window.SERAPH_WS.open("feed");
        };
      });
      host.querySelectorAll("input[data-field]").forEach(function (i) {
        i.onchange = function () {
          F[i.dataset.field] = i.dataset.val || null;
          F.sel = null;
          window.SERAPH_WS.open("feed");
        };
      });
      var q = host.querySelector("#sw-q");
      if (q) {
        var timer = null;
        q.oninput = function () {
          clearTimeout(timer);
          timer = setTimeout(function () {
            F.q = q.value; F.sel = null;
            window.SERAPH_WS.open("feed");
            var again = document.querySelector("#sw-q");
            if (again) { again.focus(); again.selectionStart = again.value.length; }
          }, 260);
        };
      }
    }
  });
})();
