/* C12 — SERAPH presentation vocabulary (FR39-FR42).
   ======================================================================
   ONE place that decides how a machine-generated value is shown to a
   person. Loaded before bridge.js; `window.SERAPH_FMT`.

   Why this exists
   ---------------
   The console was rendering its payload more or less verbatim, so the
   interface spoke the database's language: `warmup_incomplete`,
   `not_known_at_cutoff`, `NOT_PRODUCTION`, `power_station`,
   `vendor/eod2/src/eod2_data/daily/nifty 500.csv`, 64-character run
   hashes, full ISO timestamps, and `<pre>`-formatted JSON. Fixing those
   string by string would have fixed the strings that were noticed and left
   the rest, so the fix is at the render boundary instead: `kv()` and
   `json()` in bridge.js are the two functions almost every value passes
   through, and they now pass everything through here.

   Three rules
   -----------
   1. **Never invent meaning.** This layer rewords; it does not interpret.
      An unknown enum is title-cased, not guessed at.
   2. **Never hide a limitation.** A caveat is shortened and given a place,
      never dropped. `NOT_PRODUCTION` becomes a phrase a person can read,
      not nothing.
   3. **Leave prose alone.** Only values that *look* machine-generated are
      transformed. A sentence written by a human passes through untouched,
      which is why `looksMachine()` is deliberately conservative.
   ====================================================================== */
