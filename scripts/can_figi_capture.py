"""Capture the OpenFIGI evidence the Canadian listing link needs, and write it as Markdown.

Standard library only, so it runs on any machine with network access, with no model and no project environment:

    python scripts/can_figi_capture.py OUTPUT.md

The script talks to OpenFIGI only, with a generic client name, and sends no personal contact and no SEC identity.
OpenFIGI allows 25 mapping requests a minute without a key, so the script pauses between requests and waits out a
refusal once. A request that fails is recorded as an error in its section, so one failure does not lose the rest.
It records what each question needs: which listings OpenFIGI returns for a Canadian ticker, which share-class
identifier they carry, and which listings the share-class identifier leads to.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

BASE = "https://api.openfigi.com/v3"
USER_AGENT = "investment-analysis-engine-listing-capture"
TIMEOUT_SECONDS = 60
PAUSE_SECONDS = 3.0
RETRY_SECONDS = 65.0
Json = Any

# Market identifier codes of the four Canadian venues the engine knows (API.23).
VENUES: Sequence[tuple[str, str]] = (
    ("Toronto Stock Exchange", "XTSE"),
    ("TSX Venture Exchange", "XTSX"),
    ("Cboe Canada", "NEOE"),
    ("Canadian Securities Exchange", "XCNQ"),
)
# Toronto tickers as OpenFIGI writes them, from the CAN.0 capture, plus other dual-class and unit-trust forms.
TORONTO_TICKERS: Sequence[str] = (
    "NTR",
    "TD",
    "RY",
    "ENB",
    "CNR",
    "T",
    "SHOP",
    "CP",
    "BN",
    "TECK/B",
    "BCE",
    "RCI/B",
    "BAM",
    "CTC/A",
)
# Yahoo-style class markers, to see which spelling OpenFIGI accepts for one dual-class company.
CLASS_MARKER_FORMS: Sequence[str] = ("TECK/B", "TECK-B", "TECK.B", "TECK B")
SAMPLE_PER_SMALL_VENUE = 3


def request(method: str, path: str, body: Json = None) -> Json:
    """Return the JSON OpenFIGI answers; wait once and retry after a rate-limit refusal."""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"}
    for attempt in range(2):
        call = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)  # noqa: S310
        try:
            with urllib.request.urlopen(call, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                payload: Json = json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 429 and attempt == 0:
                time.sleep(RETRY_SECONDS)
                continue
            raise
        time.sleep(PAUSE_SECONDS)
        return payload
    raise RuntimeError("unreachable")


def safe(label: str, call: Any) -> Json:
    """Run `call`; on failure return a dict holding the error so the capture continues."""
    try:
        return call()
    except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as error:
        return {"error": f"{label}: {type(error).__name__}: {error}"}


def listing_row(item: dict[str, Any]) -> dict[str, Any]:
    """The fields of one OpenFIGI listing that the link depends on."""
    keys = ("ticker", "exchCode", "name", "securityType", "securityType2", "marketSector", "shareClassFIGI", "figi")
    return {key: item.get(key) for key in keys}


def map_ticker(ticker: str, mic: str, security_type2: str | None = "Common Stock") -> Json:
    """The listings OpenFIGI returns for a ticker on a venue, identified by its market identifier code."""
    job: dict[str, str] = {"idType": "TICKER", "idValue": ticker, "micCode": mic}
    if security_type2 is not None:
        job["securityType2"] = security_type2
    item = request("POST", "/mapping", [job])[0]
    return {
        "listings": [listing_row(d) for d in item.get("data") or []],
        "warning": item.get("warning") or item.get("error"),
    }


def map_share_class(figi: str) -> Json:
    """The listings OpenFIGI returns for a share-class identifier."""
    item = request("POST", "/mapping", [{"idType": "ID_BB_GLOBAL_SHARE_CLASS_LEVEL", "idValue": figi}])[0]
    return {
        "listings": [listing_row(d) for d in item.get("data") or []],
        "warning": item.get("warning") or item.get("error"),
    }


def venue_sample(mic: str) -> Json:
    """The first page of common stocks OpenFIGI lists on a venue."""
    answer = request("POST", "/filter", {"micCode": mic, "securityType2": "Common Stock"})
    return {"total": answer.get("total"), "listings": [listing_row(d) for d in (answer.get("data") or [])]}


def cell(value: Any) -> str:
    """One Markdown table cell."""
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    """A Markdown table as lines."""
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(":---" for _ in header) + " |"]
    lines.extend("| " + " | ".join(cell(c) for c in row) + " |" for row in rows)
    return [*lines, ""]


def listings_text(answer: Json) -> str:
    """A compact reading of a lookup: its listings as ticker@exchange, or its error."""
    if "error" in answer:
        return str(answer["error"])
    listings = answer["listings"]
    if not listings:
        return f"no listing ({answer.get('warning')})"
    return "; ".join(f"{d['ticker']}@{d['exchCode']}" for d in listings)


def figis_of(answer: Json) -> list[str]:
    """The distinct share-class identifiers of a lookup."""
    if "error" in answer:
        return []
    return sorted({d["shareClassFIGI"] for d in answer["listings"] if d.get("shareClassFIGI")})


def toronto_section() -> tuple[list[str], dict[str, list[str]]]:
    """Section 1: the share-class identifier of each Toronto ticker. Also returns the identifiers by ticker."""
    rows: list[Sequence[Any]] = []
    found: dict[str, list[str]] = {}
    for ticker in TORONTO_TICKERS:
        answer = safe(ticker, lambda t=ticker: map_ticker(t, "XTSE"))
        found[ticker] = figis_of(answer)
        listings = [] if "error" in answer else answer["listings"]
        rows.append((ticker, len(listings), ", ".join(found[ticker]), listings_text(answer)))
    lines = ["## 1. Toronto tickers, by market identifier code XTSE and common stock", ""]
    lines += table(("Ticker", "Listings", "Share-class identifiers", "Listings returned"), rows)
    return lines, found


def marker_section() -> list[str]:
    """Section 2: which spelling of a class marker OpenFIGI accepts."""
    rows = []
    for form in CLASS_MARKER_FORMS:
        answer = safe(form, lambda f=form: map_ticker(f, "XTSE"))
        rows.append((form, ", ".join(figis_of(answer)) or "none", listings_text(answer)))
    lines = ["## 2. Class-marker spellings for one dual-class company (XTSE)", ""]
    return lines + table(("Spelling asked", "Share-class identifiers", "Listings returned"), rows)


def share_class_section(found: dict[str, list[str]]) -> list[str]:
    """Section 3: the listings each Toronto ticker's share-class identifier leads to."""
    rows: list[Sequence[Any]] = []
    for ticker, figis in found.items():
        if len(figis) != 1:
            rows.append((ticker, ", ".join(figis) or "none", "", "not looked up: not exactly one identifier"))
            continue
        answer = safe(ticker, lambda f=figis[0]: map_share_class(f))
        listings = [] if "error" in answer else answer["listings"]
        rows.append((ticker, figis[0], len(listings), listings_text(answer)))
    lines = ["## 3. Listings a share-class identifier leads to", ""]
    return lines + table(("Toronto ticker", "Share-class identifier", "Listings", "Listings returned"), rows)


