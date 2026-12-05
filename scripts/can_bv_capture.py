"""Capture how filings state share-class equity and preferred stock, and write the findings as Markdown.

Standard library only, read-only, and meant for a machine with network access:

    CAN_CONTACT="Your Name your-email@example.com" python scripts/can_bv_capture.py OUTPUT.md

For each issuer it reads the XBRL instance of the newest original annual filing (a structured file that the filing
itself carries) and lists the facts whose concept names equity, share counts or preferred and preference shares, with
the dimensions that say which share class each fact belongs to. Nothing is read from the free-form pages of a
filing. The contact is sent only to SEC and is never written to the output.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Any

ISSUERS = (
    ("Nutrien", 1725964, "IFRS"),
    ("TELUS", 868675, "IFRS"),
    ("Toronto-Dominion Bank", 947263, "IFRS"),
    ("Royal Bank of Canada", 1000275, "IFRS"),
    ("Brookfield Corporation", 1001085, "IFRS"),
    ("Teck Resources", 886986, "IFRS"),
    ("Novo Nordisk", 353278, "IFRS"),
    ("Microsoft", 789019, "no preferred tag"),
    ("Apple", 320193, "no preferred tag"),
    ("Costco", 909832, "no preferred tag"),
    ("JPMorgan Chase", 19617, "control with preferred stock"),
    ("Duke Energy", 1326160, "control with preferred stock"),
)
ANNUAL_ORIGINALS = frozenset({"10-K", "20-F", "40-F"})
KEYWORDS = re.compile(
    r"Preferred|Preference|^(Equity|StockholdersEquity|EquityAttributable)|SharesOutstanding|SharesIssued|"
    r"NumberOfShares|CommonStockValue|CommonStockShares|OrdinaryShares|ShareCapital|IssuedCapital|"
    r"CommonSharesIssued|TreasuryShares",
    re.IGNORECASE,
)
EXCLUDED = re.compile(
    r"EquityMethod|EquitySecurities|EquityInstruments|Dividends|Dilutive|Authorized|PerShare", re.IGNORECASE
)
NUMBER = re.compile(r"^-?[\d.]+$")
SKIP_FILES = re.compile(r"(_cal|_def|_lab|_pre|_ref)\.xml$|FilingSummary|^R\d+\.xml$", re.IGNORECASE)
MAX_ROWS = 160
Json = Any


def fetch(url: str, agent: str) -> bytes:
    """Return the bytes a URL serves, pausing so SEC's rate limit is respected."""
    request = urllib.request.Request(url, headers={"User-Agent": agent})  # noqa: S310
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        payload: bytes = response.read()
    time.sleep(1.0)
    return payload


def newest_annual(submissions: Json) -> dict[str, str] | None:
    """Return the newest original annual filing of the recent block, or None."""
    block = submissions["filings"]["recent"]
    rows = [
        {"accession": a, "form": f, "filed": d, "report": r}
        for a, f, d, r in zip(
            block["accessionNumber"], block["form"], block["filingDate"], block["reportDate"], strict=True
        )
        if f in ANNUAL_ORIGINALS
    ]
    return max(rows, key=lambda row: row["filed"]) if rows else None


def instance_name(index: Json) -> str | None:
    """Return the name of the XBRL instance among a filing's files, preferring the inline-extracted one."""
    names = [item["name"] for item in index["directory"]["item"] if item["name"].lower().endswith(".xml")]
    names = [name for name in names if not SKIP_FILES.search(name)]
    inline = [name for name in names if name.endswith("_htm.xml")]
    chosen = inline or names
    return str(chosen[0]) if chosen else None


def local(tag: str) -> str:
    """Return the local name of an XML tag."""
    return tag.rsplit("}", 1)[-1]


def contexts_of(root: ET.Element) -> dict[str, tuple[str, str]]:
    """Return each context id with its period text and its dimensions text."""
    result: dict[str, tuple[str, str]] = {}
    for context in root.iter():
        if local(context.tag) != "context":
            continue
        period, dims = "", []
        for node in context.iter():
            name = local(node.tag)
            if name == "instant" and node.text:
                period = node.text.strip()
            elif name == "startDate" and node.text:
                period = node.text.strip() + "/"
            elif name == "endDate" and node.text:
                period += node.text.strip()
            elif name == "explicitMember":
                dims.append(f"{node.get('dimension')}={(node.text or '').strip()}")
            elif name == "typedMember":
                dims.append(f"{node.get('dimension')}=(typed)")
        result[context.get("id", "")] = (period, "; ".join(dims))
    return result


def describe(name: str, cik: int, group: str, agent: str) -> str:
    """Return the Markdown section for one issuer."""
    padded = f"{cik:010d}"
    submissions = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{padded}.json", agent))
    lines = [f"## {name} (CIK {cik}; {group})", ""]
    filing = newest_annual(submissions)
    if filing is None:
        return "\n".join([*lines, "No original annual filing in the recent block.", ""])
    folder = f"https://www.sec.gov/Archives/edgar/data/{cik}/{filing['accession'].replace('-', '')}"
    lines.append(
        f"Filing {filing['accession']}, form {filing['form']}, filed {filing['filed']}, report {filing['report']}."
    )
    file_name = instance_name(json.loads(fetch(f"{folder}/index.json", agent)))
    if file_name is None:
        return "\n".join([*lines, "", "The filing has no XBRL instance file.", ""])
    root = ET.fromstring(fetch(f"{folder}/{file_name}", agent))  # noqa: S314 - SEC's own filing
    contexts = contexts_of(root)
    rows: list[tuple[str, str, str, str, str]] = []
    for element in root.iter():
        concept = local(element.tag)
        context_id = element.get("contextRef")
        text = (element.text or "").strip()
        if context_id is None or not KEYWORDS.search(concept) or EXCLUDED.search(concept) or not NUMBER.match(text):
            continue
        period, dims = contexts.get(context_id, ("", ""))
        rows.append((concept, period, dims or "none", element.get("unitRef", ""), text))
    instants = sorted({row[1] for row in rows if "/" not in row[1]})
    latest = instants[-2:]
    rows = [row for row in rows if row[1] in latest]
    rows.sort(key=lambda row: (row[0], row[1], row[2]))
    lines += [
        "",
        f"Instance file {file_name}; {len(rows)} matching numeric facts at the instants {', '.join(latest)}.",
        f"The first {MAX_ROWS} are shown.",
        "",
    ]
    lines.append("| Concept | Period | Dimensions (share class and others) | Unit | Value |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    lines += [f"| {c} | {p} | {d} | {u} | {v} |" for c, p, d, u, v in rows[:MAX_ROWS]]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """Write the report; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) != 2 or "@" not in contact or " " not in contact:
        print("CAN_CONTACT must be a name and an email address, and one output path is required.", file=sys.stderr)
        return 2
    agent = f"investment-analysis-engine diagnostic {contact}"
    sections = ["# Share-class equity and preferred stock evidence", "", f"Captured {date.today().isoformat()}.", ""]
    for name, cik, group in ISSUERS:
        try:
            sections.append(describe(name, cik, group, agent))
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            sections.append(f"## {name} (CIK {cik})\n\nError: {type(error).__name__}: {error}\n")
    Path(sys.argv[1]).write_text("\n".join(sections), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
