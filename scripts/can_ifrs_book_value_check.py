"""Resolve only the book value per share of a ticker through the real SEC adapter, and print every step.

Standard library plus this project, read-only, and meant for a machine with network access:

    CAN_CONTACT="Your Name your-email@example.com" python -m scripts.can_ifrs_book_value_check TD [AS_OF_DATE]

The Graham Number needs earnings per share as well, which some filers do not give; this check isolates the book value
input. It prints the status, the reason and, when the book value resolves, the value, the currency, the period and each
component with the line it came from. The contact is sent only to SEC and is never printed.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter


def main() -> int:
    """Print the book value resolution; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) not in {2, 3} or "@" not in contact or " " not in contact:
        sys.stderr.write(
            "CAN_CONTACT must be a name and an email address; arguments are a ticker and an optional date.\n"
        )
        return 2
    ticker = sys.argv[1].upper()
    as_of = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=UTC) if len(sys.argv) == 3 else None
    adapter = SecEdgarFinancialFactsAdapter(user_agent=f"investment-analysis-engine diagnostic {contact}")
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=ticker,
        field_name=FinancialField.BVPS,
        provider_id=SEC_PROVIDER_ID,
        as_of=as_of,
    )
    snapshot = adapter.create_analysis_snapshot(subject_id=ticker, as_of=as_of)
    anchor = snapshot.latest_annual_accession
    sys.stdout.write(
        f"anchor: {anchor} form {snapshot.filing_forms.get(anchor or '')} "
        f"report date {snapshot.report_dates.get(anchor or '')} taxonomies "
        f"{sorted(snapshot.accession_taxonomies.get(anchor or '', ()))} chosen {snapshot.taxonomy}\n"
        f"anchor notes: {snapshot.anchor_without_facts_message} | {snapshot.after_boundary_message} "
        f"| {snapshot.anchor_search_message}\n"
    )
    eligible = snapshot.eligible_annual_accessions
    sys.stdout.write(
        f"eligible annual filings {len(eligible)}, with facts "
        f"{sum(1 for item in eligible if item in snapshot.accession_taxonomies)}; newest {list(eligible[:3])}\n"
    )
    with adapter.analysis_scope(subject_id=ticker, provider_id=SEC_PROVIDER_ID, as_of=as_of):
        result = InputResolver(adapter, clock=utc_now).resolve_bvps(request, use_cache=False)
    sys.stdout.write(f"{ticker} book value per share: {result.status.value}\n")
    if result.reason:
        sys.stdout.write(f"reason: {result.reason} (code {result.reason_code})\n")
    value = result.resolved_input
    if result.status is CalculationStatus.OK and value is not None:
        sys.stdout.write(f"value: {value.value:.4f} {value.currency}, period end {value.observation_period_end}\n")
        for component in value.lineage.components if value.lineage else ():
            sys.stdout.write(
                f"  {component.field_name}: {component.value} {component.currency or ''} "
                f"from {component.provider_field}; {'; '.join(component.notes)}\n"
            )
    for event in result.resolution_trace.events if result.resolution_trace else ():
        sys.stdout.write(f"trace: {event.field_name} {event.stage.value} {event.outcome.value}: {event.message}\n")
    return 0 if result.status is CalculationStatus.OK else 1


if __name__ == "__main__":
    raise SystemExit(main())
