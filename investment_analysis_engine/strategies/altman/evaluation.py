"""The Altman Z-Score strategy's fixture composition for the evaluation tier."""

from datetime import date
from typing import Final

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.production import ProductionFinancialFactsProvider
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.market_data import SplitAdjustedHistory
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CoverListingRequest,
    CoverUnavailableReason,
    ListingResolution,
)
from investment_analysis_engine.evaluation.fixture_context import FixtureContext, FixtureRequirement, selected_variant
from investment_analysis_engine.evaluation.fixtures.sec_edgar_statements import (
    ALTMAN_STATEMENTS_FIXTURE_IDS,
    fixture_statements_adapter,
)
from investment_analysis_engine.strategies.altman.analyzer import AltmanAnalyzer, MarketCapDependencies
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.altman.tool import AltmanToolDependencies

FIXTURE_IDS: Final = ALTMAN_STATEMENTS_FIXTURE_IDS
REQUIREMENT: Final = FixtureRequirement(FIXTURE_IDS, "Altman Z-Score statements", etf_profile_exempt=True)
"""The strategy reads captured statements; affirmative ETF profile evidence for the ticker stands in for them."""

SAMPLE_SELECTION: Final = AltmanSelection()
"""A valid persisted selection of the strategy's reviewed case: it has no required field."""


class _NoSplitHistory:
    """The split history of a fixture that holds no prices: every request is a ``no_data`` failure.

    The captured issuers are all scored by Z'' or refused, so no run reaches a price. The stand-in keeps a run that
    would need one deterministic and offline.
    """

    def fetch_split_adjusted_history(
        self,
        ticker: str,  # noqa: ARG002
        start_date: str,  # noqa: ARG002
        *,
        use_cache: bool,  # noqa: ARG002
        adjusted_on: date | None = None,  # noqa: ARG002
        as_of: date | None = None,  # noqa: ARG002
    ) -> SplitAdjustedHistory:
        """Raise the failure of a fixture without prices."""
        raise DataFetchError(
            "The fixture holds no prices.", kind=ProviderFailureKind.NO_DATA, provider_id="fixture_market"
        )


class _NoCoverListing:
    """The cover listing of a fixture that holds no cover pages."""

    def resolve_cover_listing(self, request: CoverListingRequest) -> ListingResolution:  # noqa: ARG002
        """Return the reason no cover was read."""
        return ListingResolution(reason=CoverUnavailableReason.COVER_MISSING)


def compose(context: FixtureContext) -> AltmanToolDependencies:
    """Build the strategy's dependencies: the real SEC adapter over the captured statements of the selected issuer.

    The adapter is the analyzer's resolver provider (through the production provider) and its as-filed SIC source. A
    case that selected no statements, such as an ETF case, gets the first captured issuer, which its profile makes
    unreachable.
    """
    fixture_id = selected_variant(context.fixture_ids, FIXTURE_IDS, label="Altman Z-Score statements")
    adapter = fixture_statements_adapter(fixture_id or min(FIXTURE_IDS), clock_at=context.clock_at)
    provider = ProductionFinancialFactsProvider(sec_edgar=adapter)
    resolver = InputResolver(provider, clock=lambda: context.clock_at)
    return AltmanToolDependencies(
        analyzer=AltmanAnalyzer(
            resolver, adapter, MarketCapDependencies(resolver, _NoSplitHistory(), _NoCoverListing())
        )
    )
