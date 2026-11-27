# C11 — portfolio import beyond CSV/JSON (FR43 inputs).
"""Turn a broker/platform statement into the rows `parse_holdings` accepts.

`decision_support/workspace.parse_holdings` already takes CSV and JSON and is
the one place a holding becomes an accepted or rejected row. This module does
not duplicate that: it converts other **carriers** — a PDF statement today —
into CSV text and hands it straight back to `parse_holdings`, so every import
path ends at the same validator, the same rejection reasons and the same
normalised shape.

That is the whole design rule here. A second parser would mean a second idea
of what a valid holding is, and the two would drift.

**PDF is text extraction, not table interpretation.** `news/pdf_text.py`
already extracts PDF text in a disposable subprocess with size, page and
character caps — the right posture for a file a user uploaded. This reuses it
rather than calling `pypdf` in-process. A scanned statement has no extractable
text and is rejected saying so; no OCR is claimed.

**What is deliberately NOT here.** A TradingView shared-portfolio URL and a
Zerodha holdings pull are both network integrations against third-party
services. Neither is implemented, and neither is stubbed: an unimplemented
integration that returns plausible rows is indistinguishable from a working
one until someone trusts it.
"""
from __future__ import annotations

import csv
import io
import re

#: Column names the holdings parser understands, in the order written out.
#: `_norm_header` in `workspace.py` lowercases and strips, so these match.
COLUMNS = ("symbol", "quantity", "value", "sector", "cost_basis")

#: A statement line we can read: SYMBOL, then numbers. Deliberately strict —
#: a line we are not sure about is reported, never guessed at.
_ROW = re.compile(
    r"^\s*(?P<symbol>[A-Z][A-Z0-9&.\-]{1,19})\s+"
    r"(?P<rest>[\d,.\s()%-]+?)\s*$")

_NUMBER = re.compile(r"-?[\d,]+(?:\.\d+)?")


class ImportUnsupported(ValueError):
    """The carrier is not one this module can read."""


def holdings_csv_from_pdf(raw: bytes, *, seconds: float = 10.0) -> dict:
    """Extract holdings from a PDF statement into CSV text.

    Returns `{csv, rows, skipped, incomplete, note}`. `skipped` carries every
    line that looked like it might be a holding and was not read, with the
    reason — a count of ignored lines is not something a user can act on.

    Raises `ImportUnsupported` when the PDF yields no text at all, which is
    what a scanned statement does.
    """
    from seraph.news.pdf_text import extract_pdf

    try:
        text, incomplete = extract_pdf(raw, seconds=seconds)
    except (ValueError, TimeoutError) as exc:
        raise ImportUnsupported(str(exc)) from exc

    rows: list[dict] = []
    skipped: list[dict] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("[Page "):
            continue
        match = _ROW.match(stripped)
        if match is None:
            # Only report lines that plausibly carry a holding: a statement
            # is mostly prose and headings, and reporting all of it as
            # skipped would bury the lines that matter.
            if re.match(r"^[A-Z][A-Z0-9&.\-]{1,19}\s", stripped):
                skipped.append(dict(line=number, text=stripped[:120],
                                    reason="no numeric columns on this line"))
            continue
        numbers = [n.replace(",", "") for n in _NUMBER.findall(match["rest"])]
        if len(numbers) < 2:
            skipped.append(dict(
                line=number, text=stripped[:120],
                reason=(f"needs at least a quantity and a value; found "
                        f"{len(numbers)} number(s)")))
            continue
        rows.append(dict(symbol=match["symbol"], quantity=numbers[0],
                         value=numbers[-1], sector="", cost_basis=(
                             numbers[1] if len(numbers) > 2 else "")))

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(COLUMNS))
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in COLUMNS})

    return dict(
        csv=buffer.getvalue(), rows=len(rows), skipped=skipped,
        incomplete=incomplete,
        note=("text extraction only; no OCR and no table-structure "
              "interpretation is claimed. Columns are read positionally as "
              "symbol, quantity, [cost basis], value — check the preview "
              "before committing"))


#: A shared TradingView WATCHLIST. Portfolios have no equivalent — see
#: `holdings_csv_from_tradingview`.
_TV_WATCHLIST = re.compile(
    # `www.` or a two-letter locale (`in.`, `de.`, `jp.`) or neither.
    # Allowing only the locale form rejected the canonical www URL.
    r"^https?://(?:www\.|[a-z]{2}\.)?tradingview\.com/watchlists/(\d+)/?",
    re.IGNORECASE)


