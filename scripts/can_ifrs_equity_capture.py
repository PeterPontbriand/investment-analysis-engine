"""Capture every share-class equity fact of three IFRS filers at their latest year-end, in full.

Standard library only, read-only, and meant for a machine with network access:

    CAN_CONTACT="Your Name your-email@example.com" python -m scripts.can_ifrs_equity_capture OUTPUT.md

It reads the XBRL instance of the newest original annual filing of Nutrien, Toronto-Dominion Bank and Royal Bank of
Canada (structured data the filing carries; nothing is read from free-form pages). Unlike ``can_bv_capture``, nothing
is cut at a row limit, repeated facts are listed once, and each unit is shown as its measure (for example
``iso4217:CAD``), so the equity arithmetic of each class can be checked line by line. The contact is sent only to SEC
and is never written to the output.
"""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from scripts.can_bv_capture import contexts_of, fetch, instance_name, local, newest_annual

ISSUERS = (
    ("Nutrien", 1725964),
    ("Toronto-Dominion Bank", 947263),
    ("Royal Bank of Canada", 1000275),
)
CONCEPTS = re.compile(
    r"^(Equity|EquityAttributableToOwnersOfParent|IssuedCapital\w*|NumberOfShares\w*|RetainedEarnings|"
    r"ShareCapital\w*|Treasury\w*|\w*Preferen\w+|\w*OtherEquity\w*|\w*OrdinaryShares\w*|"
    r"EntityCommonStockSharesOutstanding|DocumentPeriodEndDate)$",
    re.IGNORECASE,
)
NUMBER = re.compile(r"^-?[\d.]+$")


def units_of(root: ET.Element) -> dict[str, str]:
    """Return each unit id with its measure text (a divide shows as numerator/denominator)."""
    result: dict[str, str] = {}
    for unit in root.iter():
        if local(unit.tag) == "unit":
            result[unit.get("id", "")] = "/".join(
                (m.text or "").strip() for m in unit.iter() if local(m.tag) == "measure"
            )
    return result


def describe(name: str, cik: int, agent: str) -> str:
    """Return the Markdown section for one issuer."""
    submissions = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", agent))
    lines = [f"## {name} (CIK {cik})", ""]
    filing = newest_annual(submissions)
    if filing is None:
        return "\n".join([*lines, "No original annual filing in the recent block.", ""])
    folder = f"https://www.sec.gov/Archives/edgar/data/{cik}/{filing['accession'].replace('-', '')}"
    file_name = instance_name(json.loads(fetch(f"{folder}/index.json", agent)))
    lines.append(
        f"Filing {filing['accession']}, form {filing['form']}, filed {filing['filed']}, report {filing['report']}."
    )
    if file_name is None:
        return "\n".join([*lines, "", "The filing has no XBRL instance file.", ""])
    root = ET.fromstring(fetch(f"{folder}/{file_name}", agent))  # noqa: S314 - SEC's own filing
    contexts, units = contexts_of(root), units_of(root)
    rows: set[tuple[str, str, str, str, str]] = set()
    for element in root.iter():
        concept, context_id, text = local(element.tag), element.get("contextRef"), (element.text or "").strip()
        if (
            context_id is None
            or not CONCEPTS.match(concept)
            or not (NUMBER.match(text) or concept == "DocumentPeriodEndDate")
        ):
            continue
        period, dims = contexts.get(context_id, ("", ""))
        rows.add((concept, period, dims or "none", units.get(element.get("unitRef", ""), ""), text))
    instants = sorted({row[1] for row in rows if row[1] and "/" not in row[1]})
    keep = set(instants[-2:])
    shown = sorted(row for row in rows if row[1] in keep or row[0] == "DocumentPeriodEndDate")
    lines += ["", f"Instance file {file_name}; {len(shown)} distinct facts at {', '.join(sorted(keep))}.", ""]
    lines += ["| Concept | Period | Dimensions | Unit | Value |", "| :--- | :--- | :--- | :--- | :--- |"]
    lines += [f"| {c} | {p} | {d} | {u} | {v} |" for c, p, d, u, v in shown]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """Write the report; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) != 2 or "@" not in contact or " " not in contact:
        sys.stderr.write("CAN_CONTACT must be a name and an email address, and one output path is required.\n")
        return 2
    agent = f"investment-analysis-engine diagnostic {contact}"
    sections = ["# IFRS share-class equity facts in full", "", f"Captured {date.today().isoformat()}.", ""]
    for name, cik in ISSUERS:
        try:
            sections.append(describe(name, cik, agent))
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            sections.append(f"## {name} (CIK {cik})\n\nError: {type(error).__name__}: {error}\n")
    Path(sys.argv[1]).write_text("\n".join(sections), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
