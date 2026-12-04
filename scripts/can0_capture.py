"""Capture the live evidence the Canadian listings plan asks for, and write it as Markdown.

Standard library only, so it runs on any machine with network access, with no model and no project environment:

    CAN0_CONTACT="a contact address for SEC's fair-access rule" python scripts/can0_capture.py OUTPUT.md

SEC requires every automated client to identify itself with a contact. The contact is read from the environment and is
sent only to SEC; it is never written to the output. The script makes a few requests per source for the ten issuers in
the capture protocol and records shapes and the specific values each question needs, not full payloads. A request that
fails is recorded as an error in its cell, so one failure does not lose the rest.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# (issuer, Yahoo symbol, US ticker, OpenFIGI Canadian ticker, OpenFIGI US ticker)
ISSUERS: Sequence[tuple[str, str, str, str, str]] = (
    ("Nutrien", "NTR.TO", "NTR", "NTR", "NTR"),
    ("Toronto-Dominion Bank", "TD.TO", "TD", "TD", "TD"),
    ("Royal Bank of Canada", "RY.TO", "RY", "RY", "RY"),
    ("Enbridge", "ENB.TO", "ENB", "ENB", "ENB"),
    ("Canadian National Railway", "CNR.TO", "CNI", "CNR", "CNI"),
    ("TELUS", "T.TO", "TU", "T", "TU"),
    ("Shopify", "SHOP.TO", "SHOP", "SHOP", "SHOP"),
    ("Canadian Pacific Kansas City", "CP.TO", "CP", "CP", "CP"),
    ("Brookfield Corporation", "BN.TO", "BN", "BN", "BN"),
    ("Teck Resources", "TECK-B.TO", "TECK", "TECK/B", "TECK"),
)
ANNUAL_FORMS = ("10-K", "20-F", "40-F")
TIMEOUT_SECONDS = 60
PAUSE_SECONDS = 1.0
Json = Any


def fetch_json(url: str, user_agent: str, body: Json = None) -> Json:
    """Return the JSON a URL serves, or POST `body` as JSON when given."""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {"User-Agent": user_agent, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        payload: Json = json.load(response)
    time.sleep(PAUSE_SECONDS)
    return payload


def safe(label: str, call: Any) -> Json:
    """Run `call`; on failure return a dict holding the error so the capture continues."""
    try:
        return call()
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        return {"error": f"{label}: {type(error).__name__}: {error}"}


def yahoo_meta(symbol: str, agent: str) -> Json:
    """Venue, currency and name Yahoo gives for a symbol."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=1d"
    meta = fetch_json(url, agent)["chart"]["result"][0]["meta"]
    return {
        k: meta.get(k)
        for k in ("currency", "exchangeName", "fullExchangeName", "instrumentType", "longName", "shortName")
    }


def sec_list(agent: str) -> dict[str, dict[str, Any]]:
    """SEC's ticker list, keyed by upper-case ticker."""
    document = fetch_json("https://www.sec.gov/files/company_tickers_exchange.json", agent)
    fields = document["fields"]
    rows = (dict(zip(fields, row, strict=True)) for row in document["data"])
    return {str(row["ticker"]).upper(): row for row in rows}


def sec_filer(cik: int, agent: str) -> Json:
    """Latest annual form, and the standard and currency of the annual statements, for a filer."""
    padded = f"{cik:010d}"
    submissions = fetch_json(f"https://data.sec.gov/submissions/CIK{padded}.json", agent)
    recent = submissions["filings"]["recent"]
    annual = [
        (date, form) for form, date in zip(recent["form"], recent["filingDate"], strict=True) if form in ANNUAL_FORMS
    ]
    facts = fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json", agent)["facts"]
    standards = sorted(name for name in facts if name in ("us-gaap", "ifrs-full"))
    currencies: set[str] = set()
    for taxonomy in standards:
        units = facts[taxonomy].get("Assets", {}).get("units", {})
        currencies.update(units)
    return {
        "annual_form": annual[0][1] if annual else None,
        "annual_filed": annual[0][0] if annual else None,
        "taxonomies": standards,
        "assets_units": sorted(currencies),
        "sic": submissions.get("sic"),
        "state_of_incorporation": submissions.get("stateOfIncorporation"),
    }


