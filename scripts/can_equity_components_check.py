"""Show which balance-sheet equity lines SEC Company Facts holds for a few US filers, and whether they add up.

Standard library only, read-only, and meant for a machine with network access:

    CAN_CONTACT="Your Name your-email@example.com" python scripts/can_equity_components_check.py OUTPUT.md

For each issuer it fetches the Company Facts document and, at the newest fiscal year-end that the filer's annual
reports state total stockholders' equity for, lists the instant facts of the equity-related us-gaap concepts (Company
Facts carries no dimensional facts, so every fact listed has none). It then adds the lines that stand for common
stock, additional paid-in capital, retained earnings, accumulated other comprehensive income and treasury stock, and
shows the difference from total stockholders' equity. Nothing in the output is a full payload. The contact is sent only
to SEC and is never written to the output.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

ISSUERS = (
    ("Microsoft", 789019),
    ("Apple", 320193),
    ("Costco", 909832),
    ("JPMorgan Chase", 19617),
    ("Duke Energy", 1326160),
)
ANNUAL_FORMS = frozenset({"10-K", "10-K/A"})
EQUITY_WORDS = (
    "StockholdersEquity",
    "CommonStock",
    "PaidInCapital",
    "RetainedEarnings",
    "AccumulatedOtherComprehensive",
    "TreasuryStock",
    "Preferred",
    "Preference",
    "ESOP",
    "NoncontrollingInterest",
    "MinorityInterest",
)
ADDED = (
    "CommonStockValue",
    "CommonStocksIncludingAdditionalPaidInCapital",
    "CommonStockValueIncludingAdditionalPaidInCapital",
    "AdditionalPaidInCapital",
    "AdditionalPaidInCapitalCommonStock",
    "RetainedEarningsAccumulatedDeficit",
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax",
)
SUBTRACTED = ("TreasuryStockValue", "TreasuryStockCommonValue")
Json = Any


def fetch(url: str, agent: str) -> Json:
    """Return the JSON a URL serves, pausing so SEC's rate limit is respected."""
    request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
        payload: Json = json.load(response)
    time.sleep(1.0)
    return payload


def instants_at(concept: Json, end: str) -> list[dict[str, Any]]:
    """Return the annual-report instant facts of one concept at a period end, newest filing first."""
    rows = [
        row
        for rows_for_unit in concept.get("units", {}).values()
        for row in rows_for_unit
        if row.get("end") == end and "start" not in row and row.get("form") in ANNUAL_FORMS
    ]
    return sorted(rows, key=lambda row: str(row.get("filed")), reverse=True)


def newest_equity_end(facts: Json) -> str | None:
    """Return the newest period end of total stockholders' equity in an annual report."""
    concept = facts.get("us-gaap", {}).get("StockholdersEquity")
    if concept is None:
        return None
    ends = [
        row["end"]
        for rows in concept.get("units", {}).values()
        for row in rows
        if "start" not in row and row.get("form") in ANNUAL_FORMS
    ]
    return max(ends) if ends else None


def describe(name: str, cik: int, agent: str) -> str:
    """Return the Markdown section of one issuer."""
    document = fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", agent)
    facts = document["facts"]
    end = newest_equity_end(facts)
    lines = [f"## {name} (CIK {cik})", ""]
    if end is None:
        lines.append("No annual instant fact of StockholdersEquity.")
        return "\n".join(lines) + "\n"
    lines += [f"Newest annual year-end with StockholdersEquity: {end}.", ""]
    lines += ["| Concept | Value | Form | Accession | Filed |", "| :--- | :--- | :--- | :--- | :--- |"]
    values: dict[str, int | float] = {}
    for concept_name, concept in sorted(facts.get("us-gaap", {}).items()):
        if not any(word in concept_name for word in EQUITY_WORDS):
            continue
        rows = instants_at(concept, end)
        if not rows:
            continue
        row = rows[0]
        values[concept_name] = row["val"]
        lines.append(f"| {concept_name} | {row['val']} | {row['form']} | {row['accn']} | {row['filed']} |")
    total = values.get("StockholdersEquity")
    present_added = [key for key in ADDED if key in values]
    present_subtracted = [key for key in SUBTRACTED if key in values]
    lines += [
        "",
        f"Lines added: {', '.join(present_added) or 'none'}.",
        f"Lines subtracted: {', '.join(present_subtracted) or 'none'}.",
    ]
    if total is not None:
        added = sum(values[key] for key in present_added)
        subtracted = sum(values[key] for key in present_subtracted)
        lines.append(f"Total stockholders' equity: {total}.")
        lines.append(
            f"Sum with treasury stock subtracted: {added - subtracted}; difference {total - (added - subtracted)}."
        )
        lines.append(f"Sum with treasury stock added: {added + subtracted}; difference {total - (added + subtracted)}.")
    return "\n".join(lines) + "\n"


def main() -> int:
    """Write the report; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) != 2 or "@" not in contact or " " not in contact:
        sys.stderr.write("CAN_CONTACT must be a name and an email address, and one output path is required.\n")
        return 2
    agent = f"investment-analysis-engine diagnostic {contact}"
    sections = ["# Equity lines in SEC Company Facts", "", f"Captured {date.today().isoformat()}.", ""]
    for name, cik in ISSUERS:
        try:
            sections.append(describe(name, cik, agent))
        except (OSError, ValueError, KeyError) as error:
            sections.append(f"## {name} (CIK {cik})\n\nError: {type(error).__name__}: {error}\n")
    output = Path(sys.argv[1])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(sections), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
