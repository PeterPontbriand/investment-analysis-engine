"""Save the XBRL instance of a filer's anchor annual filing and print how the book value reader judges it.

Standard library plus this project, read-only, and meant for a machine with network access:

    CAN_CONTACT="Your Name your-email@example.com" \
        python -m scripts.can_ifrs_instance_save TD OUTPUT_FOLDER [AS_OF_DATE]

It prints the anchor filing, the instance's size and the reader's verdict (the evidence, or the named refusal), and
writes the instance to OUTPUT_FOLDER so a refusal can be studied offline. The contact is sent only to SEC and is never
printed.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.filing_instance import (
    fetch_instance_text,
    filing_folder_url,
    instance_file_name,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SecEdgarFinancialFactsAdapter
from investment_analysis_engine.data.sec_edgar.ifrs_equity_instance import (
    parse_ifrs_equity,
)


def main() -> int:
    """Save and judge one instance; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) not in {3, 4} or "@" not in contact or " " not in contact:
        sys.stderr.write(
            "CAN_CONTACT must be a name and an email address; arguments are a ticker, a folder and an optional date.\n"
        )
        return 2
    ticker = sys.argv[1].upper()
    folder = Path(sys.argv[2])
    as_of = datetime.fromisoformat(sys.argv[3]).replace(tzinfo=UTC) if len(sys.argv) == 4 else None
    user_agent = f"investment-analysis-engine diagnostic {contact}"
    adapter = SecEdgarFinancialFactsAdapter(user_agent=user_agent)
    snapshot = adapter.create_analysis_snapshot(subject_id=ticker, as_of=as_of)
    accession = snapshot.latest_annual_accession
    if accession is None or snapshot.cik is None:
        sys.stdout.write("no anchor filing\n")
        return 1
    headers = {"User-Agent": user_agent}
    policy = FilingReaderPolicy()
    base = filing_folder_url(snapshot.cik, accession)
    index_text = fetch_instance_text(
        f"{base}/index.json",
        headers=headers,
        policy=policy,
        not_found=ProviderFailureKind.NO_DATA,
        provider_id="sec_edgar",
    )
    name = instance_file_name(index_text)
    sys.stdout.write(f"anchor {accession}, instance file {name}\n")
    if name is None:
        return 1
    text = fetch_instance_text(
        f"{base}/{name}", headers=headers, policy=policy, not_found=ProviderFailureKind.NO_DATA, provider_id="sec_edgar"
    )
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{ticker}-{accession}.xml"
    target.write_text(text, encoding="utf-8")
    sys.stdout.write(f"saved {len(text.encode('utf-8'))} bytes to {target}\n")
    verdict = parse_ifrs_equity(text.encode("utf-8"))
    sys.stdout.write(f"verdict: {verdict}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