def figis(agent: str) -> dict[tuple[str, str], Json]:
    """OpenFIGI share-class FIGIs for each issuer's Canadian and US listing, keyed by (ticker, venue)."""
    jobs: list[tuple[str, str]] = []
    for _, _, _, ca, us in ISSUERS:
        jobs.append((ca, "CT"))
        jobs.append((us, "US"))
    result: dict[tuple[str, str], Json] = {}
    for start in range(0, len(jobs), 10):
        batch = jobs[start : start + 10]
        body = [{"idType": "TICKER", "idValue": t, "exchCode": v, "securityType2": "Common Stock"} for t, v in batch]
        answer = fetch_json("https://api.openfigi.com/v3/mapping", agent, body)
        for job, item in zip(batch, answer, strict=True):
            data = item.get("data") or []
            result[job] = {
                "share_class_figis": sorted({d.get("shareClassFIGI") for d in data if d.get("shareClassFIGI")}),
                "composite_figis": sorted({d.get("compositeFIGI") for d in data if d.get("compositeFIGI")}),
                "names": sorted({d.get("name") for d in data if d.get("name")}),
                "warning": item.get("warning") or item.get("error"),
            }
    return result


def bank_of_canada(agent: str) -> Json:
    """The USD/CAD daily series: its description and its most recent observations."""
    base = "https://www.bankofcanada.ca/valet"
    detail = fetch_json(f"{base}/series/FXUSDCAD/json", agent)
    recent = fetch_json(f"{base}/observations/FXUSDCAD/json?recent=5", agent)
    return {
        "series": detail,
        "terms": recent.get("terms"),
        "recent": recent.get("observations"),
    }


def cell(value: Json) -> str:
    """Format a value for a Markdown table cell."""
    if isinstance(value, dict) and "error" in value:
        return f"ERROR {value['error']}".replace("|", "/")
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "none"
    return "none" if value in (None, "") else str(value).replace("|", "/")


def row(*cells: Json) -> str:
    """One Markdown table row."""
    return "| " + " | ".join(cell(c) for c in cells) + " |"


def table(header: Sequence[str], rows: Sequence[str]) -> list[str]:
    """A Markdown table with its heading rule."""
    return [row(*header), "|" + " :--- |" * len(header), *rows, ""]


def price_section(yahoo: dict[str, Json]) -> list[str]:
    """Question 1: what the price source says about each Canadian ticker."""
    rows = []
    for issuer, symbol, *_ in ISSUERS:
        m = yahoo[symbol]
        if "error" in m:
            rows.append(row(issuer, symbol, m, "", "", "", ""))
        else:
            name = m["longName"] or m["shortName"]
            rows.append(
                row(issuer, symbol, m["currency"], m["exchangeName"], m["fullExchangeName"], m["instrumentType"], name)
            )
    header = ("Issuer", "Symbol", "Currency", "Venue", "Full venue", "Type", "Name")
    return ["## 1. Price source: the Canadian ticker", "", *table(header, rows)]


def sec_section(listing: Json, agent: str) -> list[str]:
    """Questions 2 and 3: SEC list membership, annual form, standard and currency."""
    rows = []
    for issuer, symbol, us, *_ in ISSUERS:
        if "error" in listing:
            rows.append(row(issuer, listing))
            continue
        ca_in = "yes" if symbol.upper() in listing else "no"
        entry = listing.get(us.upper())
        if entry is None:
            rows.append(row(issuer, ca_in, "no"))
            continue
        head = (issuer, ca_in, "yes", entry["cik"], entry["name"], entry["exchange"])
        filer = safe(f"SEC filer {us}", lambda c=int(entry["cik"]): sec_filer(c, agent))
        if "error" in filer:
            rows.append(row(*head, filer))
        else:
            form = f"{cell(filer['annual_form'])} ({cell(filer['annual_filed'])})"
            rows.append(row(*head, form, filer["taxonomies"], filer["assets_units"]))
    header = (
        "Issuer",
        "Canadian ticker in SEC list",
        "US ticker in SEC list",
        "CIK",
        "SEC name",
        "SEC exchange",
        "Annual form (filed)",
        "Statement standard",
        "Statement currency",
    )
    return ["## 2 and 3. SEC list, annual form, standard and currency", "", *table(header, rows)]