(function () {
  "use strict";

  /* Terms whose plain-language form cannot be derived mechanically. Keys
     are matched case-insensitively against the raw value. */
  var TERMS = {
    /* availability and publication */
    warmup_incomplete: "Model still warming up",
    warmup_complete: "Model warm-up complete",
    not_known_at_cutoff: "Not available at this historical date",
    not_a_session: "Market closed",
    historical_replay: "Historical replay",
    live_shadow: "Live shadow mode",
    not_production: "Research result, not a live production signal",
    in_fusion: "Included in calculation",
    excluded: "Not included",
    unavailable: "Not available",
    structural: "Not produced for this period",
    transient: "Temporarily missing",
    withheld: "Withheld",
    degraded: "Reduced coverage",
    /* pillars, in prose rather than as codenames */
    hawkes: "Hawkes (self-excitation)",
    rmt: "RMT (correlation structure)",
    hamilton: "Hamilton (market regime)",
    kalman: "Kalman reconciliation",
    uniform: "Equal weighting",
    /* alert levels */
    red: "Critical",
    amber: "Elevated",
    green: "Normal",
    /* evidence and severity */
    minor: "Minor",
    moderate: "Moderate",
    major: "Major",
    high: "High",
    medium: "Medium",
    low: "Low",
    unknown: "Not established",
    unsized: "Size not established",
    /* asset and sector vocabulary */
    power_station: "Power station",
    input_dependency: "Input dependency",
    industrial_materials: "Industrial materials",
    plant: "Industrial plant",
    /* news */
    official_policy: "Official policy",
    company_filing: "Company filing",
    exchange_notice: "Exchange notice",
    weather_advisory: "Natural hazard advisory",
    regulator: "Regulator",
    single_source: "Single source",
    corroborated: "Corroborated",
    developing: "Developing",
    revised: "Document revised",
    retracted: "Retracted",
    /* forecast model names and targets, as values rather than fields */
    loss10_15: "10% loss within 15 sessions",
    baseline_logit: "Baseline logistic model",
    three_pillars: "All three model inputs",
    without_hawkes: "Without Hawkes",
    without_rmt: "Without RMT",
    without_hamilton: "Without Hamilton",
    combined: "Combined",
    fitted: "Fitted"
  };

  /* Field names whose plain-language form is not just the key title-cased. */
  var FIELDS = {
    csrs: "Systemic risk score",
    ci_lower: "Lower bound",
    ci_upper: "Upper bound",
    alert_level: "Risk level",
    reconciliation_mode: "Reconciliation",
    weights_artefact_id: "Weights reference",
    xi_mode: "Weighting",
    score_eligible: "Used in the score",
    information_timestamp: "Information as of",
    evaluation_timestamp: "Evaluated at",
    mp_p_value: "Marchenko–Pastur p-value",
    f_t: "Share above the noise band",
    lam1_share: "Leading mode share",
    v_eig_t: "Collapse velocity",
    omega_t: "Rotation speed",
    sca_t: "Spectral concentration",
    branching_ratio_n: "Branching ratio",
    mts: "Mean time to stabilise",
    lsd: "Log spectral distance",
    run_id: "Run reference",
    drawdownReductionPct: "Expected drawdown reduction",
    publishable_as_current: "Publishable as current",
    market_state: "Market",
    observed_at: "Observed",
    age_minutes: "Age",
    fit_status: "Fit status",
    train_end: "Training ends",
    probability: "Probability",
    threshold: "Alarm threshold",
    alarm: "Alarm raised",
    target: "Target event",
    conditional_lower: "Lower bound",
    conditional_upper: "Upper bound"
  };

  /* Codes that appear INSIDE an otherwise readable string, so they cannot
     be matched as a whole value. Mirrors `vocabulary.INLINE`. */
  var INLINE = [
    ["NOT_PRODUCTION", "research only, not a production signal"],
    ["NOT_A_SESSION", "market closed"],
    /* Longest first: "FR14 detectors" must not become "tariff-detector
       detectors". */
    ["FR14 detectors", "tariff detectors"],
    ["FR14 micro-flag", "tariff micro-flag"],
    ["FR14", "tariff-detector"]
  ];

  var ISO = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?(?:[+-]\d{2}:?\d{2}|Z)?$/;
  var HEXID = /^[0-9a-f]{16,}$/i;
  var PATHY = /[\\/]/;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c];
    });
  }

  /* Does this string look machine-generated rather than written?
     Conservative on purpose: a false positive would mangle a sentence
     somebody wrote deliberately. */
  function looksMachine(s) {
    if (typeof s !== "string" || !s) return false;
    if (s.indexOf(" ") >= 0) return false;         /* has spaces => prose  */
    if (s.length > 48) return false;
    return /^[A-Za-z][A-Za-z0-9]*(?:[_-][A-Za-z0-9]+)+$/.test(s)
        || /^[A-Z][A-Z0-9_]{2,}$/.test(s);
  }

  function titleise(s) {
    var words = String(s).replace(/[_-]+/g, " ").trim().toLowerCase();
    return words.charAt(0).toUpperCase() + words.slice(1);
  }

  /* A field name, for the left side of a row. */
  function label(key) {
    if (key == null) return "";
    var raw = String(key);
    var hit = FIELDS[raw] || FIELDS[raw.toLowerCase()];
    if (hit) return hit;
    /* camelCase -> spaced, then snake_case -> spaced. */
    var spaced = raw.replace(/([a-z0-9])([A-Z])/g, "$1 $2");
    return titleise(spaced);
  }

  /* A date, in the form a person reads. `style` is "date" | "datetime". */
  function when(ts, style) {
    if (!ts) return "Not recorded";
    var s = String(ts);
    var m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/);
    if (!m) return s;
    var day = String(Number(m[3]));
    var out = day + " " + MONTHS[Number(m[2]) - 1] + " " + m[1];
    if (style === "datetime" && m[4]) out += ", " + m[4] + ":" + m[5];
    return out;
  }

  /* "6 years ago" / "3 days ago". Deliberately coarse: an exact age in
     minutes is a diagnostic, not something a reader needs in a strip. */
  function ago(ts) {
    if (!ts) return "";
    var then = Date.parse(String(ts));
    if (!isFinite(then)) return "";
    var days = Math.floor((Date.now() - then) / 86400000);
    if (days < 0) return "in the future";
    if (days === 0) return "today";
    if (days === 1) return "yesterday";
    if (days < 31) return days + " days ago";
    var months = Math.round(days / 30.4);
    if (months < 24) return months + " month" + (months === 1 ? "" : "s")
      + " ago";
    return (days / 365.25).toFixed(1) + " years ago";
  }

  /* A file path becomes the thing it names. The full path stays available
     as a title attribute wherever this is used, never as the label. */
  function pathName(p) {
    var base = String(p).split(/[\\/]/).pop() || String(p);
    return titleise(base.replace(/\.[a-z0-9]+$/i, "").replace(/[_-]+/g, " "));
  }

  function num(v, dp) {
    var f = Number(v);
    if (!isFinite(f)) return null;
    if (dp != null) return f.toFixed(dp);
    if (Number.isInteger(f)) return f.toLocaleString();
    var mag = Math.abs(f);
    return f.toFixed(mag >= 100 ? 1 : mag >= 1 ? 2 : 4);
  }

  function plural(n, one, many) {
    return n + " " + (Number(n) === 1 ? one : (many || one + "s"));
  }

  /* A value, for the right side of a row. */
  function value(v, key) {
    if (v == null || v === "") return "Not recorded";
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (typeof v === "number") return num(v);
    if (Array.isArray(v)) {
      if (!v.length) return "None";
      /* A list of objects is a table, not a sentence. Returning null hands
         it to `details()`; joining it produced ", , " because each object
         formatted as null. */
      if (v.some(function (x) { return x && typeof x === "object"; })) {
        return null;
      }
      return v.map(function (x) { return value(x); }).join(", ");
    }
    if (typeof v === "object") return null;         /* caller renders it   */
    var s = String(v);
    if (ISO.test(s.trim())) {
      return when(s, s.length > 10 ? "datetime" : "date");
    }
    if (PATHY.test(s) && !/^https?:/i.test(s)) return pathName(s);
    if (HEXID.test(s)) return s.slice(0, 10) + "…";
    var term = TERMS[s.toLowerCase()];
    if (term) return term;
    if (looksMachine(s)) return titleise(s);
    /* A token embedded in an otherwise readable string: an `origin` of
       "causal research archive NOT_PRODUCTION" is prose with one shouted
       code in it, and the code is the part a reader cannot parse. */
    var out = s;
    for (var i = 0; i < INLINE.length; i++) {
      out = out.split(INLINE[i][0]).join(INLINE[i][1]);
    }
    return out;
  }

  /* An object or array, as a definition list rather than a <pre> of JSON.
     Recursion stops at the third level: deeper than that is a sign the
     payload should have been reshaped rather than re-rendered, and a
     definition list nested four deep is no more readable than the JSON it
     replaced. */
  var MAX_DEPTH = 2;

  function details(obj, depth) {
    depth = depth || 0;
    if (obj == null) return '<p class="fmt-none">Not recorded.</p>';
    if (typeof obj !== "object") {
      return "<p>" + esc(value(obj)) + "</p>";
    }
    if (Array.isArray(obj)) {
      if (!obj.length) return '<p class="fmt-none">None.</p>';
      if (obj.every(function (x) { return typeof x !== "object"; })) {
        return '<ul class="fmt-list">' + obj.map(function (x) {
          return "<li>" + esc(value(x)) + "</li>"; }).join("") + "</ul>";
      }
      return obj.map(function (x) { return details(x, depth); }).join("");
    }
    var keys = Object.keys(obj);
    if (!keys.length) return '<p class="fmt-none">None.</p>';
    return '<dl class="fmt-dl">' + keys.map(function (k) {
      var v = obj[k];
      var flat = value(v, k);
      var body = flat != null ? esc(flat)
        : (depth < MAX_DEPTH ? details(v, depth + 1)
                             : '<span class="fmt-none">Further detail '
                               + "omitted</span>");
      return "<dt>" + esc(label(k)) + "</dt><dd>" + body + "</dd>";
    }).join("") + "</dl>";
  }

  window.SERAPH_FMT = {
    esc: esc, label: label, value: value, details: details,
    when: when, ago: ago, num: num, plural: plural,
    titleise: titleise, pathName: pathName, looksMachine: looksMachine,
    TERMS: TERMS, FIELDS: FIELDS
  };
})();