def venues_section() -> list[str]:
    """Section 4: examples on each venue, to confirm the market identifier codes and see small venues' companies."""
    lines = ["## 4. What OpenFIGI lists on each of the four venues", ""]
    samples: dict[str, Json] = {}
    for name, mic in VENUES:
        samples[mic] = safe(mic, lambda m=mic: venue_sample(m))
        answer = samples[mic]
        if "error" in answer:
            lines += [f"### {name} ({mic})", "", str(answer["error"]), ""]
            continue
        rows = [(d["ticker"], d["exchCode"], d["name"], d["shareClassFIGI"]) for d in answer["listings"][:8]]
        lines += [f"### {name} ({mic})", "", f"Common stocks listed: {answer['total']}", ""]
        lines += table(("Ticker", "Exchange code", "Name", "Share-class identifier"), rows)
    lines += small_venue_section(samples)
    return lines


def small_venue_section(samples: dict[str, Json]) -> list[str]:
    """Section 5: for sample tickers of the three smaller venues, whether the share class has a US listing."""
    rows = []
    for name, mic in VENUES[1:]:
        answer = samples.get(mic, {})
        if "error" in answer:
            continue
        for item in answer["listings"][:SAMPLE_PER_SMALL_VENUE]:
            by_ticker = safe(item["ticker"], lambda t=item["ticker"], m=mic: map_ticker(t, m))
            figis = figis_of(by_ticker)
            if len(figis) == 1:
                by_class = safe(item["ticker"], lambda f=figis[0]: map_share_class(f))
                rows.append((name, item["ticker"], figis[0], listings_text(by_class)))
            else:
                rows.append((name, item["ticker"], ", ".join(figis) or "none", listings_text(by_ticker)))
    lines = ["## 5. Sample tickers of the three smaller venues and the listings of their share class", ""]
    return lines + table(("Venue", "Ticker", "Share-class identifier", "Listings of the share class"), rows)


def values_section() -> list[str]:
    """Section 6: whether OpenFIGI accepts each market identifier code as a value."""
    answer = safe("micCode values", lambda: request("GET", "/mapping/values/micCode"))
    accepted = set(answer.get("values", [])) if isinstance(answer, dict) else set()
    rows = [(name, mic, "yes" if mic in accepted else "no") for name, mic in VENUES]
    lines = ["## 6. Market identifier codes OpenFIGI accepts", ""]
    if isinstance(answer, dict) and "error" in answer:
        lines += [str(answer["error"]), ""]
    return lines + table(("Venue", "Code", "Accepted"), rows)


def main(argv: Sequence[str]) -> int:
    """Run every capture and write the Markdown record to the path given."""
    if len(argv) != 2:
        sys.stderr.write("usage: python scripts/can_figi_capture.py OUTPUT.md\n")
        return 2
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    toronto, found = toronto_section()
    document = [
        "# CAN.1 captured OpenFIGI evidence",
        "",
        f"Captured {stamp} by `scripts/can_figi_capture.py`.",
        f"Source: OpenFIGI, `{BASE}`, no key, no personal contact sent.",
        "",
        *toronto,
        *marker_section(),
        *share_class_section(found),
        *venues_section(),
        *values_section(),
    ]
    Path(argv[1]).write_text("\n".join(document), encoding="utf-8")
    sys.stdout.write(f"Wrote {argv[1]}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