def figi_section(figi: Json) -> list[str]:
    """Question 4: whether the two listings share a share-class FIGI."""
    rows = []
    for issuer, _, _, ca, us in ISSUERS:
        if "error" in figi:
            rows.append(row(issuer, figi))
            continue
        a, b = figi[(ca, "CT")], figi[(us, "US")]
        same = "yes" if a["share_class_figis"] and a["share_class_figis"] == b["share_class_figis"] else "no"
        rows.append(
            row(
                issuer,
                a["share_class_figis"] or a["warning"],
                b["share_class_figis"] or b["warning"],
                same,
                a["names"],
                b["names"],
            )
        )
    header = ("Issuer", "Canadian share-class FIGI", "US share-class FIGI", "Same", "Canadian names", "US names")
    return ["## 4. Share-class FIGI of the Canadian and US listings (OpenFIGI)", "", *table(header, rows)]


def names_section(yahoo: dict[str, Json], listing: Json, figi: Json) -> list[str]:
    """Question 6: how each source names the same company."""
    rows = []
    for issuer, symbol, us, ca, us_figi in ISSUERS:
        m = yahoo[symbol]
        price_name = m if "error" in m else m["longName"] or m["shortName"]
        sec_name = listing if "error" in listing else (listing.get(us.upper()) or {}).get("name")
        figi_ca = figi if "error" in figi else figi[(ca, "CT")]["names"]
        figi_us = figi if "error" in figi else figi[(us_figi, "US")]["names"]
        rows.append(row(issuer, price_name, sec_name, figi_ca, figi_us))
    header = ("Issuer", "Price source name", "SEC name", "OpenFIGI Canadian name", "OpenFIGI US name")
    return ["## 6. Names that differ between sources", "", *table(header, rows)]


def rate_section(boc: Json) -> list[str]:
    """The exchange-rate source: its series description, terms link and recent observations."""
    if "error" in boc:
        return ["## 7. Bank of Canada daily USD/CAD rate", "", cell(boc), ""]
    note = "Five most recent observations (each date is the rate's own date; no publication time is in the response):"
    fence = "```"
    return [
        "## 7. Bank of Canada daily USD/CAD rate",
        "",
        "Series detail:",
        "",
        f"{fence}json\n{json.dumps(boc['series'], indent=2, ensure_ascii=False)}\n{fence}",
        "",
        "Terms the service gives:",
        "",
        f"{fence}json\n{json.dumps(boc['terms'], indent=2, ensure_ascii=False)}\n{fence}",
        "",
        note,
        "",
        f"{fence}json\n{json.dumps(boc['recent'], indent=2, ensure_ascii=False)}\n{fence}",
        "",
    ]


def render(agent: str) -> str:
    """Make every capture and return the evidence document."""
    yahoo = {symbol: safe(f"Yahoo {symbol}", lambda s=symbol: yahoo_meta(s, agent)) for _, symbol, *_ in ISSUERS}
    listing = safe("SEC ticker list", lambda: sec_list(agent))
    figi = safe("OpenFIGI", lambda: figis(agent))
    boc = safe("Bank of Canada", lambda: bank_of_canada(agent))
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    out = [
        "# CAN.0 — Captured evidence",
        "",
        f"Captured {stamp} by `scripts/can0_capture.py`.",
        "Protocol: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).",
        "",
        *price_section(yahoo),
        *sec_section(listing, agent),
        *figi_section(figi),
        *names_section(yahoo, listing, figi),
        *rate_section(boc),
        "## 5. Not captured by this script",
        "",
        "Question 5 (the identifier-override file and each strategy's outcome) needs the engine and is run by hand. "
        "The licence terms of each source, the survey of sources for companies that do not file with the SEC, "
        "and the verdicts are written by reading, not captured.",
        "",
    ]
    return "\n".join(out)


def main(argv: Sequence[str]) -> int:
    """Run the captures and write the evidence file named on the command line."""
    if len(argv) != 2:
        sys.stderr.write("usage: can0_capture.py OUTPUT.md (set CAN0_CONTACT first)\n")
        return 2
    contact = os.environ.get("CAN0_CONTACT", "").strip()
    if not contact:
        sys.stderr.write("CAN0_CONTACT is not set: SEC requires a contact in the User-Agent.\n")
        return 2
    document = render(f"investment-analysis-evidence-capture {contact}")
    Path(argv[1]).write_text(document, encoding="utf-8")
    failures = document.count("ERROR ") + document.count('"error"')
    sys.stderr.write(f"wrote {argv[1]}; {failures} captures failed\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
