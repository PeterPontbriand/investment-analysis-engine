"""Show what the engine's own SEC adapter does for one ticker and why it keeps or drops operating cash flow facts.

Read-only; run from the repository root with the project environment, with network access:

    $env:CAN_CONTACT = "Your Name your-email@example.com"
    uv run python scripts/can_engine_diagnose.py TU

The contact goes only to SEC and is never printed. The output names the filing the engine anchors on, the taxonomy of
each recent annual filing, and the operating cash flow and diluted EPS facts before and after the engine's checks.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime

from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar import financial_facts as ff

FIELDS = (FinancialField.OPERATING_CASH_FLOW,)
COUNTS = (3,)


def main() -> int:
    """Print the diagnosis; return a process exit code."""
    contact = os.environ.get("CAN_CONTACT", "").strip()
    if len(sys.argv) != 2 or "@" not in contact or " " not in contact:
        sys.stderr.write("CAN_CONTACT must be a name and an email address, and one ticker is required.\n")
        return 2
    ticker = sys.argv[1].upper()
    adapter = ff.SecEdgarFinancialFactsAdapter(user_agent=f"investment-analysis-engine diagnostic {contact}")
    now = datetime.now(UTC)
    snapshot = adapter.create_analysis_snapshot(subject_id=ticker, as_of=None)
    sys.stdout.write(f"ticker {ticker} cik {snapshot.cik} taxonomy {snapshot.taxonomy}\n")
    message = snapshot.anchor_without_facts_message
    sys.stdout.write(f"anchor {snapshot.latest_annual_accession} message {message}\n")
    for accession in snapshot.eligible_annual_accessions[:6]:
        namespaces = sorted(snapshot.accession_taxonomies.get(accession, ()))
        form = snapshot.filing_forms.get(accession)
        sys.stdout.write(
            f"  eligible {accession} {form} {snapshot.report_dates.get(accession)} namespaces {namespaces}\n"
        )
    request = FinancialFactRequest(
        FinancialSubjectKind.SECURITY,
        ticker,
        FinancialField.OPERATING_CASH_FLOW,
        ff.SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=3,
    )
    candidates = ff._annual_operating_cash_flow_candidates(
        snapshot.company_facts,
        request=request,
        cik=snapshot.cik or "",
        acceptance_by_accession=snapshot.acceptance_by_accession,
        retrieved_at=now,
        taxonomy=snapshot.taxonomy or "us-gaap",
    )
    eligible = ff._eligible_annual_candidates(candidates, request=request, now=now)
    sys.stdout.write(
        f"operating cash flow candidates before the engine checks: {len(candidates)}, eligible: {len(eligible)}\n"
    )
    for fact in eligible:
        accession = ff._note_value(fact.notes, "accession") or ""
        namespaces = sorted(snapshot.accession_taxonomies.get(accession, ()))
        sys.stdout.write(f"  eligible fact {fact.observation_period_end} {accession} namespaces {namespaces}\n")
    for field in FIELDS:
        for count in COUNTS:
            request = FinancialFactRequest(
                FinancialSubjectKind.SECURITY,
                ticker,
                field,
                ff.SEC_PROVIDER_ID,
                basis="fiscal_year",
                observation_count=count,
            )
            with adapter.analysis_scope(subject_id=ticker, provider_id=ff.SEC_PROVIDER_ID, as_of=None):
                try:
                    facts = adapter.fetch_annual_series(request, effective_as_of=now).facts
                    outcome = f"{len(facts)} facts, years {sorted({f.fiscal_year for f in facts if f.fiscal_year})}"
                except Exception as error:  # noqa: BLE001 - a diagnostic reports every failure
                    outcome = f"{type(error).__name__}: {error}"
            sys.stdout.write(f"{field.name} count {count}: {outcome}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
