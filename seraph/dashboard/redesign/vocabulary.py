# C12 — Redesigned console: presentation vocabulary, Python side (FR39).
"""Plain language for machine-generated values, server side.

The mirror of `console_component/format.js`. Most values reach the screen
through the component's `kv()` and are translated there; these are the ones
the Python view builders write into markup directly — a chip's text, an
`origin` string lifted from a run manifest, a timestamp in an attribute —
and which therefore never pass through the client's funnel.

Two rules, the same as the JavaScript side:

* **Reword, never reinterpret.** An unrecognised token is title-cased, not
  guessed at. `phrase()` is a lookup with a mechanical fallback.
* **Leave prose alone.** `phrase()` only transforms a value that looks
  machine-generated: one word, or snake_case, or SHOUTING_CASE. A sentence
  somebody wrote passes through untouched.

Kept deliberately small. The place to add a term is `TERMS`; the place to
add a rule is here, once, rather than at a call site.
"""
from __future__ import annotations

import re

#: Tokens whose plain form cannot be derived mechanically.
TERMS = {
    "not_a_session": "Market closed",
    "open": "Market open",
    "closed": "Market closed",
    "pre_open": "Pre-open",
    "warmup_incomplete": "Model still warming up",
    "warmup_complete": "Warm-up complete",
    "not_known_at_cutoff": "Not available at this historical date",
    "historical_replay": "Historical replay",
    "live_shadow": "Live shadow mode",
    "not_production": "Research result, not a live production signal",
    "unavailable": "Not available",
    "structural": "Not produced for this period",
    "transient": "Temporarily missing",
    "degraded": "Reduced coverage",
    "complete": "Full coverage",
    "kalman": "Kalman reconciliation",
    "uniform": "Equal weighting",
    "red": "Critical",
    "amber": "Elevated",
    "green": "Normal",
    "power_station": "Power station",
    "plant": "Industrial plant",
    "input_dependency": "Input dependency",
    "industrial_materials": "Industrial materials",
    "unknown": "Not established",
}

#: Phrases that appear inside longer, otherwise readable strings. Applied
#: as substitutions so that an `origin` like
#: "causal research archive NOT_PRODUCTION" reads properly without having
#: to enumerate every full string the pipeline can produce.
INLINE = (
    ("NOT_PRODUCTION", "research only, not a production signal"),
    ("NOT_A_SESSION", "market closed"),
    # C11 names the tariff detector set by its requirement id in text it
    # returns. Translated here rather than in C11, which is a model
    # component and not a presentation layer.
    ("FR14 detectors", "tariff detectors"),
    ("FR14 micro-flag", "tariff micro-flag"),
    ("FR14", "tariff-detector"),
)

_MACHINE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:[_-][A-Za-z0-9]+)+$")
_SHOUT = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def looks_machine(value: str) -> bool:
    """Is this a token rather than something a person wrote?

    Conservative: anything containing a space is prose. A false positive
    here would mangle a sentence written deliberately.
    """
    if not isinstance(value, str) or not value or " " in value:
        return False
    return bool(_MACHINE.match(value) or _SHOUT.match(value))


def titleise(value: str) -> str:
    text = str(value).replace("_", " ").replace("-", " ").strip().lower()
    return text[:1].upper() + text[1:] if text else ""


def phrase(value, default: str = "—") -> str:
    """A value, in words. Unknown tokens are title-cased, never guessed."""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return "Yes" if value else "No"
    text = str(value)
    hit = TERMS.get(text.lower())
    if hit:
        return hit
    # Publication reasons arrive as `input_name:code`, e.g.
    # `market_observation:not_known_at_cutoff`. Both halves are tokens and
    # neither reads as English on its own.
    if ":" in text and " " not in text:
        left, _, right = text.partition(":")
        code = TERMS.get(right.lower())
        if code:
            return f"{titleise(left)}: {code[:1].lower() + code[1:]}"
    if looks_machine(text):
        return titleise(text)
    # A longer string may still carry tokens inside it.
    for token, replacement in INLINE:
        if token in text:
            text = text.replace(token, replacement)
    return _unsnake(text)


#: snake_case words embedded in an otherwise readable string, e.g. the
#: absence column's "insufficient_test_sample x3, structural_pillar_absence".
_EMBEDDED = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


def _unsnake(text: str) -> str:
    """Spread snake_case tokens found inside prose.

    Mid-sentence they are spaced rather than title-cased: "insufficient
    test sample" reads as part of the sentence, "Insufficient Test Sample"
    does not. A known term is used where one exists, lower-cased for the
    same reason.
    """
    def one(m: "re.Match[str]") -> str:
        token = m.group(0)
        known = TERMS.get(token)
        if known:
            return known[:1].lower() + known[1:]
        return token.replace("_", " ")
    return _EMBEDDED.sub(one, text)


#: How a grouped publication reason reads once counted.
_GROUPED = {
    "not_known_at_cutoff": "were not available at the cutoff",
    "unknown_availability": "had no recorded arrival time",
    "future_input": "carried a timestamp after the decision",
    "stale": "were older than their freshness budget",
}
#: What the prefix of a `kind:id:code` reason refers to.
_SUBJECT = {"bar": ("market bar", "market bars")}


def summarise_reasons(reasons, *, limit: int = 3) -> str:
    """Publication reasons as a sentence, grouped rather than enumerated.

    The gate records one reason per failing input, so a withheld live
    composite can carry 45 of them — `bar:ADANIENT:not_known_at_cutoff`,
    `bar:ADANIGREEN:not_known_at_cutoff`, and so on for every symbol that
    had not reported. Printing the first three and "(+42 more)" told a
    reader three arbitrary ticker names and hid the actual finding, which
    is that forty-four bars were missing.

    Repeated codes are counted; one-off codes are phrased individually.
    Nothing is dropped: the count covers every reason the gate recorded.
    """
    items = [str(r) for r in (reasons or []) if r]
    if not items:
        return "no reason was recorded"

    singles: list[str] = []
    groups: dict[tuple[str, str], int] = {}
    for raw in items:
        parts = raw.split(":")
        code = parts[-1]
        if len(parts) >= 3 and code in _GROUPED:
            groups[(parts[0], code)] = groups.get((parts[0], code), 0) + 1
        else:
            text = phrase(raw)
            if text not in singles:
                singles.append(text)

    out = list(singles[:limit])
    for (kind, code), count in sorted(groups.items(), key=lambda kv: -kv[1]):
        one, many = _SUBJECT.get(kind, (kind.replace("_", " "),
                                        kind.replace("_", " ") + "s"))
        noun = one if count == 1 else many
        verb = _GROUPED[code]
        if count == 1:
            verb = verb.replace("were", "was").replace("had", "had")
        out.append(f"{count} {noun} {verb}")
    extra = len(singles) - limit
    if extra > 0:
        out.append(f"{extra} further reason" + ("" if extra == 1 else "s"))
    return "; ".join(out)


def when(value, *, with_time: bool = False, default: str = "—") -> str:
    """An ISO timestamp as a person reads it: `30 Apr 2020`."""
    if not value:
        return default
    m = _ISO.match(str(value))
    if not m:
        return str(value)
    out = f"{int(m.group(3))} {_MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    if with_time and m.group(4):
        out += f", {m.group(4)}:{m.group(5)}"
    return out