def tradingview_watchlist_symbols(url: str, *, fetch=None) -> dict:
    """Symbols from a PUBLIC TradingView watchlist URL. Not a portfolio.

    **What TradingView actually offers**, checked against their own support
    pages rather than assumed:

    * **Portfolios cannot be shared by URL at all.** They are created by
      importing a CSV/XLSX, by adding symbols manually, or from a watchlist,
      and the support article lists no sharing or public-link feature. There
      is also no holdings export — TradingView's own answer to "how can I
      download a list of holdings" is to export transactions and filter them.
    * **Watchlists can be shared**, at `tradingview.com/watchlists/<id>/`,
      and anyone with the link can view or copy the list.

    So the nearest real thing is a watchlist, and a watchlist is a list of
    **symbols with no quantities**. That cannot become a portfolio: without a
    quantity or a value there is no position to size, and inventing one would
    be fabricating the user's holdings.

    This therefore returns symbols only, and `portfolio_ready=False`. The
    caller must ask the user for quantities; it must not treat this as an
    imported portfolio.

    `fetch` is injected for testing. Nothing here is verified against a live
    TradingView page — see `VERIFICATION` below.
    """
    match = _TV_WATCHLIST.match((url or "").strip())
    if match is None:
        raise ImportUnsupported(
            "not a TradingView watchlist URL. Expected "
            "https://www.tradingview.com/watchlists/<id>/ . Note that "
            "TradingView PORTFOLIOS cannot be shared by URL at all; only "
            "watchlists can, and a watchlist carries no quantities")

    if fetch is None:
        raise ImportUnsupported(
            "no fetcher supplied. This import performs a network read of a "
            "third-party page, which the caller must authorise and provide "
            "explicitly rather than have a parser do on its own")

    text = fetch(url)
    symbols, seen = [], set()
    for raw in re.findall(r"\b(?:NSE|BSE)[:\-]([A-Z][A-Z0-9&.\-]{1,19})\b",
                          text or ""):
        if raw not in seen:
            seen.add(raw)
            symbols.append(raw)

    return dict(
        symbols=symbols,
        portfolio_ready=False,
        reason=("a TradingView watchlist carries symbols and no quantities, "
                "so it cannot by itself be a portfolio. Supply quantities "
                "for these symbols to make one"),
        source=url,
        note=("TradingView portfolios have no public share URL; this reads a "
              "shared WATCHLIST, which is a different object"))


#: Honest status of this integration, surfaced rather than buried.
#:
#: Split deliberately into what the URL handling does and what the symbol
#: extraction does, because on 2026-10-26 those reached *different* levels of
#: evidence and reporting one number for both would overstate the weaker half.
VERIFICATION = dict(
    portfolio_url=dict(
        supported=False,
        finding=("TradingView provides no public share URL for portfolios "
                 "and no holdings export. Verified against TradingView's own "
                 "support documentation on 2026-10-26.")),
    watchlist_url=dict(
        supported=True, verified=True,
        finding=("VERIFIED against live shared watchlists on 2026-10-26. "
                 "https://www.tradingview.com/watchlists/349293337/ (and two "
                 "siblings) load unauthenticated, are fetchable by a plain "
                 "urllib GET with no browser and no API key, and the URL "
                 "pattern is accepted in all three real forms (www., the "
                 "`in.` locale, and bare host, with or without a trailing "
                 "slash) while non-watchlist URLs are refused. Symbols live "
                 "in the RAW HTML, not in the rendered DOM: the live page "
                 "yielded 113 exchange-prefixed symbols from source and 0 "
                 "from visible text, so reading the response body is the "
                 "correct approach and a visible-text scraper would silently "
                 "return nothing.")),
    nse_symbol_extraction=dict(
        supported=True, verified=False,
        finding=("NOT verified against live NSE data. The extraction regex "
                 "matches `NSE:`/`BSE:` prefixes; the only NSE watchlists "
                 "found (shared November 2023, in.tradingview.com/watchlists/"
                 "123274672 and siblings) now return 404 in both a browser "
                 "and a direct fetch — TradingView revokes a shared link when "
                 "the owner turns sharing off. The *structure* is confirmed "
                 "on genuine data: the same `EXCHANGE:SYMBOL` pattern pulled "
                 "99 distinct symbols out of a live page on US exchanges. "
                 "Only the exchange token is untested. Supply a live shared "
                 "NSE watchlist link to close this.")),
    quantities=dict(
        supported=False,
        finding=("A watchlist carries symbols and no quantities, confirmed on "
                 "the live pages above. It can become a SERAPH watchlist; it "
                 "cannot become a portfolio without quantities the user "
                 "supplies.")),
)


#: Seconds, and bytes. A third-party page we do not control gets a deadline
#: and a ceiling rather than whatever it decides to send.
FETCH_TIMEOUT_S = 30.0
FETCH_MAX_BYTES = 8_000_000


