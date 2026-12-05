"""Explain why SEC filers show no earnings, cash flow or net income, and write the findings as Markdown.

Standard library only, read-only, and meant for a machine with network access:

    CAN_CONTACT="a contact address for SEC's fair-access rule" python scripts/can_coverage_diagnose.py OUTPUT.md

For each issuer it fetches the submissions and Company Facts documents and reports, without interpreting them: the
newest annual filings with the taxonomy namespaces each one tags in Company Facts, and for every income-statement,
earnings-per-share and operating-cash-flow concept of either taxonomy the units, forms, fiscal-period labels, durations
and newest period ends of its annual observations. Nothing in the output is a full payload. The contact is sent only to
SEC and is never written to the output.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

ISSUERS = (
    ("Nutrien", 1725964),
    ("Toronto-Dominion Bank", 947263),
    ("Royal Bank of Canada", 1000275),
    ("Enbridge", 895728),
    ("Canadian National Railway", 16868),
    ("TELUS", 868675),
    ("Shopify", 1594805),
    ("Canadian Pacific Kansas City", 16875),
    ("Brookfield Corporation", 1001085),
    ("Teck Resources", 886986),
)
ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"})
NAME_WORDS = ("EarningsPerShare", "EarningsLossPerShare", "NetIncome", "ProfitLoss", "OperatingActivities", "Revenue")
NEWEST_FILINGS = 8
Json = Any


def fetch(url: str, agent: str) -> Json:
    """Return the JSON a URL serves, pausing so SEC's rate limit is respected."""
    request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
        payload: Json = json.load(response)
    time.sleep(1.0)
    return payload


def recent_filings(submissions: Json) -> list[dict[str, str]]:
    """Return the annual filings of the recent block, newest first."""
    block = submissions["filings"]["recent"]
    keys = ("accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "primaryDocument")
    rows = [dict(zip(keys, values, strict=True)) for values in zip(*(block[key] for key in keys), strict=True)]
    annual = [row for row in rows if row["form"] in ANNUAL_FORMS]
    return sorted(annual, key=lambda row: row["acceptanceDateTime"], reverse=True)


def accession_namespaces(facts: Json) -> dict[str, set[str]]:
    """Return the taxonomy namespaces each accession has facts in, as the engine reads them."""
    found: dict[str, set[str]] = defaultdict(set)
    for namespace in ("us-gaap", "ifrs-full"):
        for concept in facts.get(namespace, {}).values():
            for observations in concept.get("units", {}).values():
                for observation in observations:
                    found[observation["accn"]].add(namespace)
    return found


def duration_days(observation: dict[str, Any]) -> int | None:
    """Return the inclusive length of a duration observation in days, or None for an instant."""
    if "start" not in observation:
        return None
    return (date.fromisoformat(observation["end"]) - date.fromisoformat(observation["start"])).days + 1


def concept_rows(facts: Json, namespace: str) -> list[str]:
    """Summarize the annual observations of every concept whose name holds one of the NAME_WORDS."""
    rows: list[str] = []
    for name, concept in sorted(facts.get(namespace, {}).items()):
        if not any(word in name for word in NAME_WORDS):
            continue
        for unit, observations in sorted(concept.get("units", {}).items()):
            annual = [o for o in observations if o.get("form") in ANNUAL_FORMS]
            if not annual:
                continue
            full_years = [o for o in annual if (duration_days(o) or 0) in range(335, 396)]
            periods = sorted({o.get("fp", "") for o in annual})
            forms = sorted({o["form"] for o in annual})
            newest = max((o["end"] for o in annual), default="")
            newest_full = max((o["end"] for o in full_years), default="none")
            distinct_years = len({o["end"] for o in full_years if o.get("fp") == "FY"})
            rows.append(
                f"| {namespace}:{name} | {unit} | {', '.join(forms)} | {', '.join(p or '-' for p in periods)} | "
                f"{len(annual)} | {distinct_years} | {newest_full} | {newest} |"
            )
    return rows


def describe(name: str, cik: int, agent: str) -> str:
    """Return the Markdown section for one issuer."""
    padded = f"{cik:010d}"
    submissions = fetch(f"https://data.sec.gov/submissions/CIK{padded}.json", agent)
    payload = fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json", agent)
    facts = payload.get("facts", {})
    namespaces = accession_namespaces(facts)
    lines = [f"## {name} (CIK {cik})", ""]
    lines.append(f"Namespaces in Company Facts: {', '.join(sorted(facts))}.")
    lines += ["", f"Newest {NEWEST_FILINGS} annual filings in the recent block (newest accepted first):", ""]
    lines.append("| Accession | Form | Filed | Report date | Namespaces with facts for this accession |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for row in recent_filings(submissions)[:NEWEST_FILINGS]:
        found = ", ".join(sorted(namespaces.get(row["accessionNumber"], set()))) or "none"
        lines.append(
            f"| {row['accessionNumber']} | {row['form']} | {row['filingDate']} | {row['reportDate']} | {found} |"
        )
    lines += ["", "Concepts (annual-form observations only):", ""]
    lines.append(
        "| Concept | Unit | Forms | fp values | Annual obs | FY years (335-395 d) | Newest full year end | Newest end |"
    )
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
    for namespace in ("us-gaap", "ifrs-full"):
        lines += concept_rows(facts, namespace)
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """Write the report; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) != 2 or "@" not in contact or " " not in contact:
        print("CAN_CONTACT must be a name and an email address, and one output path is required.", file=sys.stderr)
        return 2
    agent = f"investment-analysis-engine diagnostic {contact}"
    sections = [
        "# Coverage diagnosis",
        "",
        f"Captured {date.today().isoformat()}. Read-only; values are SEC Company Facts.",
        "",
    ]
    for name, cik in ISSUERS:
        try:
            sections.append(describe(name, cik, agent))
        except (OSError, ValueError, KeyError) as error:
            sections.append(f"## {name} (CIK {cik})\n\nError: {type(error).__name__}: {error}\n")
    Path(sys.argv[1]).write_text("\n".join(sections), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