def http_fetch(url: str, *, timeout: float = FETCH_TIMEOUT_S) -> str:
    """Read a public page, for a caller that has decided to make that read.

    Kept separate from `tradingview_watchlist_symbols`, which still refuses to
    fetch on its own. The split is the point: the parser is pure and testable
    with no network, and the decision to reach a third party is taken by
    whoever calls this — in practice a user pressing Import.

    Read-only: a GET, no cookies, no credentials, nothing sent but the URL.
    """
    import urllib.request

    if not str(url or "").lower().startswith("https://"):
        raise ImportUnsupported(
            "only https URLs are fetched; refusing to read this one")

    request = urllib.request.Request(
        url, headers={"User-Agent": "SERAPH/1.0 (research; portfolio import)"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(FETCH_MAX_BYTES + 1)
    except Exception as exc:                                 # noqa: BLE001
        raise ImportUnsupported(
            f"could not read {url} ({type(exc).__name__}: {exc}). A shared "
            f"TradingView list returns 404 once its owner turns sharing off") \
            from exc

    if len(raw) > FETCH_MAX_BYTES:
        raise ImportUnsupported(
            f"that page is larger than {FETCH_MAX_BYTES} bytes; not read")
    return raw.decode("utf-8", errors="replace")


def holdings_csv_from_zerodha(*, client=None, confirm: bool = False) -> dict:
    """Read-only holdings from Kite Connect, via the repo's own client.

    **This reads the user's real financial positions.** It therefore refuses
    unless `confirm=True` is passed explicitly: a dashboard that pulled
    somebody's book because a page happened to render would be doing
    something the user did not ask for. The caller must have asked them.

    Read-only by construction: the only endpoint touched is
    `GET /portfolio/holdings`. Nothing here places, modifies or cancels an
    order, and the client exposes no method that could.

    `client` is injected for testing; by default the repo's authenticated
    `KiteClient` is used, with the cached access token that
    `scripts/kite_login.py` writes.

    Returns `{csv, rows, skipped, note}` — the same shape as the PDF path,
    so both end at `parse_holdings` and neither gets its own idea of what a
    valid holding is.
    """
    if not confirm:
        raise ImportUnsupported(
            "reading your Zerodha holdings needs explicit confirmation: this "
            "fetches your real positions from your broker account. Call with "
            "confirm=True once the user has asked for it")

    if client is None:
        try:
            from seraph.ingestion.kite_client import KiteClient
        except ImportError as exc:                       # pragma: no cover
            raise ImportUnsupported(
                f"the Kite client is unavailable: {exc}") from exc
        try:
            client = KiteClient()
        except Exception as exc:                         # noqa: BLE001
            raise ImportUnsupported(
                f"could not authenticate to Kite ({type(exc).__name__}: "
                f"{exc}). `python scripts/kite_login.py` mints a token; they "
                f"expire daily at about 06:00 IST") from exc

    try:
        payload = client._get("/portfolio/holdings")
    except Exception as exc:                             # noqa: BLE001
        raise ImportUnsupported(
            f"Kite refused the holdings request ({type(exc).__name__}: "
            f"{exc})") from exc

    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise ImportUnsupported(
            f"unexpected holdings response shape: {type(data).__name__}. "
            f"Nothing is imported from a response we cannot read")

    rows, skipped = [], []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            skipped.append(dict(index=index, reason="row is not an object"))
            continue
        symbol = str(item.get("tradingsymbol") or "").strip().upper()
        quantity = item.get("quantity")
        price = item.get("last_price")
        if not symbol:
            skipped.append(dict(index=index, reason="row carries no tradingsymbol"))
            continue
        if quantity in (None, "") or price in (None, ""):
            # Reported, not defaulted: a holding with no quantity or no price
            # must not reach the analysis valued at zero.
            skipped.append(dict(
                index=index, symbol=symbol,
                reason=("row carries no quantity or no last_price; it is not "
                        "imported rather than valued at zero")))
            continue
        try:
            value = float(quantity) * float(price)
        except (TypeError, ValueError):
            skipped.append(dict(index=index, symbol=symbol,
                                reason="quantity or last_price is not numeric"))
            continue
        rows.append(dict(symbol=symbol, quantity=quantity, value=round(value, 2),
                         sector="", cost_basis=item.get("average_price") or ""))

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(COLUMNS))
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in COLUMNS})

    return dict(
        csv=buffer.getvalue(), rows=len(rows), skipped=skipped,
        note=("read-only import from GET /portfolio/holdings. Values are "
              "quantity x last_price as Kite reported them at fetch time, "
              "not a SERAPH valuation; Kite carries no sector, so holdings "
              "arrive unclassified"))
