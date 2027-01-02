"""SEC EDGAR adapter for annual diluted EPS and BVPS derivation components."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum
from functools import partial
from types import MappingProxyType
from typing import NamedTuple, Protocol, cast, runtime_checkable
from zoneinfo import ZoneInfo

from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import (
    ANNUAL_PERIOD_FIELDS,
    COVER_PAGE_BASIS,
    EARLIER_COMPANY_CIK_NOTE,
    EARLIER_COMPANY_NOTE,
    PREFERRED_ARREARS_NOTE,
    PREFERRED_CLASSES_NOTE,
    READ_FROM_FILING_NOTE,
    SHARE_COUNT_SERIES_FIELD,
    UNESTABLISHED_INTANGIBLE_AMOUNT_MESSAGE,
    UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE,
    AnnualSeriesFacts,
    FactsNotAvailableAsOf,
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
    FinancialUnit,
    InstantAbsence,
    InstantAbsenceReason,
    InstantSeriesFacts,
    InstantSeriesRequest,
    ProviderAmountSource,
    ProviderFact,
    ProviderShareSource,
    UnestablishedIntangibleAmountError,
    UnestablishedPreferredAmountError,
    UnprovenCommonShareError,
    UnsupportedMappingError,
)
from investment_analysis_engine.data.financial.provenance import (
    AccountingScope,
    CapitalExpenditureSign,
    FinancialSubjectKind,
    PeriodKind,
)
from investment_analysis_engine.data.http_json import JsonFetcher, fetch_json
from investment_analysis_engine.data.listing_link import (
    InMemoryListingLinkStore,
    ListingLinkOutcome,
    ListingLinkRecord,
    ListingLinkStore,
    ListingLookup,
    ListingSource,
    is_fresh,
    venue_request,
)
from investment_analysis_engine.data.provider_failure import failure_record
from investment_analysis_engine.data.request_limiter import RequestLimiter, limited
from investment_analysis_engine.data.sec_edgar.annual_series import annual_concepts, select_annual_period_facts
from investment_analysis_engine.data.sec_edgar.common_class_shares_instance import (
    ClassShareCount,
    read_class_shares_at,
    read_cover_class_shares,
)
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CommonShareFinding,
    CoverFetcher,
    CoverListingRequest,
    CoverReaderPolicy,
    CoverUnavailableReason,
    ListingResolution,
    SecurityKind,
    cover_url,
    fetch_anchor_cover,
    fetch_cover,
    read_common_share_finding,
    read_cover_listing,
    read_renamed_listing,
)
from investment_analysis_engine.data.sec_edgar.earlier_company import (
    QUARTERLY_FORM,
    EarlierCompany,
    candidate_ciks,
    states_the_same_year_end,
)
from investment_analysis_engine.data.sec_edgar.filing_document import (
    FilingFetcher,
    FilingHeaderFetcher,
    FilingHeaderPolicy,
    FilingReaderPolicy,
    fetch_filing,
    fetch_filing_header,
    filing_header_url,
    filing_url,
)
from investment_analysis_engine.data.sec_edgar.filing_facts import (
    FilingFacts,
    FilingFactsStore,
    FilingReference,
    InMemoryFilingFactsStore,
    add_filing_facts,
    read_filing_facts,
)
from investment_analysis_engine.data.sec_edgar.filing_header import (
    AsFiledSicResolution,
    SicUnavailableReason,
    parse_filing_header,
)
from investment_analysis_engine.data.sec_edgar.filing_instance import (
    InstanceFetcher,
    fetch_instance_text,
    filing_folder_url,
    instance_file_name,
    parse_instance,
)
from investment_analysis_engine.data.sec_edgar.ifrs_equity_instance import (
    IfrsEquityEvidence,
    IfrsEquityRefusal,
    parse_ifrs_equity,
)
from investment_analysis_engine.data.sec_edgar.instant_series import (
    CLASS_SHARES_TRANSFORMATION,
    IFRS_SHARES_OUTSTANDING_CONCEPT,
    SEC_CLASS_COMMON_SHARES_FIELD,
    SEC_DERIVED_COMMON_SHARES_FIELD,
    SHARES_ISSUED_CONCEPT,
    TREASURY_SHARES_CONCEPT,
    US_GAAP_SHARES_OUTSTANDING_CONCEPT,
    InstantSource,
    points_to_outside_owners,
    select_instant_series,
)
from investment_analysis_engine.data.sec_edgar.intangible_assets import (
    IFRS_INTANGIBLES,
    US_GAAP_INTANGIBLES,
    IntangibleConcepts,
    intangible_parts,
)
from investment_analysis_engine.data.sec_edgar.preferred_equity_instance import (
    PREFERRED_AMOUNT_CONCEPTS,
    PREFERRED_LIQUIDATION_CONCEPT,
    PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT,
    PREFERRED_PLAIN_CONCEPT,
    PREFERRED_SHARE_COUNT_CONCEPTS,
    PREFERRED_WITH_PAID_IN_CONCEPTS,
    PreferredShareReading,
    names_preferred_shares,
    read_preferred_shares,
)
from investment_analysis_engine.data.sec_edgar.reporting_currency import drop_convenience_translations
from investment_analysis_engine.data.sec_edgar.security_unit import (
    LINKED_LISTING_MAPPING_ID,
    MAPPING_ID,
    UnitMappingError,
    parse_unit_document,
    source_accession,
    source_leaves,
)
from investment_analysis_engine.data.security_identity import SecurityIdentity, SecurityIdentityRequest
from investment_analysis_engine.data.security_unit import (
    SecurityUnitDocument,
    SecurityUnitEvidence,
    SecurityUnitKind,
    SecurityUnitProvenance,
    SecurityUnitRequest,
    SecurityUnitResolution,
    SecurityUnitResolutionReason,
)

SEC_PROVIDER_ID = "sec_edgar"
CIK_SOURCE_TICKER_FILE = "ticker_file"
CIK_SOURCE_OVERRIDE = "override"
CIK_SOURCE_FIGI_LINK = "figi_link"
CIK_SOURCE_NOTE = "cik_source"
LISTING_LINK_FIGI_NOTE = "listing_link_share_class_figi"
LISTING_LINK_US_TICKER_NOTE = "listing_link_us_ticker"
LISTING_LINK_RESOLVED_NOTE = "listing_link_resolved_at"
SEC_EPS_FIELD = "us-gaap:EarningsPerShareDiluted"
SEC_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD = "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding"
SEC_OPERATING_CASH_FLOW_FIELD = "us-gaap:NetCashProvidedByUsedInOperatingActivities"
SEC_CONTINUING_OPERATING_CASH_FLOW_FIELD = "us-gaap:NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"
"""Operating cash flow of continuing operations: read for a fiscal year that no filing states a total for."""
SEC_CAPITAL_EXPENDITURES_FIELD = "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment"
SEC_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD = "us-gaap:PaymentsToAcquireProductiveAssets"
SEC_OTHER_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD = "us-gaap:PaymentsToAcquireOtherProductiveAssets"
"""Capital expenditures of a filer whose newest fiscal year has neither of the two usual concepts."""
SEC_IFRS_EPS_FIELD = "ifrs-full:DilutedEarningsLossPerShare"
SEC_IFRS_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD = "ifrs-full:AdjustedWeightedAverageShares"
SEC_IFRS_OPERATING_CASH_FLOW_FIELD = "ifrs-full:CashFlowsFromUsedInOperatingActivities"
SEC_IFRS_CAPITAL_EXPENDITURES_FIELD = "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"
SEC_STOCKHOLDERS_EQUITY_FIELD = "us-gaap:StockholdersEquity"
# Stockholders' equity of a filing that tags only total equity: total equity less the noncontrolling interest the same
# filing states at the same date, a stated zero included.
_TOTAL_EQUITY_CONCEPT = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
_NONCONTROLLING_INTEREST_CONCEPT = "MinorityInterest"
SEC_DERIVED_STOCKHOLDERS_EQUITY_FIELD = (
    f"derived:us-gaap:{_TOTAL_EQUITY_CONCEPT}-us-gaap:{_NONCONTROLLING_INTEREST_CONCEPT}"
)
_STOCKHOLDERS_EQUITY_DERIVATION = "total equity including noncontrolling interest - noncontrolling interest"
SEC_COVER_PAGE_SHARES_FIELD = "dei:EntityCommonStockSharesOutstanding"
SEC_COVER_PAGE_CLASS_SHARES_FIELD = f"classes:{SEC_COVER_PAGE_SHARES_FIELD}"
"""The provider field of a cover-page share count added up from the counts of each share class."""
_IFRS_FULL = "ifrs-full"
# An IFRS filer states no preferred share count this application can use; its book value per share reads the
# filing instance instead (``ifrs_equity_instance``), so only the count stays unmapped.
_IFRS_UNMAPPED_BALANCE_SHEET_FIELDS = frozenset({FinancialField.PREFERRED_SHARES_OUTSTANDING})
# The fields served from the instance of an IFRS filer's anchor filing.
_IFRS_INSTANCE_FIELDS = frozenset(
    {
        FinancialField.STOCKHOLDERS_EQUITY,
        FinancialField.PREFERENCE_CAPITAL,
        FinancialField.ORDINARY_SHARES_OUTSTANDING,
        FinancialField.INTANGIBLE_ASSETS,
    }
)
SEC_IFRS_OWNERS_EQUITY_FIELD = "ifrs-full:EquityAttributableToOwnersOfParent"
SEC_IFRS_NON_ORDINARY_CAPITAL_FIELD = "derived:sec-filing-instance:ifrs-non-ordinary-share-capital"
SEC_IFRS_ORDINARY_SHARES_FIELD = "ifrs-full:NumberOfSharesOutstanding"
_IFRS_ONLY_FIELDS = frozenset({FinancialField.PREFERENCE_CAPITAL, FinancialField.ORDINARY_SHARES_OUTSTANDING})
_IFRS_EVIDENCE_PATTERN = "evidence_pattern=ifrs share-class capital reconciles exactly to total equity"
_IFRS_ONE_CLASS_PATTERN = "evidence_pattern=ifrs one share class, share capital equals par value times shares"
_US_GAAP = "us-gaap"
_US_GAAP_CAPITAL_EXPENDITURE_FIELDS = (
    SEC_CAPITAL_EXPENDITURES_FIELD,
    SEC_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD,
    SEC_OTHER_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD,
)
_USUAL_CAPITAL_EXPENDITURE_CONCEPTS = 2
"""How many of the capital-expenditure concepts, from the first, are a filer's whole capital expenditures."""
_TAXONOMY_PART = r"(?:us-gaap|ifrs-full):[A-Za-z][A-Za-z0-9]*"
_PLAIN_PROVIDER_FIELD = re.compile(rf"(?P<part>{_TAXONOMY_PART})")
_DERIVED_PROVIDER_FIELD = re.compile(rf"derived:(?P<parts>{_TAXONOMY_PART}(?:-{_TAXONOMY_PART})+)")
_PART_BOUNDARY = re.compile(rf"-(?={_TAXONOMY_PART})")
_SEC_INFERRED_PREFERRED_ABSENCE_FIELD = "inferred:sec-company-facts:no-issued-preferred-equity"
_SEC_EQUITY_LINES_ABSENCE_FIELD = "inferred:sec-company-facts:equity-lines-sum-no-preferred"
# Balance-sheet equity lines of a US GAAP filer as Company Facts names them, from the captures of Microsoft, Apple,
# Costco, JPMorgan and Duke Energy (CAN_EQUITY_LINES.md). A line joins a set only after a capture shows its name.
_EQUITY_LINES_ADDED = frozenset(
    {
        "CommonStockValue",
        "CommonStocksIncludingAdditionalPaidInCapital",
        "AdditionalPaidInCapitalCommonStock",
        "AdditionalPaidInCapital",
        "RetainedEarningsAccumulatedDeficit",
        "AccumulatedOtherComprehensiveIncomeLossNetOfTax",
    }
)
_EQUITY_LINES_SUBTRACTED = frozenset({"TreasuryStockCommonValue", "TreasuryStockValue"})
_EQUITY_LINES_COMMON_STOCK = frozenset({"CommonStockValue", "CommonStocksIncludingAdditionalPaidInCapital"})
_EQUITY_LINES_PAID_IN_CAPITAL = frozenset({"AdditionalPaidInCapitalCommonStock", "AdditionalPaidInCapital"})
_EQUITY_LINES_RETAINED_EARNINGS = "RetainedEarningsAccumulatedDeficit"
_EQUITY_LINES_COMMON_INCLUDING_PAID_IN = "CommonStocksIncludingAdditionalPaidInCapital"
# Paid-in capital lines that are for common shares only. Beside one of them, the plain preferred stock amount holds the
# whole of the preferred shares, their paid-in capital included.
_COMMON_ONLY_PAID_IN = frozenset({_EQUITY_LINES_COMMON_INCLUDING_PAID_IN, "AdditionalPaidInCapitalCommonStock"})
# Cumulative preferred dividends not paid yet. Company Facts gives only an amount for the whole company.
_PREFERRED_ARREARS_CONCEPT = "PreferredStockAmountOfPreferredDividendsInArrears"
# Dividends on preferred shares for the fiscal year: a sign of preferred shares when Company Facts states no count and
# no amount, because it leaves out what a filing states for each share class.
_PREFERRED_DIVIDEND_CONCEPTS = (
    "ConvertiblePreferredDividendsNetOfTax",
    "DividendsPreferredStock",
    "DividendsPreferredStockCash",
    "DividendsPreferredStockStock",
    "PaymentsOfDividendsPreferredStockAndPreferenceStock",
    "PreferredStockDividendsAndOtherAdjustments",
    "PreferredStockDividendsIncomeStatementImpact",
)
_PREFERRED_NEUTRAL_CONCEPTS = frozenset({"PreferredStockSharesAuthorized", "PreferredStockParOrStatedValuePerShare"})
_PREFERRED_VALUE_OUTSTANDING_CONCEPT = "PreferredStockValueOutstanding"
_NO_INTANGIBLES_FIELD = "inferred:sec-filing:no-goodwill-or-intangible-assets-stated"
_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
_COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
_SUBMISSION_PAGE_URL = "https://data.sec.gov/submissions/{name}"
# An extra page names one stretch of an issuer's filings (about a month for the most frequent filers). A balance-sheet
# series reads at most this many of them, so the cost of an issuer that files constantly stays bounded.
_MAX_SUBMISSION_PAGES = 12
_OVERRIDE_FILE = "providers/sec_edgar.toml in the settings folder"
_OVERRIDE_EXAMPLE = "[ticker_overrides] {ticker} = {cik}"
_SUBMISSION_PAGE_NAME = re.compile(r"^CIK(\d{10})-submissions-\d{3}\.json$")


class _MissingCikError(FinancialProviderError):
    """SEC's ticker map has no entry for the ticker: a ticker without a CIK, not a failure to read the map."""


# The annual reports whose cover can show that a listed share was renamed: the domestic forms, as market cap admits.
_RENAME_FORMS = frozenset({"10-K", "10-K/A"})
_COMPLETED_ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"})
_SEC_EASTERN = ZoneInfo("America/New_York")
_SEVERAL_TICKERS = "The SEC lists several tickers for this company, and "
_UNPROVEN_SHARE_MESSAGES = {
    CommonShareFinding.SEVERAL_COMMON_SHARES: (
        "the annual report's cover page lists more than one class of common share."
    ),
    CommonShareFinding.NOT_A_COMMON_SHARE: (
        "the annual report's cover page does not show that {ticker} is a common share."
    ),
    CommonShareFinding.NOT_LISTED: "the annual report's cover page does not list {ticker}.",
    CommonShareFinding.COVER_UNUSABLE: (
        "no annual report cover page could be read to show that {ticker} is its only common share."
    ),
}
# A completed fiscal year can vary around 365 days, including 52/53-week years.
# The approved mapping excludes quarterly, YTD, and TTM durations; this bounded
# tolerance admits ordinary issuer calendar variation without guessing at them.
_MIN_ANNUAL_DURATION_DAYS = 335
_MAX_ANNUAL_DURATION_DAYS = 395
_BALANCE_SHEET_FORMS = frozenset({"10-K", "10-K/A"})
_BALANCE_SHEET_FIELDS: Mapping[FinancialField, tuple[str, FinancialUnit]] = {
    FinancialField.STOCKHOLDERS_EQUITY: ("StockholdersEquity", FinancialUnit.CURRENCY),
    FinancialField.COMMON_SHARES_OUTSTANDING: (US_GAAP_SHARES_OUTSTANDING_CONCEPT, FinancialUnit.SHARES),
    FinancialField.PREFERRED_SHARES_OUTSTANDING: ("PreferredStockSharesOutstanding", FinancialUnit.SHARES),
}

# The approved D0 SEC mapping treats these entity-wide annual cash-flow facts
# as unavailable when ticker-to-CIK identity cannot be established. Legacy SEC
# valuation fields retain their existing provider-error behavior until their
# separately reviewed compatibility boundary is reconciled.
_SEC_FIELDS_WITH_UNAVAILABLE_MISSING_IDENTITY = (
    frozenset(
        {
            FinancialField.EPS,
            FinancialField.OPERATING_CASH_FLOW,
            FinancialField.CAPITAL_EXPENDITURES,
            FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES,
        }
    )
    | ANNUAL_PERIOD_FIELDS
)

# SEC Company Facts monetary cash-flow fields describe the issuer, so an exact
# ticker-to-CIK match is sufficient even when the same CIK has other ticker
# rows. Per-share fields describe an issuer share unit; until affirmative unit
# evidence is implemented, multiple ticker rows cannot prove that the requested
# listed security uses that same unit and therefore remain fail-closed.
_SEC_ISSUER_LEVEL_COMPLETED_ANNUAL_FIELDS = (
    frozenset(
        {
            FinancialField.OPERATING_CASH_FLOW,
            FinancialField.CAPITAL_EXPENDITURES,
        }
    )
    | ANNUAL_PERIOD_FIELDS
)
_SEC_SECURITY_UNIT_SENSITIVE_COMPLETED_ANNUAL_FIELDS = frozenset(
    {
        FinancialField.EPS,
        FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES,
    }
)

# These SEC capabilities return completed fiscal-year duration series and use
# the shared annual-candidate eligibility boundary.
_SEC_COMPLETED_ANNUAL_FIELDS = (
    _SEC_ISSUER_LEVEL_COMPLETED_ANNUAL_FIELDS | _SEC_SECURITY_UNIT_SENSITIVE_COMPLETED_ANNUAL_FIELDS
)


@dataclass(frozen=True)
class _BalanceSheetParseContext:
    """Context shared while converting one SEC balance-sheet observation."""

    request: FinancialFactRequest
    provider_field: str
    unit: FinancialUnit
    currency: str | None
    acceptance_by_accession: Mapping[str, datetime]
    retrieved_at: datetime
    forms: frozenset[str] = _BALANCE_SHEET_FORMS
    refused: list[tuple[datetime, datetime]] | None = None
    """When set, receives the period end and availability time of each share count the fact check refuses."""


@dataclass(frozen=True)
class _AnnualCashFlowParseContext:
    """Context shared while converting one SEC annual cash-flow observation."""

    request: FinancialFactRequest
    cik: str
    currency: str
    acceptance_by_accession: Mapping[str, datetime]
    retrieved_at: datetime
    provider_field: str


@dataclass(frozen=True)
class _AnnualEpsParseContext:
    """Context shared while converting one SEC annual diluted-EPS observation."""

    request: FinancialFactRequest
    cik: str
    currency: str
    acceptance_by_accession: Mapping[str, datetime]
    retrieved_at: datetime
    provider_field: str


@dataclass
class _SeriesLeftOut:
    """The requested periods of an EPS or diluted-share series that the reconciliation left out, by reason."""

    earlier_basis: list[ProviderFact] = field(default_factory=list)
    conflicting: list[ProviderFact] = field(default_factory=list)


@dataclass(frozen=True)
class SubmissionPage:
    """One extra page of an issuer's submissions history, as the `filings.files` list names it."""

    name: str
    filing_from: date
    filing_to: date


@dataclass(frozen=True)
class _SecShareObservation:
    """One raw SEC share-count observation used for provider-specific derivation."""

    value: float
    provider_field: str
    accession: str
    retrieved_at: datetime
    observation_period_end: datetime
    available_at: datetime


class AnchorYearEndUnavailableReason(StrEnum):
    """Why the fiscal year-end of the anchor annual filing cannot be given."""

    NO_ANALYSIS_SCOPE = "no_analysis_scope"
    SUBJECT_MISMATCH = "subject_mismatch"
    NO_ANCHOR_FILING = "no_anchor_filing"
    ACCEPTED_AFTER_BOUNDARY = "accepted_after_boundary"
    FORM_UNAVAILABLE = "form_unavailable"
    REPORT_DATE_UNAVAILABLE = "report_date_unavailable"


@dataclass(frozen=True)
class AnchorYearEndRequest:
    """Request the fiscal year-end of the active analysis scope's anchor annual filing."""

    ticker: str
    provider_id: str

    def __post_init__(self) -> None:
        """Normalize the ticker and the provider identifier."""
        ticker = " ".join(self.ticker.split()).upper()
        provider_id = " ".join(self.provider_id.split())
        if not ticker or not provider_id:
            raise ValueError("An anchor year-end request requires a ticker and a provider.")
        object.__setattr__(self, "ticker", ticker)
        object.__setattr__(self, "provider_id", provider_id)


@dataclass(frozen=True)
class AnchorYearEnd:
    """The anchor annual filing and its fiscal year-end, read from the submissions data already fetched.

    Attributes:
        year_end: The filing's ``reportDate``: the fiscal year-end *t* every input of the analysis is taken at.
        accession: The anchor filing's accession.
        form: The anchor filing's form.
        filing_date: The anchor filing's filing date, when the submissions data dates it.
        filing_dates: The filing date of every filing of the recent block, by accession, so the filing date of the
            source of a fact can be found without another request.
    """

    year_end: date
    accession: str
    form: str
    filing_date: date | None
    filing_dates: Mapping[str, date]


@dataclass(frozen=True)
class AnchorYearEndResolution:
    """The anchor year-end, or the reason there is none with the adapter's message.

    Exactly one of ``anchor`` and ``reason`` is set; ``message`` explains a reason.
    """

    anchor: AnchorYearEnd | None = None
    reason: AnchorYearEndUnavailableReason | None = None
    message: str | None = None

    def __post_init__(self) -> None:
        """Require the year-end or one reason with its message, never both."""
        if (self.anchor is None) == (self.reason is None):
            raise ValueError("An anchor year-end resolution holds either the year-end or the reason, not both.")
        if self.reason is not None and (self.message is None or not self.message.strip()):
            raise ValueError("An unavailable anchor year-end requires a message.")


@runtime_checkable
class AnchorYearEndProvider(Protocol):
    """Optional capability: the fiscal year-end of the active analysis scope's anchor annual filing."""

    def resolve_anchor_year_end(self, request: AnchorYearEndRequest) -> AnchorYearEndResolution:
        """Return the year-end or the reason there is none; it makes no provider request."""
        ...


@dataclass(frozen=True)
class SecEdgarAnalysisSnapshot:
    """Immutable Company Facts and filing-regime evidence for one analysis."""

    subject_id: str
    cik: str | None
    as_of: datetime
    retrieved_at: datetime
    company_facts: object
    acceptance_by_accession: Mapping[str, datetime]
    accession_taxonomies: Mapping[str, frozenset[str]]
    latest_annual_accession: str | None
    eligible_annual_accessions: tuple[str, ...]
    taxonomy: str | None
    primary_documents: Mapping[str, str] = field(default_factory=dict)
    filing_forms: Mapping[str, str] = field(default_factory=dict)
    filing_dates: Mapping[str, date] = field(default_factory=dict)
    report_dates: Mapping[str, date] = field(default_factory=dict)
    current_tickers: tuple[str, ...] = ()
    submission_pages: tuple[SubmissionPage, ...] = ()
    cik_source: str = CIK_SOURCE_TICKER_FILE
    linked_us_ticker: str | None = None
    """Set when the CIK came from a listing link: the US ticker that shares the Canadian listing's share class."""
    after_boundary_message: str | None = None
    """Set when the registrant's annual filings all came after the boundary: the message to show."""
    anchor_search_message: str | None = None
    """Set when the search for an original annual report reached the page cap without finding one: the message."""
    anchor_without_facts_message: str | None = None
    """Set when the newest annual report is not yet in Company Facts but an earlier one is: the message to show."""
    missing_cik: FinancialProviderError | None = None
    """Set when SEC's ticker list does not include the ticker: the failure that says so, for a run that needs a CIK."""


_ACTIVE_SNAPSHOT: ContextVar[SecEdgarAnalysisSnapshot | None] = ContextVar("sec_edgar_analysis_snapshot", default=None)


class SecEdgarFinancialFactsAdapter:
    """Provide verified SEC observations for deterministic valuation analysis.

    Supported facts are fiscal-year diluted EPS plus fiscal-year-end balance-sheet
    components used by ``InputResolver`` to derive BVPS conservatively. SEC-specific
    fallbacks stay inside this adapter. Common shares may be derived as issued minus
    treasury shares when the direct outstanding-share concept is absent. A zero
    preferred-share guard may be inferred only for narrowly verified Company Facts
    evidence shapes; a merely missing preferred-share tag is still unavailable.
    Direct BVPS remains unsupported by SEC Company Facts here.

    ``available_at`` uses EDGAR ``acceptanceDateTime`` when the accession is
    present in the company's submissions metadata.  When acceptance time is
    absent, the adapter falls back conservatively to the end of the SEC
    ``filed`` date rather than pretending the fact was knowable at midnight.
    """

    def __init__(  # noqa: PLR0913
        self,
        *,
        json_fetcher: JsonFetcher = fetch_json,
        clock: Callable[[], datetime] | None = None,
        user_agent: str,
        filing_fetcher: FilingFetcher = fetch_filing,
        filing_policy: FilingReaderPolicy | None = None,
        header_fetcher: FilingHeaderFetcher = fetch_filing_header,
        header_policy: FilingHeaderPolicy | None = None,
        cover_fetcher: CoverFetcher = fetch_cover,
        cover_policy: CoverReaderPolicy | None = None,
        instance_fetcher: InstanceFetcher = fetch_instance_text,
        ticker_overrides: Mapping[str, str] | None = None,
        listing_source: ListingSource | None = None,
        listing_links: ListingLinkStore | None = None,
        request_limiter: RequestLimiter | None = None,
        filing_facts: FilingFactsStore | None = None,
    ) -> None:
        """Initialize the adapter with injectable transport, clock, and SEC identity.

        The caller supplies the declared ``user_agent`` (the composition root takes it from the application
        settings); the adapter never reads the environment. A non-empty identity is required before any SEC
        request can be made. ``ticker_overrides`` maps an upper-case ticker to the ten-digit CIK of the registrant it
        stands for; it wins over SEC's ticker file, and the composition root loads it from the SEC settings.
        ``listing_source`` reads the US listing of a Canadian-listed ticker's share class; with it, a ticker on a
        Canadian venue that neither an override nor SEC's ticker file names is read as the SEC filer of that US
        listing, when SEC's ticker file lists the US ticker under one CIK. ``listing_links`` keeps each answer, and is
        held in memory when not given. ``filing_facts`` keeps what was read from an annual report that Company Facts
        lacks, and is held in memory when not given. With ``request_limiter``, every SEC request, whichever fetcher
        makes it, first waits for a slot of that limiter; the composition root gives the limiter that every engine
        process of the computer shares.
        """
        if request_limiter is not None:
            json_fetcher = limited(json_fetcher, request_limiter)
            filing_fetcher = limited(filing_fetcher, request_limiter)
            header_fetcher = limited(header_fetcher, request_limiter)
            cover_fetcher = limited(cover_fetcher, request_limiter)
            instance_fetcher = limited(instance_fetcher, request_limiter)
        resolved_user_agent = _resolve_sec_user_agent(user_agent)
        self._fetch_json = json_fetcher
        self._filing_fetcher = filing_fetcher
        self._filing_policy = filing_policy or FilingReaderPolicy()
        self._header_fetcher = header_fetcher
        self._header_policy = header_policy or FilingHeaderPolicy()
        self._header_texts: dict[tuple[str, str], tuple[str, datetime]] = {}
        self._cover_fetcher = cover_fetcher
        self._cover_policy = cover_policy or CoverReaderPolicy()
        self._cover_texts: dict[tuple[str, str], tuple[str, str, datetime]] = {}
        self._instance_fetcher = instance_fetcher
        self._filing_facts: FilingFactsStore = filing_facts if filing_facts is not None else InMemoryFilingFactsStore()
        self._read_from_filing: set[str] = set()
        self._no_filing_facts: set[str] = set()
        self._ifrs_evidence: dict[str, IfrsEquityEvidence | IfrsEquityRefusal] = {}
        self._last_instance: tuple[str, bytes | None] | None = None
        self._class_shares: dict[tuple[str, date | None], ClassShareCount | None] = {}
        self._preferred_readings: dict[tuple[str, date], PreferredShareReading] = {}
        self._submission_page_documents: dict[tuple[str, str], object] = {}
        self._clock = clock or utc_now
        self._headers = {"User-Agent": resolved_user_agent, "Accept": "application/json"}
        self._ticker_overrides = dict(ticker_overrides or {})
        self._listing_source = listing_source
        self._listing_links: ListingLinkStore = (
            listing_links if listing_links is not None else InMemoryListingLinkStore()
        )
        self._linked: dict[str, ListingLinkRecord] = {}
        self._earlier_companies: dict[str, EarlierCompany] = {}
        """The earlier company of each new holding company found so far, by the new company's CIK."""
        self._ticker_to_cik: dict[str, str] | None = None
        self._ambiguous_tickers: dict[str, tuple[str, ...]] = {}
        self._cik_to_tickers: dict[str, frozenset[str]] | None = None
        self._security_identities: dict[str, SecurityIdentity] | None = None

    def create_analysis_snapshot(self, *, subject_id: str, as_of: datetime | None) -> SecEdgarAnalysisSnapshot:
        """Fetch and freeze one SEC payload pair and its effective taxonomy regime."""
        ticker = normalize_ticker(subject_id)
        retrieved_at = self._clock()
        effective_as_of = as_of or retrieved_at
        try:
            cik = self._resolve_cik(ticker)
        except _MissingCikError as missing:
            return SecEdgarAnalysisSnapshot(
                subject_id=ticker,
                missing_cik=missing,
                cik=None,
                as_of=effective_as_of,
                retrieved_at=retrieved_at,
                company_facts=MappingProxyType({}),
                acceptance_by_accession=MappingProxyType({}),
                accession_taxonomies=MappingProxyType({}),
                latest_annual_accession=None,
                eligible_annual_accessions=(),
                taxonomy=None,
            )
        cik, company_facts_raw, submissions_raw = self._registrant_documents(ticker, cik)
        pages = _submission_pages(submissions_raw, cik)
        filings = _FilingColumns(submissions_raw)
        anchor_search_message = self._add_anchor_pages(filings, cik=cik, pages=pages, boundary=effective_as_of)
        company_facts_raw = self._readable_company_facts(company_facts_raw, filings, cik=cik, boundary=effective_as_of)
        accession_taxonomies = _accession_taxonomies(company_facts_raw)
        acceptance_by_accession = filings.acceptance
        eligible_accessions = _eligible_from(filings.forms, acceptance_by_accession, effective_as_of)
        filing_dates = filings.filing_dates
        after_boundary_message = self._annual_filing_gap(
            ticker=ticker,
            cik=cik,
            acceptance=acceptance_by_accession,
            forms=filings.forms,
            filing_dates=filing_dates,
            pages=pages,
            company_facts=company_facts_raw,
            boundary=effective_as_of,
        )
        latest_accession = _anchor_accession(
            filings.forms,
            acceptance_by_accession,
            filings.report_dates,
            effective_as_of,
            accession_taxonomies.keys(),
        )
        namespaces = accession_taxonomies.get(latest_accession, frozenset()) if latest_accession else frozenset()
        taxonomy = next(iter(namespaces)) if len(namespaces) == 1 else None
        without_facts_message = _anchor_without_facts_message(
            latest_accession, accession_taxonomies, company_facts_raw, filings, effective_as_of
        )
        return SecEdgarAnalysisSnapshot(
            subject_id=ticker,
            cik=cik,
            as_of=effective_as_of,
            retrieved_at=retrieved_at,
            company_facts=_freeze_json(company_facts_raw),
            acceptance_by_accession=MappingProxyType(dict(acceptance_by_accession)),
            accession_taxonomies=MappingProxyType(dict(accession_taxonomies)),
            latest_annual_accession=latest_accession,
            eligible_annual_accessions=eligible_accessions,
            taxonomy=taxonomy,
            primary_documents=MappingProxyType(filings.primary_documents),
            filing_forms=MappingProxyType(filings.forms),
            filing_dates=MappingProxyType(filing_dates),
            report_dates=MappingProxyType(filings.report_dates),
            current_tickers=self._current_tickers(cik, submissions_raw),
            submission_pages=pages,
            cik_source=self._cik_source(ticker),
            linked_us_ticker=self._linked_us_ticker(ticker),
            after_boundary_message=after_boundary_message,
            anchor_search_message=anchor_search_message,
            anchor_without_facts_message=without_facts_message,
        )

    def _add_anchor_pages(
        self, filings: _FilingColumns, *, cik: str, pages: tuple[SubmissionPage, ...], boundary: datetime
    ) -> str | None:
        """Add the filings of the extra pages that can hold the anchor, when the recent block holds no original.

        The anchor is found from the newest original annual report accepted at or before the boundary
        (``_anchor_accession``). When the recent block of the submissions data has none (a frequent filer's annual
        report is pushed off it by later filings, or an issuer stopped filing years ago), the extra pages that start
        by the boundary are read, newest first, each once per adapter and at most ``_MAX_SUBMISSION_PAGES``, and the
        reading stops at the first page that holds one. Every filing on the pages read is added, so the anchor's form,
        report date, filing date, acceptance time and primary document come from the page. Nothing is read when the
        recent block suffices or no page starts by the boundary.

        Returns:
            ``None``, or when the cap was reached without finding an original annual report, the message that states
            the earliest filing date the pages read reached.
        """
        if filings.has_original(boundary):
            return None
        day = boundary.date()
        candidates = sorted(
            (page for page in pages if page.filing_from <= day),
            key=lambda page: (page.filing_to, page.filing_from),
            reverse=True,
        )
        read: list[SubmissionPage] = []
        for page in candidates[:_MAX_SUBMISSION_PAGES]:
            filings.add({"filings": {"recent": self._submission_page(cik, page)}})
            read.append(page)
            if filings.has_original(boundary):
                return None
        if len(read) < _MAX_SUBMISSION_PAGES:
            return None
        earliest = min(page.filing_from for page in read)
        return (
            f"No original annual report accepted by the boundary {day.isoformat()} was found: the search read the "
            f"recent filings and {len(read)} extra submissions pages, the most it reads, back to filings dated "
            f"{earliest.isoformat()}."
        )

    def resolve_as_filed_sic(self, snapshot: SecEdgarAnalysisSnapshot) -> AsFiledSicResolution:
        """Resolve the SIC code the anchor filing's SEC header assigns to the issuer.

        One header request is made for the anchor filing, outside the filing-document limit, and its text is kept for
        the life of the adapter because a filed header never changes; the boundary check is made on every call. A
        header that is missing or unreadable, or that fails a check, gives the reason the class is unknown. A
        transport fault raises the classified ``FinancialProviderError``.
        """
        accession = snapshot.latest_annual_accession
        if snapshot.cik is not None and accession is None and snapshot.after_boundary_message is not None:
            return AsFiledSicResolution(reason=SicUnavailableReason.ACCEPTED_AFTER_BOUNDARY)
        if snapshot.cik is None or accession is None:
            return AsFiledSicResolution(reason=SicUnavailableReason.NO_ANCHOR_FILING)
        try:
            url = filing_header_url(snapshot.cik, accession)
        except ValueError as exc:
            msg = f"SEC listed a filing that cannot be addressed: {exc}"
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID
            ) from exc
        cached = self._header_texts.get((snapshot.cik, accession))
        if cached is None:
            try:
                text = self._header_fetcher(
                    url,
                    headers=self._headers,
                    policy=self._header_policy,
                    not_found=ProviderFailureKind.NO_DATA,
                    provider_id=SEC_PROVIDER_ID,
                )
            except FinancialProviderError as exc:
                if exc.kind is ProviderFailureKind.NO_DATA:
                    return AsFiledSicResolution(reason=SicUnavailableReason.HEADER_MISSING)
                raise
            cached = (text, self._clock())
            self._header_texts[(snapshot.cik, accession)] = cached
        text, retrieved_at = cached
        return parse_filing_header(
            text,
            cik=snapshot.cik,
            accession=accession,
            filing_date=snapshot.filing_dates.get(accession),
            boundary=snapshot.as_of,
            source_url=url,
            retrieved_at=retrieved_at,
        )

    def resolve_as_filed_sic_at_anchor(self, ticker: str, as_of: datetime | None) -> AsFiledSicResolution:
        """Resolve the as-filed SIC code of the anchor filing of the active analysis scope.

        Wraps ``resolve_as_filed_sic`` with the active analysis snapshot. No active scope gives ``NO_ANALYSIS_SCOPE``;
        a scope for another ticker, or whose boundary is not ``as_of``, gives ``SCOPE_MISMATCH``; none raises.
        ``as_of`` is ``None`` for a current run, which accepts the scope's own boundary.
        """
        snapshot = _ACTIVE_SNAPSHOT.get()
        if snapshot is None:
            return AsFiledSicResolution(reason=SicUnavailableReason.NO_ANALYSIS_SCOPE)
        if (
            not ticker.strip()
            or snapshot.subject_id != normalize_ticker(ticker)
            or (as_of is not None and snapshot.as_of != as_of)
        ):
            return AsFiledSicResolution(reason=SicUnavailableReason.SCOPE_MISMATCH)
        return self.resolve_as_filed_sic(snapshot)

    def resolve_anchor_year_end(self, request: AnchorYearEndRequest) -> AnchorYearEndResolution:  # noqa: PLR0911
        """Return the fiscal year-end of the anchor annual filing of the active analysis scope.

        The year-end is the ``reportDate`` the submissions data already gives the anchor filing, read when the scope
        opened, so no request is made. A registrant whose annual filings all came after the boundary gives the
        adapter's own message. A filing with no report date, or one that is not a date, gives no year-end: it is never
        guessed from the facts.

        Raises:
            FinancialProviderError: A ``no_data`` failure when SEC's ticker list does not include the ticker, because a
                run that needs the anchor filing needs a CIK.
        """
        snapshot = _ACTIVE_SNAPSHOT.get()
        if request.provider_id != SEC_PROVIDER_ID or snapshot is None:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.NO_ANALYSIS_SCOPE,
                message="No SEC analysis scope is active for the ticker.",
            )
        if snapshot.subject_id != request.ticker:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.SUBJECT_MISMATCH,
                message=f"The active analysis scope is for {snapshot.subject_id}, not {request.ticker}.",
            )
        if snapshot.missing_cik is not None:
            raise snapshot.missing_cik
        accession = snapshot.latest_annual_accession
        if snapshot.cik is not None and accession is None and snapshot.after_boundary_message is not None:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.ACCEPTED_AFTER_BOUNDARY, message=snapshot.after_boundary_message
            )
        if snapshot.cik is None or accession is None:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.NO_ANCHOR_FILING,
                message=snapshot.anchor_search_message
                or f"SEC EDGAR has no annual filing accepted by the boundary for {request.ticker}.",
            )
        form = snapshot.filing_forms.get(accession)
        if not form:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.FORM_UNAVAILABLE,
                message=f"The submissions data gives no form for the anchor filing {accession}.",
            )
        year_end = snapshot.report_dates.get(accession)
        if year_end is None:
            return AnchorYearEndResolution(
                reason=AnchorYearEndUnavailableReason.REPORT_DATE_UNAVAILABLE,
                message=f"The submissions data gives no report date for the anchor filing {accession}.",
            )
        return AnchorYearEndResolution(
            anchor=AnchorYearEnd(
                year_end=year_end,
                accession=accession,
                form=form,
                filing_date=snapshot.filing_dates.get(accession),
                filing_dates=MappingProxyType(dict(snapshot.filing_dates)),
            )
        )

    def resolve_cover_listing(self, request: CoverListingRequest) -> ListingResolution:  # noqa: PLR0911
        """Resolve what the anchor filing's cover registers for the requested ticker.

        One cover request is made for the anchor filing, outside the filing-document limit, and its text is kept for
        the life of the adapter because a filed cover never changes; the boundary check is made on every call. The
        read works with ``as_of``: the cover of a filing accepted at or before the boundary is historical evidence.
        A cover that is missing or unreadable, or that fails a check, gives the reason none could be read. A
        transport fault raises the classified ``FinancialProviderError``. A Canadian-listed ticker whose CIK came from
        its listing link is looked for on the cover under the US ticker that link ties its share class to, as the
        share-unit check does, and the evidence names both.
        """
        snapshot = _ACTIVE_SNAPSHOT.get()
        if request.provider_id != SEC_PROVIDER_ID or snapshot is None:
            return ListingResolution(reason=CoverUnavailableReason.NO_ANALYSIS_SCOPE)
        if snapshot.subject_id != request.ticker:
            return ListingResolution(reason=CoverUnavailableReason.SUBJECT_MISMATCH)
        accession = snapshot.latest_annual_accession
        if snapshot.cik is not None and accession is None and snapshot.after_boundary_message is not None:
            return ListingResolution(reason=CoverUnavailableReason.ACCEPTED_AFTER_BOUNDARY)
        if snapshot.cik is None or accession is None:
            return ListingResolution(reason=CoverUnavailableReason.NO_ANCHOR_FILING)
        form = snapshot.filing_forms.get(accession)
        if not form:
            return ListingResolution(reason=CoverUnavailableReason.FORM_UNAVAILABLE)
        accepted_at = snapshot.acceptance_by_accession.get(accession)
        if accepted_at is None:
            return ListingResolution(reason=CoverUnavailableReason.ACCEPTANCE_UNAVAILABLE)
        if accepted_at > snapshot.as_of:
            return ListingResolution(reason=CoverUnavailableReason.ACCEPTED_AFTER_BOUNDARY)
        cached = self._cover_text(snapshot.cik, accession)
        if cached is None:
            return ListingResolution(reason=CoverUnavailableReason.COVER_MISSING)
        text, url, retrieved_at = cached
        cover_ticker = snapshot.linked_us_ticker or request.ticker
        resolution = read_cover_listing(
            text,
            ticker=cover_ticker,
            cik=snapshot.cik,
            accession=accession,
            form=form,
            accepted_at=accepted_at,
            boundary=snapshot.as_of,
            source_url=url,
            retrieved_at=retrieved_at,
        )
        if resolution.evidence is not None and resolution.evidence.kind is SecurityKind.NOT_LISTED:
            resolution = self._renamed_listing(
                cover_ticker,
                cik=snapshot.cik,
                acceptance=snapshot.acceptance_by_accession,
                forms=snapshot.filing_forms,
                anchor=(accession, form, text),
                fallback=resolution,
            )
        if resolution.evidence is None or snapshot.linked_us_ticker is None:
            return resolution
        return ListingResolution(
            evidence=replace(resolution.evidence, ticker=request.ticker, linked_us_ticker=snapshot.linked_us_ticker)
        )

    def _cover_text(self, cik: str, accession: str) -> tuple[str, str, datetime] | None:
        """Return the text, URL and read time of a filing's cover, kept for the life of the adapter; ``None`` on a 404.

        Raises:
            FinancialProviderError: On a transport fault, or an accession that cannot be addressed.
        """
        try:
            cover_url(cik, accession)
        except ValueError as exc:
            msg = f"SEC listed a filing that cannot be addressed: {exc}"
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID
            ) from exc
        cached = self._cover_texts.get((cik, accession))
        if cached is None:
            try:
                text, url = fetch_anchor_cover(
                    cik,
                    accession,
                    fetcher=self._cover_fetcher,
                    headers=self._headers,
                    policy=self._cover_policy,
                    not_found=ProviderFailureKind.NO_DATA,
                    provider_id=SEC_PROVIDER_ID,
                )
            except FinancialProviderError as exc:
                if exc.kind is ProviderFailureKind.NO_DATA:
                    return None
                raise
            cached = (text, url, self._clock())
            self._cover_texts[(cik, accession)] = cached
        return cached

    def _renamed_listing(  # noqa: PLR0913
        self,
        ticker: str,
        *,
        cik: str,
        acceptance: Mapping[str, datetime],
        forms: Mapping[str, str],
        anchor: tuple[str, str, str],
        fallback: ListingResolution,
    ) -> ListingResolution:
        """Return the renamed listing the registrant's latest annual cover shows, else ``fallback``.

        Only a ticker absent from the anchor cover reaches here, and a run whose anchor is already the latest annual
        filing (no ``as_of``) makes no request. Otherwise the latest 10-K or 10-K/A cover is read once.
        """
        anchor_accession, anchor_form, anchor_text = anchor
        latest = max(
            (
                (accepted, accession)
                for accession, accepted in acceptance.items()
                if forms.get(accession) in _RENAME_FORMS
            ),
            default=None,
        )
        if anchor_form not in _RENAME_FORMS or latest is None or latest[1] == anchor_accession:
            return fallback
        latest_accepted_at, latest_accession = latest
        if latest_accepted_at <= acceptance.get(anchor_accession, latest_accepted_at):
            return fallback
        cached = self._cover_text(cik, latest_accession)
        if cached is None:
            return fallback
        latest_text, latest_url, retrieved_at = cached
        evidence = read_renamed_listing(
            anchor_text,
            latest_text,
            ticker=ticker,
            cik=cik,
            anchor_accession=anchor_accession,
            anchor_form=anchor_form,
            latest_accession=latest_accession,
            latest_form=forms[latest_accession],
            latest_accepted_at=latest_accepted_at,
            latest_source_url=latest_url,
            retrieved_at=retrieved_at,
        )
        return fallback if evidence is None else ListingResolution(evidence=evidence)

    def resolve_security_unit(self, request: SecurityUnitRequest) -> SecurityUnitResolution:  # noqa: PLR0911
        """Verify the exact source filings inside the current financial snapshot.

        The filings' cover page must register the single common class under the quoted ticker, or, for a
        Canadian-listed ticker whose CIK came from its listing link, under the US ticker that link ties its share
        class to. SEC's ticker file lists that US ticker under the filer's CIK (the link's own rule), and the filer's
        current tickers must include it. A CIK override names a company, not a share class, so it is no such evidence.
        """
        if request.as_of is not None:
            return SecurityUnitResolution(SecurityUnitResolutionReason.UNSUPPORTED_TEMPORAL_EVIDENCE)
        snapshot = _ACTIVE_SNAPSHOT.get()
        if request.provider_id != SEC_PROVIDER_ID or snapshot is None or snapshot.taxonomy != "us-gaap":
            return SecurityUnitResolution(SecurityUnitResolutionReason.PROVIDER_UNSUPPORTED)
        cover_ticker = snapshot.linked_us_ticker or request.ticker
        if (
            snapshot.subject_id != request.ticker
            or snapshot.cik is None
            or cover_ticker not in snapshot.current_tickers
        ):
            return SecurityUnitResolution(SecurityUnitResolutionReason.SOURCE_MISMATCH)
        if request.quote.provider_id != "yfinance" and request.quote.source_kind.value != "override":
            return SecurityUnitResolution(SecurityUnitResolutionReason.PROVIDER_UNSUPPORTED)
        try:
            return self._verify_security_unit(request, snapshot, cover_ticker)
        except UnitMappingError:
            return SecurityUnitResolution(SecurityUnitResolutionReason.UNSUPPORTED_EVIDENCE)
        except (FinancialProviderError, DataFetchError) as exc:
            return SecurityUnitResolution(
                SecurityUnitResolutionReason.PROVIDER_ERROR, provider_failure=failure_record(exc)
            )

    def _verify_security_unit(  # noqa: PLR0911
        self, request: SecurityUnitRequest, snapshot: SecEdgarAnalysisSnapshot, cover_ticker: str
    ) -> SecurityUnitResolution:
        assert snapshot.cik is not None
        leaves = source_leaves(request.inputs)
        if any(not item.provider_fact_id for item in leaves):
            return SecurityUnitResolution(SecurityUnitResolutionReason.MISSING_EVIDENCE)
        by_accession = {source_accession(item) for item in leaves}
        if snapshot.latest_annual_accession is None:
            return SecurityUnitResolution(SecurityUnitResolutionReason.MISSING_EVIDENCE)
        by_accession.add(snapshot.latest_annual_accession)
        if len(by_accession) > self._filing_policy.max_documents:
            return SecurityUnitResolution(SecurityUnitResolutionReason.UNSUPPORTED_EVIDENCE)
        documents = []
        titles = set()
        for accession in sorted(by_accession):
            accepted = snapshot.acceptance_by_accession.get(accession)
            primary = snapshot.primary_documents.get(accession)
            if (
                accepted is None
                or accepted > snapshot.as_of
                or not primary
                or snapshot.filing_forms.get(accession) != "10-K"
            ):
                return SecurityUnitResolution(SecurityUnitResolutionReason.UNSUPPORTED_EVIDENCE)
            try:
                url = filing_url(snapshot.cik, accession, primary)
            except ValueError as exc:
                msg = f"SEC listed a filing that cannot be addressed: {exc}"
                raise FinancialProviderError(
                    msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID
                ) from exc
            markup = self._filing_fetcher(
                url,
                headers=self._headers,
                policy=self._filing_policy,
                not_found=ProviderFailureKind.NO_DATA,
                provider_id=SEC_PROVIDER_ID,
            )
            if len(markup.encode("utf-8")) > self._filing_policy.max_document_bytes:
                return SecurityUnitResolution(SecurityUnitResolutionReason.UNSUPPORTED_EVIDENCE)
            parsed = parse_unit_document(markup, cik=snapshot.cik, ticker=cover_ticker)
            context_ids = set(parsed.class_contexts)
            for leaf in leaves:
                if source_accession(leaf) == accession:
                    context_ids.update(parsed.verify(leaf))
            titles.add(parsed.class_title)
            documents.append(
                SecurityUnitDocument(
                    accession, url, tuple(sorted(context_ids)), accepted, self._clock(), parsed.listing_venue
                )
            )
        if len(titles) != 1:
            return SecurityUnitResolution(SecurityUnitResolutionReason.AMBIGUOUS_CLASS)
        mapping_id = MAPPING_ID if snapshot.linked_us_ticker is None else LINKED_LISTING_MAPPING_ID
        return SecurityUnitResolution(
            SecurityUnitResolutionReason.RESOLVED,
            SecurityUnitEvidence(
                request.ticker,
                SecurityUnitKind.ORDINARY_SHARE,
                SecurityUnitKind.ORDINARY_SHARE,
                1.0,
                SEC_PROVIDER_ID,
                mapping_id,
            ),
            SecurityUnitProvenance(mapping_id, snapshot.cik, titles.pop(), tuple(documents)),
        )

    @contextmanager
    def analysis_scope(
        self,
        *,
        subject_id: str,
        provider_id: str,
        as_of: datetime | None,
    ) -> Iterator[None]:
        """Reuse one immutable SEC snapshot throughout an analysis request."""
        if provider_id.strip().lower() != SEC_PROVIDER_ID:
            yield
            return
        snapshot = self.create_analysis_snapshot(subject_id=subject_id, as_of=as_of)
        token = _ACTIVE_SNAPSHOT.set(snapshot)
        try:
            yield
        finally:
            _ACTIVE_SNAPSHOT.reset(token)

    def fetch_instant_series(self, request: InstantSeriesRequest, *, effective_as_of: datetime) -> InstantSeriesFacts:
        """Return the balance-sheet value the eligible annual filings report at each requested year-end.

        The anchor filing is the snapshot's (``_anchor_accession``), and the taxonomy is the one it
        tags. A year-end it does not report may come from an earlier eligible filing on the same taxonomy; see
        ``select_instant_series`` for the selection rules.

        Args:
            request: The exact-date series request.
            effective_as_of: The resolved point-in-time boundary when the request names none.

        Raises:
            FinancialProviderError: On an operational provider failure.
        """
        boundary = request.as_of or effective_as_of
        if request.provider_id != SEC_PROVIDER_ID:
            return _all_absent(request, InstantAbsenceReason.UNSUPPORTED, "SEC EDGAR does not serve this provider.")
        try:
            try:
                cik = self._resolve_cik(request.subject_id)
            except _MissingCikError:
                return _all_absent(
                    request, InstantAbsenceReason.NO_ANCHOR_FILING, "SEC EDGAR has no CIK for the ticker."
                )
            snapshot = _ACTIVE_SNAPSHOT.get()
            if snapshot is None or snapshot.subject_id != request.subject_id:
                snapshot = self.create_analysis_snapshot(subject_id=request.subject_id, as_of=boundary)
            if snapshot.cik != self._resolve_cik(request.subject_id):
                return _all_absent(
                    request, InstantAbsenceReason.UNSUPPORTED, "The analysis snapshot is for another issuer."
                )
            acceptance, forms = self._filings_reaching_back(snapshot, request.period_ends[0], boundary)
            eligible = {
                accession: accepted
                for accession, accepted in acceptance.items()
                if forms.get(accession) in _COMPLETED_ANNUAL_FORMS and accepted <= boundary
            }
            # The snapshot passed over an amendment that holds no financial data. It may have been made for a later
            # boundary than this request names; the newest eligible filing is then the anchor.
            anchor = snapshot.latest_annual_accession
            if anchor not in eligible:
                anchor = max(eligible, key=lambda accession: eligible[accession], default=None)
            if anchor is None:
                gap = self._annual_filing_gap(
                    ticker=normalize_ticker(request.subject_id),
                    cik=cik,
                    acceptance=acceptance,
                    forms=forms,
                    filing_dates=snapshot.filing_dates,
                    pages=snapshot.submission_pages,
                    company_facts=snapshot.company_facts,
                    boundary=boundary,
                )
                if gap is not None:
                    return _all_absent(request, InstantAbsenceReason.AFTER_BOUNDARY, gap)
            namespaces = snapshot.accession_taxonomies.get(anchor, frozenset()) if anchor is not None else frozenset()
            company_facts = snapshot.company_facts if isinstance(snapshot.company_facts, Mapping) else {}
            series = select_instant_series(
                request,
                InstantSource(
                    company_facts=company_facts,
                    cik_matches=_company_facts_matches_cik(company_facts, cik),
                    taxonomy=next(iter(namespaces)) if len(namespaces) == 1 else None,
                    acceptance_by_accession=eligible,
                    accession_taxonomies=snapshot.accession_taxonomies,
                    retrieved_at=snapshot.retrieved_at,
                    boundary=boundary,
                ),
            )
            if request.field_name is SHARE_COUNT_SERIES_FIELD and namespaces == frozenset({_US_GAAP}):
                series = self._with_class_share_counts(series, request, snapshot, cik, cast(str, anchor))
            return replace(series, facts=self._with_filing_note(series.facts))
        except FinancialProviderError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            msg = f"SEC EDGAR balance-sheet series retrieval failed for {request.subject_id}: {exc}"
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID
            ) from exc

    def _with_class_share_counts(
        self,
        series: InstantSeriesFacts,
        request: InstantSeriesRequest,
        snapshot: SecEdgarAnalysisSnapshot,
        cik: str,
        anchor: str,
    ) -> InstantSeriesFacts:
        """Fill the year-ends with no share count from the counts the anchor filing states for each share class."""
        facts = list(series.facts)
        absences: list[InstantAbsence] = []
        for absence in series.absences:
            counted = None
            if absence.reason is InstantAbsenceReason.NOT_TAGGED and anchor in snapshot.acceptance_by_accession:
                counted = self._class_share_count(
                    normalize_ticker(request.subject_id),
                    day=absence.period_end,
                    cik=cik,
                    accession=anchor,
                    company_facts=snapshot.company_facts,
                    listed_tickers=self._listed_ticker_count(cik, snapshot.current_tickers),
                    forms=snapshot.filing_forms,
                    acceptance=snapshot.acceptance_by_accession,
                    boundary=request.as_of or snapshot.as_of,
                )
            if counted is None:
                absences.append(absence)
                continue
            facts.append(
                replace(
                    _class_shares_fact(
                        request.subject_id,
                        counted,
                        accession=anchor,
                        available_at=snapshot.acceptance_by_accession[anchor],
                        retrieved_at=snapshot.retrieved_at,
                        basis="fiscal_year_end",
                    ),
                    period_kind=PeriodKind.INSTANT,
                )
            )
        return InstantSeriesFacts(facts=tuple(facts), absences=tuple(absences))

    def _listed_ticker_count(self, cik: str, submission_tickers: Sequence[str]) -> int:
        """Return how many tickers SEC lists for the company, by its ticker file or else its submissions data."""
        listed = self._tickers_listed_under(cik)
        return len(listed) if listed else len({item.strip().upper() for item in submission_tickers})

    def _filings_reaching_back(
        self, snapshot: SecEdgarAnalysisSnapshot, oldest: date, boundary: datetime
    ) -> tuple[dict[str, datetime], dict[str, str]]:
        """Return the acceptance times and forms of the recent filings, with older pages added when they are needed.

        A year-end is reported by the annual filing made after it and by the next year's filing, which repeats it as a
        comparative. The recent block is enough when an annual filing accepted at the boundary or before was filed
        after ``oldest`` and within two years of it. Otherwise the extra pages the submissions data lists are read,
        nearest to that window first, until one is enough or ``_MAX_SUBMISSION_PAGES`` have been read. Only this
        series and the snapshot's search for the anchor (``_add_anchor_pages``) read these pages, so no other
        resolution changes.
        """
        acceptance = dict(snapshot.acceptance_by_accession)
        forms = dict(snapshot.filing_forms)
        dates = dict(snapshot.filing_dates)
        window_end = oldest + timedelta(days=2 * 365)

        def enough() -> bool:
            return any(
                forms.get(accession) in _COMPLETED_ANNUAL_FORMS
                and accepted <= boundary
                and oldest < dates.get(accession, accepted.date()) <= window_end
                for accession, accepted in acceptance.items()
            )

        if enough() or snapshot.cik is None:
            return acceptance, forms
        pages = sorted(
            (page for page in snapshot.submission_pages if page.filing_to > oldest and page.filing_from <= window_end),
            key=lambda page: page.filing_from,
            reverse=True,
        )
        for page in pages[:_MAX_SUBMISSION_PAGES]:
            wrapped = {"filings": {"recent": self._submission_page(snapshot.cik, page)}}
            acceptance.update(_acceptance_times(wrapped))
            forms.update(_submission_strings(wrapped, "form"))
            dates.update(_submission_filing_dates(wrapped))
            if enough():
                break
        return acceptance, forms

    def _with_older_acceptance_times(  # noqa: PLR0913
        self,
        *,
        cik: str,
        pages: tuple[SubmissionPage, ...],
        acceptance: Mapping[str, datetime],
        company_facts: object,
        request: FinancialFactRequest,
        taxonomy: str,
        boundary: datetime,
    ) -> Mapping[str, datetime]:
        """Add the acceptance times of the older annual filings the series needs, from the extra submissions pages.

        A frequent filer's older filings are not in the recent block, so their facts would carry only the end of the
        filing date as their availability. The Company Facts name each annual filing and its filing date; the extra
        page that holds that date is read, for at most the ``observation_count`` newest filings with no acceptance time
        and at most ``_MAX_SUBMISSION_PAGES`` pages, each once per adapter. Nothing is read when every annual filing of
        the series is in the recent block.
        """
        filed = _annual_filing_dates(company_facts, _annual_concept_names(request.field_name, taxonomy))
        newest = sorted(((day, accession) for accession, day in filed.items() if day <= boundary.date()), reverse=True)
        missing = [
            (day, accession) for day, accession in newest[: request.observation_count] if accession not in acceptance
        ]
        needed: list[SubmissionPage] = []
        for day, _accession in missing:
            page = next((item for item in pages if item.filing_from <= day <= item.filing_to), None)
            if page is not None and page not in needed:
                needed.append(page)
        if not needed:
            return acceptance
        merged = dict(acceptance)
        for page in needed[:_MAX_SUBMISSION_PAGES]:
            merged.update(_acceptance_times({"filings": {"recent": self._submission_page(cik, page)}}))
        return merged

    def _submission_page(self, cik: str, page: SubmissionPage) -> object:
        """Fetch one extra submissions page once per adapter; its history never changes except by appending."""
        key = (cik, page.name)
        if key not in self._submission_page_documents:
            self._submission_page_documents[key] = self._fetch_company_document(
                _SUBMISSION_PAGE_URL.format(name=page.name)
            )
        return self._submission_page_documents[key]

    def resolve_security_identity(self, request: SecurityIdentityRequest) -> SecurityIdentity | None:
        """Return current SEC ticker-title and CIK evidence when available."""
        if request.provider_id != SEC_PROVIDER_ID:
            return None
        self._load_ticker_metadata()
        identities = self._security_identities
        if identities is None:
            return None
        return identities.get(request.ticker)

    def _readable_company_facts(
        self, company_facts: object, filings: _FilingColumns, *, cik: str, boundary: datetime
    ) -> object:
        """Return Company Facts as every rule reads them.

        The newest annual report is added when the document lacks it, then each filing's convenience translations are
        left out.

        Raises:
            FinancialProviderError: SEC could not be reached or refused the request.
        """
        return drop_convenience_translations(
            self._with_filing_facts(company_facts, filings, cik=cik, boundary=boundary)
        )

    def _with_filing_facts(
        self, company_facts: object, filings: _FilingColumns, *, cik: str, boundary: datetime
    ) -> object:
        """Add the figures of the newest annual report when Company Facts holds none of that fiscal year.

        The filings of the anchor's fiscal year are tried newest first, so an amendment without financial statements
        gives way to the original. Company Facts is returned unchanged when it holds the year, or when no filing of
        the year gives the statements.

        Raises:
            FinancialProviderError: SEC could not be reached or refused the request.
        """
        held = _accession_taxonomies(company_facts)
        anchor = _anchor_accession(filings.forms, filings.acceptance, filings.report_dates, boundary, held.keys())
        if anchor is None or anchor in held:
            return company_facts
        report_date = filings.report_dates.get(anchor)
        if report_date is None:
            return company_facts
        for accession in _eligible_from(filings.forms, filings.acceptance, boundary):
            filed = filings.filing_dates.get(accession)
            if filed is None or filings.report_dates.get(accession) != report_date:
                continue
            reading = self._filing_reading(
                FilingReference(cik, accession, filings.forms[accession], filed, report_date)
            )
            if reading is not None:
                self._read_from_filing.add(accession)
                return add_filing_facts(company_facts, reading, cik=cik)
        return company_facts

    def _filing_reading(self, filing: FilingReference) -> FilingFacts | None:
        """Return a filing's whole-company figures, reading its instance when they are not stored.

        A filing whose index or instance is missing, too large or unreadable gives ``None``. A failure to reach SEC
        is raised, so that it is not mistaken for a filing without figures.
        """
        stored = self._filing_facts.get(filing.accession)
        if stored is not None:
            return stored
        if filing.accession in self._no_filing_facts:
            return None
        try:
            instance = self._filing_instance(cik=filing.cik, accession=filing.accession)
        except FinancialProviderError as error:
            if error.kind not in {ProviderFailureKind.NO_DATA, ProviderFailureKind.UNEXPECTED_RESPONSE}:
                raise
            instance = None
        reading = None if instance is None else read_filing_facts(instance, filing)
        if reading is None:
            self._no_filing_facts.add(filing.accession)
        else:
            self._filing_facts.put(filing.accession, filing.cik, reading)
        return reading

    def _with_filing_note(self, facts: tuple[ProviderFact, ...]) -> tuple[ProviderFact, ...]:
        """Return ``facts``, each one from a filing's instance or from an earlier company saying so in its notes."""
        facts = tuple(self._with_earlier_company_note(fact) for fact in facts)
        return tuple(
            replace(fact, notes=(*fact.notes, READ_FROM_FILING_NOTE))
            if any(f"accession={accession}" in fact.notes for accession in self._read_from_filing)
            else fact
            for fact in facts
        )

    def _with_earlier_company_note(self, fact: ProviderFact) -> ProviderFact:
        """Return the fact, which says so when it comes from the company that the ticker's company replaced."""
        ticker = normalize_ticker(fact.subject_id)
        if ticker in self._ticker_overrides or not self._earlier_companies:
            return fact
        earlier = self._earlier_companies.get(self._ticker_cik(ticker))
        if earlier is None:
            return fact
        notes = (f"{EARLIER_COMPANY_NOTE}={earlier.explanation}", f"{EARLIER_COMPANY_CIK_NOTE}={earlier.cik}")
        return replace(fact, notes=(*fact.notes, *notes))

    def fetch_facts(self, request: FinancialFactRequest, *, effective_as_of: datetime) -> tuple[ProviderFact, ...]:
        """Return supported SEC facts, or explicit unavailability; a fact of an overridden ticker says so in its notes.

        See ``_fetch_facts`` for the arguments.
        """
        facts = self._with_filing_note(self._fetch_facts(request, effective_as_of=effective_as_of))
        return self._with_override_note(request, facts)

    def fetch_annual_series(self, request: FinancialFactRequest, *, effective_as_of: datetime) -> AnnualSeriesFacts:
        """Return what ``fetch_facts`` returns and, for EPS and diluted shares, the periods left on an earlier basis.

        The earlier-basis facts are reported only when the series itself is not empty; the conflicting period is
        reported whether or not it is.

        Raises:
            FinancialProviderError: A ``no_data`` failure when SEC's ticker list does not include the ticker, because a
                series is read only by a run that needs it.
        """
        left_out = _SeriesLeftOut()
        facts = self._fetch_facts(request, effective_as_of=effective_as_of, left_out=left_out, missing_cik_stops=True)
        earlier = tuple(left_out.earlier_basis) if facts else ()
        return AnnualSeriesFacts(
            facts=self._with_override_note(request, self._with_filing_note(facts)),
            earlier_basis=self._with_override_note(request, self._with_filing_note(earlier)),
            conflicting=self._with_override_note(request, self._with_filing_note(tuple(left_out.conflicting))),
        )

    def _with_override_note(
        self, request: FinancialFactRequest, facts: tuple[ProviderFact, ...]
    ) -> tuple[ProviderFact, ...]:
        """Return ``facts``, each stating that its ticker's CIK came from an override or a link when it did."""
        ticker = normalize_ticker(request.subject_id)
        if ticker in self._ticker_overrides:
            notes: tuple[str, ...] = (f"{CIK_SOURCE_NOTE}={CIK_SOURCE_OVERRIDE}",)
        elif ticker in self._linked:
            link = self._linked[ticker]
            notes = (
                f"{CIK_SOURCE_NOTE}={CIK_SOURCE_FIGI_LINK}",
                f"{LISTING_LINK_FIGI_NOTE}={link.share_class_figi}",
                f"{LISTING_LINK_US_TICKER_NOTE}={link.us_ticker}",
                f"{LISTING_LINK_RESOLVED_NOTE}={link.resolved_at.isoformat()}",
            )
        else:
            return facts
        return tuple(replace(fact, notes=(*fact.notes, *notes)) for fact in facts)

    def _fetch_facts(  # noqa: PLR0911, PLR0912, PLR0915
        self,
        request: FinancialFactRequest,
        *,
        effective_as_of: datetime,
        left_out: _SeriesLeftOut | None = None,
        missing_cik_stops: bool = False,
    ) -> tuple[ProviderFact, ...]:
        """Return supported SEC facts, or explicit unavailability.

        Args:
            request: The provider-neutral fact request.
            effective_as_of: The resolved point-in-time eligibility boundary for
                annual-candidate and balance-sheet-fact filtering. Independent of
                this adapter's own retrieval clock (used only to stamp ``retrieved_at``).
            left_out: When given, receives one fact for each requested EPS or diluted-share period left out, by
                reason: reported only on an earlier basis, or latest versions that disagree.
            missing_cik_stops: When true, a ticker SEC's list does not include raises its ``no_data`` failure for every
                field; otherwise the fields of ``_SEC_FIELDS_WITH_UNAVAILABLE_MISSING_IDENTITY`` give no facts.
        """
        if not self._supports(request):
            return ()

        try:
            try:
                cik = self._resolve_cik(request.subject_id)
            except _MissingCikError:
                if not missing_cik_stops and request.field_name in _SEC_FIELDS_WITH_UNAVAILABLE_MISSING_IDENTITY:
                    return ()
                raise
            # An overridden CIK the ticker file does not list has its tickers read from the submissions data instead.
            sensitive = request.field_name in _SEC_SECURITY_UNIT_SENSITIVE_COMPLETED_ANNUAL_FIELDS
            ticker_text = normalize_ticker(request.subject_id)
            tickers_from_submissions = sensitive and self._names_registrant(ticker_text) and not self._lists_cik(cik)
            listed_tickers = 0 if tickers_from_submissions else len(self._tickers_listed_under(cik))
            if sensitive and not tickers_from_submissions and listed_tickers == 0:
                return ()
            snapshot = _ACTIVE_SNAPSHOT.get()
            if snapshot is not None and snapshot.subject_id == normalize_ticker(request.subject_id):
                if snapshot.cik != cik:
                    return ()
                if snapshot.after_boundary_message is not None:
                    raise FactsNotAvailableAsOf(snapshot.after_boundary_message)
                if request.field_name in _SEC_COMPLETED_ANNUAL_FIELDS and snapshot.taxonomy not in {
                    "us-gaap",
                    "ifrs-full",
                }:
                    if snapshot.anchor_without_facts_message is not None:
                        raise FactsNotAvailableAsOf(snapshot.anchor_without_facts_message)
                    return ()
                company_facts = snapshot.company_facts
                acceptance_by_accession = snapshot.acceptance_by_accession
                provider_now = snapshot.retrieved_at
                anchor_accession = snapshot.latest_annual_accession
                pages = snapshot.submission_pages
                submission_tickers = snapshot.current_tickers
                filing_forms = snapshot.filing_forms
                report_dates = snapshot.report_dates
                boundary = snapshot.as_of
            else:
                cik, company_facts, submissions = self._registrant_documents(ticker_text, cik)
                acceptance_by_accession = _acceptance_times(submissions)
                provider_now = self._clock()
                recent_filings = _FilingColumns(submissions)
                company_facts = self._readable_company_facts(
                    company_facts, recent_filings, cik=cik, boundary=request.as_of or effective_as_of
                )
                anchor_accession = _anchor_accession(
                    recent_filings.forms,
                    acceptance_by_accession,
                    recent_filings.report_dates,
                    request.as_of or effective_as_of,
                    _accession_taxonomies(company_facts).keys(),
                )
                pages = _submission_pages(submissions, cik)
                gap = self._annual_filing_gap(
                    ticker=ticker_text,
                    cik=cik,
                    acceptance=acceptance_by_accession,
                    forms=_submission_strings(submissions, "form"),
                    filing_dates=_submission_filing_dates(submissions),
                    pages=pages,
                    company_facts=company_facts,
                    boundary=request.as_of or effective_as_of,
                )
                if gap is not None:
                    raise FactsNotAvailableAsOf(gap)
                submission_tickers = self._current_tickers(cik, submissions)
                filing_forms = recent_filings.forms
                report_dates = recent_filings.report_dates
                boundary = request.as_of or effective_as_of
            if tickers_from_submissions:
                # SEC's own entry, which may be blank; compared as SEC writes it, not validated.
                listed_tickers = len({item.strip().upper() for item in submission_tickers})
                if listed_tickers == 0:
                    return ()
            if sensitive and listed_tickers > 1:
                self._require_only_common_share(
                    ticker_text,
                    cik=cik,
                    accession=anchor_accession,
                    forms=filing_forms,
                    acceptance=acceptance_by_accession,
                    boundary=boundary,
                )
            taxonomy = snapshot.taxonomy if snapshot is not None and snapshot.taxonomy is not None else "us-gaap"
            if (
                taxonomy == _IFRS_FULL
                and request.basis == "fiscal_year_end"
                and request.field_name in _IFRS_UNMAPPED_BALANCE_SHEET_FIELDS
            ):
                raise UnsupportedMappingError(request.field_name, taxonomy)
            if request.field_name in _IFRS_ONLY_FIELDS and taxonomy != _IFRS_FULL:
                return ()
            # An IFRS filer's preference shares are read as preference capital, from the filing instance.
            if request.field_name is FinancialField.PREFERRED_EQUITY and taxonomy == _IFRS_FULL:
                return ()
            if taxonomy == _IFRS_FULL and request.basis == "fiscal_year_end":
                instance_facts = self._ifrs_instance_facts(
                    request,
                    cik=cik,
                    accession=anchor_accession,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    boundary=request.as_of or effective_as_of,
                )
                if instance_facts is not None:
                    return instance_facts
            if request.field_name in _SEC_COMPLETED_ANNUAL_FIELDS:
                acceptance_by_accession = self._with_older_acceptance_times(
                    cik=cik,
                    pages=pages,
                    acceptance=acceptance_by_accession,
                    company_facts=company_facts,
                    request=request,
                    taxonomy=taxonomy,
                    boundary=request.as_of or effective_as_of,
                )
            if request.field_name in ANNUAL_PERIOD_FIELDS:
                facts = select_annual_period_facts(
                    company_facts,
                    request=request,
                    cik=cik,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    taxonomy=taxonomy,
                    boundary=request.as_of or effective_as_of,
                )
                return _enforce_snapshot_regime(facts, request=request, snapshot=snapshot)
            if request.field_name is FinancialField.OPERATING_CASH_FLOW:
                candidates = _annual_operating_cash_flow_candidates(
                    company_facts,
                    request=request,
                    cik=cik,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    taxonomy=taxonomy,
                )
                facts = _eligible_annual_candidates(candidates, request=request, now=effective_as_of)
                return _enforce_snapshot_regime(facts, request=request, snapshot=snapshot)
            if request.field_name is FinancialField.CAPITAL_EXPENDITURES:
                facts = _longest_capital_expenditure_run(
                    [
                        _eligible_annual_candidates(
                            _annual_capital_expenditure_candidates(
                                company_facts,
                                request=request,
                                cik=cik,
                                acceptance_by_accession=acceptance_by_accession,
                                retrieved_at=provider_now,
                                taxonomy=taxonomy,
                                provider_field=provider_field,
                            ),
                            request=request,
                            now=effective_as_of,
                        )
                        for provider_field in (
                            _US_GAAP_CAPITAL_EXPENDITURE_FIELDS
                            if taxonomy == _US_GAAP
                            else (SEC_IFRS_CAPITAL_EXPENDITURES_FIELD,)
                        )
                    ]
                )
                return _enforce_snapshot_regime(facts, request=request, snapshot=snapshot)
            if request.field_name is FinancialField.EPS:
                candidates = _annual_eps_candidates(
                    company_facts,
                    request=request,
                    cik=cik,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    taxonomy=taxonomy,
                )
                facts = _reconcile_annual_eps(candidates, request=request, now=effective_as_of, left_out=left_out)
                return _enforce_snapshot_regime(facts, request=request, snapshot=snapshot)
            if request.field_name is FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES:
                candidates = _annual_diluted_share_candidates(
                    company_facts,
                    request=request,
                    cik=cik,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    taxonomy=taxonomy,
                )
                facts = _reconcile_annual_eps(candidates, request=request, now=effective_as_of, left_out=left_out)
                return _enforce_snapshot_regime(facts, request=request, snapshot=snapshot)

            if request.field_name is FinancialField.COMMON_SHARES_OUTSTANDING:
                count_classes = partial(
                    self._class_share_count,
                    ticker_text,
                    cik=cik,
                    accession=anchor_accession,
                    company_facts=company_facts,
                    listed_tickers=self._listed_ticker_count(cik, submission_tickers),
                    forms=filing_forms,
                    acceptance=acceptance_by_accession,
                    boundary=boundary,
                )
                if request.basis == COVER_PAGE_BASIS:
                    whole = _cover_page_shares_facts(
                        company_facts,
                        request=request,
                        anchor_accession=anchor_accession,
                        acceptance_by_accession=acceptance_by_accession,
                        retrieved_at=provider_now,
                        now=effective_as_of,
                    )
                    day = None
                else:
                    whole = _common_shares_facts(
                        company_facts,
                        request=request,
                        acceptance_by_accession=acceptance_by_accession,
                        retrieved_at=provider_now,
                        now=effective_as_of,
                    )
                    day = report_dates.get(anchor_accession) if anchor_accession is not None else None
                    if day is None:
                        return whole
                # A count of another year-end is not the anchor's: the classes may still give that one.
                if whole and (day is None or _period_day(whole[0]) == day):
                    return whole
                counted = count_classes(day=day)
                if counted is None or anchor_accession is None or taxonomy != _US_GAAP or counted.day > boundary.date():
                    return whole
                return (
                    _class_shares_fact(
                        request.subject_id,
                        counted,
                        accession=anchor_accession,
                        available_at=acceptance_by_accession[anchor_accession],
                        retrieved_at=provider_now,
                        basis=COVER_PAGE_BASIS if day is None else "fiscal_year_end",
                    ),
                )
            if request.field_name is FinancialField.PREFERRED_SHARES_OUTSTANDING:
                return _preferred_shares_facts(
                    company_facts,
                    request=request,
                    read_instance=partial(self._preferred_share_reading, cik),
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    now=effective_as_of,
                )
            if request.field_name is FinancialField.PREFERRED_EQUITY:
                return _preferred_equity_facts(
                    company_facts,
                    request=request,
                    read_instance=partial(self._preferred_share_reading, cik),
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    now=effective_as_of,
                )

            if request.field_name is FinancialField.INTANGIBLE_ASSETS:
                return _intangible_asset_facts(
                    company_facts,
                    request=request,
                    acceptance_by_accession=acceptance_by_accession,
                    retrieved_at=provider_now,
                    now=effective_as_of,
                )

            candidates = _balance_sheet_fact_candidates(
                company_facts,
                request=request,
                acceptance_by_accession=acceptance_by_accession,
                retrieved_at=provider_now,
            )
            return _select_latest_balance_sheet_fact(candidates, request=request, now=effective_as_of)
        except FinancialProviderError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            msg = f"SEC EDGAR valuation retrieval failed for {request.subject_id}: {exc}"
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID
            ) from exc

    def _supports(self, request: FinancialFactRequest) -> bool:
        if request.provider_id != SEC_PROVIDER_ID or request.subject_kind is not FinancialSubjectKind.SECURITY:
            return False
        if request.field_name in _SEC_COMPLETED_ANNUAL_FIELDS:
            return request.basis == "fiscal_year" and request.observation_count >= 1
        if request.field_name is FinancialField.COMMON_SHARES_OUTSTANDING and request.basis == COVER_PAGE_BASIS:
            return request.observation_count == 1
        return (
            (
                request.field_name in _BALANCE_SHEET_FIELDS
                or request.field_name in _IFRS_ONLY_FIELDS
                or request.field_name in {FinancialField.PREFERRED_EQUITY, FinancialField.INTANGIBLE_ASSETS}
            )
            and request.basis == "fiscal_year_end"
            and request.observation_count == 1
        )

    def _ifrs_instance_facts(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        *,
        cik: str,
        accession: str | None,
        acceptance_by_accession: Mapping[str, datetime],
        retrieved_at: datetime,
        boundary: datetime,
    ) -> tuple[ProviderFact, ...] | None:
        """Serve the balance-sheet inputs of book value from the anchor filing's instance.

        Returns ``None`` when the field is not one of them.

        Raises:
            UnsupportedMappingError: The instance does not reconcile.
            FactsNotAvailableAsOf: The anchor filing was not public at the boundary.
            FinancialProviderError: The filing's index or instance could not be read.
        """
        field_name = request.field_name
        if field_name not in _IFRS_INSTANCE_FIELDS:
            return None
        if accession is None:
            return None
        evidence = self._ifrs_equity_evidence(cik=cik, accession=accession)
        if isinstance(evidence, IfrsEquityRefusal):
            raise UnsupportedMappingError(field_name, _IFRS_FULL)
        available_at = acceptance_by_accession.get(accession)
        period_end = _parse_date_end(evidence.period_end)
        if available_at is None or period_end is None:
            raise UnsupportedMappingError(field_name, _IFRS_FULL)
        if available_at > boundary:
            raise FactsNotAvailableAsOf("The annual report's data was not public at the analysis date.")
        if field_name is FinancialField.INTANGIBLE_ASSETS:
            return (
                _intangible_asset_fact(
                    request,
                    stated=dict(evidence.intangibles),
                    concepts=IFRS_INTANGIBLES,
                    namespace=_IFRS_FULL,
                    filing=_FilingInstant(accession, evidence.currency, retrieved_at, period_end, available_at),
                ),
            )
        value, units, provider_field, currency = {
            FinancialField.STOCKHOLDERS_EQUITY: (
                evidence.owners_equity,
                FinancialUnit.CURRENCY,
                SEC_IFRS_OWNERS_EQUITY_FIELD,
                evidence.currency,
            ),
            FinancialField.PREFERENCE_CAPITAL: (
                evidence.non_ordinary_capital,
                FinancialUnit.CURRENCY,
                SEC_IFRS_NON_ORDINARY_CAPITAL_FIELD,
                evidence.currency,
            ),
            FinancialField.ORDINARY_SHARES_OUTSTANDING: (
                evidence.ordinary_shares,
                FinancialUnit.SHARES,
                SEC_IFRS_ORDINARY_SHARES_FIELD,
                None,
            ),
        }[field_name]
        return (
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=request.subject_id,
                field_name=field_name,
                value=float(value),
                units=units,
                provider_id=SEC_PROVIDER_ID,
                provider_field=provider_field,
                retrieved_at=retrieved_at,
                basis="fiscal_year_end",
                currency=currency,
                observation_period_end=period_end,
                available_at=available_at,
                notes=(
                    _IFRS_ONE_CLASS_PATTERN if evidence.one_class else _IFRS_EVIDENCE_PATTERN,
                    f"accession={accession}",
                    "instance_lines=" + "; ".join(f"{name}={amount}" for name, amount in evidence.lines),
                ),
            ),
        )

    def _ifrs_equity_evidence(self, *, cik: str, accession: str) -> IfrsEquityEvidence | IfrsEquityRefusal:
        """Read the anchor filing's instance once and keep the result for the adapter's life."""
        cached = self._ifrs_evidence.get(accession)
        if cached is not None:
            return cached
        instance = self._filing_instance(cik=cik, accession=accession)
        result: IfrsEquityEvidence | IfrsEquityRefusal = (
            IfrsEquityRefusal.UNREADABLE if instance is None else parse_ifrs_equity(instance)
        )
        self._ifrs_evidence[accession] = result
        return result

    def _preferred_share_reading(
        self, cik: str, accession: str, period_end: date, currency: str
    ) -> PreferredShareReading:
        """Read the company's preferred shares from a filing's instance once and keep the result.

        A filing without an instance says nothing about them.

        Raises:
            FinancialProviderError: The filing's index or instance could not be read.
        """
        cached = self._preferred_readings.get((accession, period_end))
        if cached is not None:
            return cached
        instance = self._filing_instance_if_any(cik=cik, accession=accession)
        reading = (
            PreferredShareReading()
            if instance is None
            else read_preferred_shares(instance, period_end=period_end, currency=currency)
        )
        self._preferred_readings[accession, period_end] = reading
        return reading

    def _filing_instance_if_any(self, *, cik: str, accession: str) -> bytes | None:
        """Return a filing's XBRL instance, or ``None`` when SEC holds none that can be named.

        The last one read is kept, because several inputs of one analysis read the same filing.

        Raises:
            FinancialProviderError: The filing's index or instance could not be read.
        """
        if self._last_instance is None or self._last_instance[0] != accession:
            try:
                instance = self._filing_instance(cik=cik, accession=accession)
            except FinancialProviderError as error:
                if error.kind is not ProviderFailureKind.NO_DATA:
                    raise
                instance = None
            self._last_instance = (accession, instance)
        return self._last_instance[1]

    def _class_share_count(  # noqa: PLR0913
        self,
        ticker: str,
        *,
        day: date | None,
        cik: str,
        accession: str | None,
        company_facts: object,
        listed_tickers: int,
        forms: Mapping[str, str],
        acceptance: Mapping[str, datetime],
        boundary: datetime,
    ) -> ClassShareCount | None:
        """Return the anchor filing's common shares of every class, or ``None`` when they may not be added up.

        The count is that of the balance sheet at ``day``, or of the cover page when ``day`` is ``None``. Classes are
        added only when the filing states one diluted EPS for the company, which shows that a share of each class has
        an equal claim, and when the ticker is the company's only common share that is traded.

        Raises:
            FinancialProviderError: The filing's instance or cover could not be read.
        """
        if accession is None or not _states_one_eps(company_facts, accession):
            return None
        key = (accession, day)
        if key not in self._class_shares:
            instance = self._filing_instance_if_any(cik=cik, accession=accession)
            root = parse_instance(instance) if instance is not None else None
            counted = None
            if root is not None:
                counted = read_cover_class_shares(root) if day is None else read_class_shares_at(root, day)
            self._class_shares[key] = counted
        found = self._class_shares[key]
        if found is not None and listed_tickers > 1:
            try:
                self._require_only_common_share(
                    ticker, cik=cik, accession=accession, forms=forms, acceptance=acceptance, boundary=boundary
                )
            except UnprovenCommonShareError:
                return None
        return found

    def _filing_instance(self, *, cik: str, accession: str) -> bytes | None:
        """Return a filing's XBRL instance, or ``None`` when its index does not name exactly one."""
        folder = filing_folder_url(cik, accession)
        index_text = self._instance_fetcher(
            f"{folder}/index.json",
            headers=self._headers,
            policy=self._filing_policy,
            not_found=ProviderFailureKind.NO_DATA,
            provider_id=SEC_PROVIDER_ID,
        )
        name = instance_file_name(index_text)
        if name is None:
            return None
        return self._instance_fetcher(
            f"{folder}/{name}",
            headers=self._headers,
            policy=self._filing_policy,
            not_found=ProviderFailureKind.NO_DATA,
            provider_id=SEC_PROVIDER_ID,
        ).encode("utf-8")

    def lists_ticker(self, ticker: str) -> bool:
        """Return whether SEC EDGAR can name a company for the ticker.

        Args:
            ticker: The normalized ticker.

        Returns:
            ``True`` when the ticker has a CIK override or SEC's ticker file lists it, under one CIK or several, or it
            is a Canadian-listed ticker linked to a US listing SEC's file holds; ``False`` only when the file was
            loaded and does not list it, there is no override and no link was made.

        Raises:
            FinancialProviderError: What loading SEC's ticker file raises, or what asking for a link raises.
        """
        if ticker in self._ticker_overrides:
            return True
        self._load_ticker_metadata()
        ticker_to_cik = self._ticker_to_cik
        assert ticker_to_cik is not None
        if ticker in ticker_to_cik or ticker in self._ambiguous_tickers:
            return True
        link = self._link_for(ticker)
        return link is not None and link.outcome is ListingLinkOutcome.LINKED

    def _resolve_cik(self, ticker: str) -> str:
        """Return the CIK whose filings stand for a ticker, which is the earlier company's once that is established."""
        cik = self._ticker_cik(ticker)
        earlier = None if ticker in self._ticker_overrides else self._earlier_companies.get(cik)
        return cik if earlier is None else earlier.cik

    def _ticker_cik(self, ticker: str) -> str:
        """Return the CIK a ticker names: its override, else SEC's ticker file, which must list it under one CIK."""
        overridden = self._ticker_overrides.get(ticker)
        if overridden is not None:
            return overridden
        self._load_ticker_metadata()
        ticker_to_cik = self._ticker_to_cik
        assert ticker_to_cik is not None
        ambiguous = self._ambiguous_tickers.get(ticker)
        if ambiguous is not None:
            msg = (
                f"SEC's ticker file lists {ticker} under more than one CIK ({', '.join(ambiguous)}); the file's order "
                f"does not decide. Set an override in {_OVERRIDE_FILE} to name the registrant: "
                f"{_OVERRIDE_EXAMPLE.format(ticker=ticker, cik='<cik>')}."
            )
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.NO_DATA, provider_id=SEC_PROVIDER_ID, message_is_shown=True
            )
        try:
            return ticker_to_cik[ticker]
        except KeyError as exc:
            link = self._link_for(ticker)
            if link is None:
                msg = f"SEC EDGAR has no CIK mapping for ticker {ticker!r}."
                raise _MissingCikError(
                    msg, kind=ProviderFailureKind.NO_DATA, provider_id=SEC_PROVIDER_ID, ticker_unlisted=True
                ) from exc
            if link.cik is None:
                raise _MissingCikError(
                    _unlinked_message(ticker, link),
                    kind=ProviderFailureKind.NO_DATA,
                    provider_id=SEC_PROVIDER_ID,
                    message_is_shown=True,
                    ticker_unlisted=True,
                ) from exc
            return link.cik

    def _names_registrant(self, ticker: str) -> bool:
        """Return whether the ticker names its registrant directly: by an override, or by a link made in this run."""
        return ticker in self._ticker_overrides or ticker in self._linked

    def _link_for(self, ticker: str) -> ListingLinkRecord | None:
        """Return the link record of a Canadian-listed ticker, asking the source only when no fresh record is held.

        Returns ``None`` when there is no source or the ticker is not a Canadian listing. A linked record is also
        remembered for this adapter, so the facts read through it say so. SEC's ticker file must already be loaded.

        Raises:
            FinancialProviderError: What the source raises; nothing is stored then.
        """
        if self._listing_source is None or venue_request(ticker) is None:
            return None
        now = self._clock()
        record = self._listing_links.current(ticker)
        if record is None or not is_fresh(record, now):
            record = self._judge(ticker, self._listing_source.find(ticker), now)
            self._listing_links.put(record)
        if record.cik is not None:
            self._linked[ticker] = record
        return record

    def _judge(self, ticker: str, found: ListingLookup, now: datetime) -> ListingLinkRecord:
        """Settle a source's answer against SEC's ticker file: the US ticker must be listed under exactly one CIK."""
        if found.outcome is not ListingLinkOutcome.LINKED or found.us_ticker is None:
            return ListingLinkRecord(
                ticker, found.outcome, now, share_class_figi=found.share_class_figi, us_ticker=found.us_ticker
            )
        us_ticker = normalize_ticker(found.us_ticker)
        ticker_to_cik = self._ticker_to_cik
        assert ticker_to_cik is not None
        outcome, cik = ListingLinkOutcome.LINKED, ticker_to_cik.get(us_ticker)
        if us_ticker in self._ambiguous_tickers:
            outcome, cik = ListingLinkOutcome.SEC_FILER_AMBIGUOUS, None
        elif cik is None:
            outcome = ListingLinkOutcome.NOT_IN_SEC_LIST
        return ListingLinkRecord(
            ticker, outcome, now, cik=cik, share_class_figi=found.share_class_figi, us_ticker=us_ticker
        )

    def _cik_source(self, ticker: str) -> str:
        """Return where the CIK of a ticker comes from: an override, a link, else SEC's ticker file."""
        if ticker in self._ticker_overrides:
            return CIK_SOURCE_OVERRIDE
        return CIK_SOURCE_FIGI_LINK if ticker in self._linked else CIK_SOURCE_TICKER_FILE

    def _linked_us_ticker(self, ticker: str) -> str | None:
        """Return the US ticker a link made in this run ties the ticker to, when its CIK came from that link."""
        if self._cik_source(ticker) != CIK_SOURCE_FIGI_LINK:
            return None
        return self._linked[ticker].us_ticker

    def _lists_cik(self, cik: str) -> bool:
        """Return whether SEC's ticker file lists any ticker under the CIK."""
        self._load_ticker_metadata()
        return bool(self._tickers_listed_under(cik))

    def _tickers_listed_under(self, cik: str) -> frozenset[str]:
        """Return the tickers SEC's ticker file lists under a company, or under the one that replaced it."""
        successor = next((item.successor_cik for item in self._earlier_companies.values() if item.cik == cik), cik)
        return (self._cik_to_tickers or {}).get(successor, frozenset())

    def _current_tickers(self, cik: str, submissions: object) -> tuple[str, ...]:
        """Return the company's tickers in its submissions data, or those of the company that replaced it."""
        earlier = next((item for item in self._earlier_companies.values() if item.cik == cik), None)
        return _submission_tickers(submissions) if earlier is None else earlier.tickers

    def _registrant_documents(self, ticker: str, cik: str) -> tuple[str, object, object]:
        """Return the CIK whose annual reports stand for the ticker, with its Company Facts and submissions data.

        It is the CIK given, unless that company has only just replaced an earlier one and has filed no annual report.
        """
        facts = self._fetch_registrant_document(_COMPANY_FACTS_URL.format(cik=cik), ticker, cik)
        submissions = self._fetch_registrant_document(_SUBMISSIONS_URL.format(cik=cik), ticker, cik)
        if ticker not in self._ticker_overrides:
            for candidate in _earlier_company_candidates(facts, submissions, cik):
                found = self._earlier_company(candidate, facts, submissions, cik)
                if found is not None:
                    self._earlier_companies[cik] = found[0]
                    return found[0].cik, found[1], found[2]
        return cik, facts, submissions

    def _earlier_company(
        self, candidate: str, successor_facts: object, successor_submissions: object, successor_cik: str
    ) -> tuple[EarlierCompany, object, object] | None:
        """Return the company ``candidate`` with its documents when the filings prove that the successor replaced it."""
        try:
            submissions = self._fetch_company_document(_SUBMISSIONS_URL.format(cik=candidate))
        except FinancialProviderError as exc:
            if exc.kind is ProviderFailureKind.NO_DATA:
                return None  # a filing agent, which has no filings of its own
            raise
        filings = _FilingColumns(submissions)
        quarterly = {item for item, form in _submission_strings(successor_submissions, "form").items()} & {
            item for item, form in filings.forms.items() if form == QUARTERLY_FORM
        }
        if not quarterly:
            return None
        now = self._clock()
        self._add_anchor_pages(filings, cik=candidate, pages=_submission_pages(submissions, candidate), boundary=now)
        annual = next(iter(_eligible_from(filings.forms, filings.acceptance, now)), None)
        year_end = filings.report_dates.get(annual) if annual is not None else None
        if annual is None or year_end is None:
            return None
        facts = self._fetch_company_document(_COMPANY_FACTS_URL.format(cik=candidate))
        own = {
            item
            for item, form in _submission_strings(successor_submissions, "form").items()
            if form == QUARTERLY_FORM and item not in filings.forms
        }
        if not states_the_same_year_end(
            successor_facts, facts, own_reports=own, annual_report=annual, year_end=year_end
        ):
            return None
        names = [_document_text(item, "name") for item in (submissions, successor_submissions)]
        company = EarlierCompany(
            cik=candidate,
            name=names[0] or f"CIK {candidate}",
            successor_cik=successor_cik,
            successor_name=names[1] or f"CIK {successor_cik}",
            tickers=_submission_tickers(successor_submissions),
            year_end=year_end,
        )
        return company, facts, submissions

    def _fetch_registrant_document(self, url: str, ticker: str, cik: str) -> object:
        """Fetch one document of the registrant a ticker names; an override SEC lacks is named in the error."""
        try:
            return self._fetch_company_document(url)
        except FinancialProviderError as exc:
            if exc.kind is not ProviderFailureKind.NO_DATA or not self._names_registrant(ticker):
                raise
            how = (
                f"The override {ticker} = {int(cik)} in {_OVERRIDE_FILE}"
                if (ticker in self._ticker_overrides)
                else f"The link of {ticker} to its US listing"
            )
            msg = f"{how} names a CIK ({cik}) for which SEC has no company data."
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.NO_DATA, provider_id=SEC_PROVIDER_ID, message_is_shown=True
            ) from exc

    def _annual_filing_gap(  # noqa: PLR0913
        self,
        *,
        ticker: str,
        cik: str,
        acceptance: Mapping[str, datetime],
        forms: Mapping[str, str],
        filing_dates: Mapping[str, date],
        pages: tuple[SubmissionPage, ...],
        company_facts: object,
        boundary: datetime,
    ) -> str | None:
        """Decide whether the registrant has no annual report, or none by the boundary.

        The recent block of the submissions data is incomplete evidence, so it never decides alone that no annual report
        exists: a registrant has filed none only when neither source shows one, the submissions data lists no annual
        form and no Company Facts observation was reported on an annual form. With extra submission pages (older
        filings that were not read) an absence is established only when the boundary is earlier than every filing the
        data dates, the pages' ``filingFrom`` included: nothing was filed by then. Otherwise the older filings may hold
        an annual report, and the existing paging finds the annual ones, so nothing is decided here. Nothing is decided
        either when an annual filing has no acceptance time.

        Returns:
            ``None`` when an annual report was accepted at or before the boundary or the absence is not established;
            otherwise the message for a registrant that had filed no annual report by the boundary.

        Raises:
            FinancialProviderError: Of kind ``no_data``, when the registrant has filed no annual report at all, a
                submissions listing with no filings included; the message names the CIK, where it came from and the
                override that names another registrant.
        """
        if ticker in self._ticker_overrides:
            source = "an override"
        else:
            source = "a link to its US listing" if ticker in self._linked else "SEC's ticker file"
        override = f"If {ticker} stands for another registrant, set an override in {_OVERRIDE_FILE}: " + (
            _OVERRIDE_EXAMPLE.format(ticker=ticker, cik="<cik>")
        )
        before = f"The registrant CIK {cik} that {ticker} names (from {source})"
        if pages:
            dated = [filing_dates.get(accession) or _accepted_date(acceptance, accession) for accession in forms]
            if None in dated:
                return None
            earliest = min([*(item for item in dated if item is not None), *(page.filing_from for page in pages)])
            if boundary.date() >= earliest:
                return None
            return (
                f"{before} had filed nothing by the boundary {boundary.date().isoformat()}; its earliest filing is "
                f"dated {earliest.isoformat()}. {override}."
            )
        annual = [accession for accession, form in forms.items() if form in _COMPLETED_ANNUAL_FORMS]
        if not annual:
            if _reports_annual_form(company_facts):
                return None
            msg = f"{before} has filed no annual report. {override}."
            raise FinancialProviderError(
                msg, kind=ProviderFailureKind.NO_DATA, provider_id=SEC_PROVIDER_ID, message_is_shown=True
            )
        accepted = [acceptance.get(accession) for accession in annual]
        if any(item is None or item <= boundary for item in accepted):
            return None
        first = min(
            filing_dates.get(accession, stamp.date())
            for accession, stamp in zip(annual, accepted, strict=True)
            if stamp is not None
        )
        return (
            f"{before} filed its first annual report on {first.isoformat()}, "
            f"after the boundary {boundary.date().isoformat()}. {override}."
        )

    def _fetch_company_document(self, url: str) -> object:
        """Fetch one per-company SEC document, whose HTTP 404 means SEC has nothing for the company."""
        document = self._fetch_json(
            url, headers=self._headers, not_found=ProviderFailureKind.NO_DATA, provider_id=SEC_PROVIDER_ID
        )
        _require_mapping(document, "company")
        return document

    def _load_ticker_metadata(self) -> None:
        """Load SEC ticker mappings and descriptive identities only once per adapter."""
        if self._ticker_to_cik is not None:
            return
        payload = self._fetch_json(
            _COMPANY_TICKERS_URL,
            headers=self._headers,
            not_found=ProviderFailureKind.UNEXPECTED_RESPONSE,
            provider_id=SEC_PROVIDER_ID,
        )
        _require_mapping(payload, "company-ticker")
        resolved_at = self._clock()
        rows = _ticker_rows(payload)
        self._ticker_to_cik = _ticker_cik_map(rows)
        self._ambiguous_tickers = _ambiguous_ticker_ciks(rows)
        self._cik_to_tickers = _cik_tickers_map(rows)
        self._security_identities = _ticker_identity_map(rows, resolved_at=resolved_at)

    def _require_only_common_share(  # noqa: PLR0913
        self,
        ticker: str,
        *,
        cik: str,
        accession: str | None,
        forms: Mapping[str, str],
        acceptance: Mapping[str, datetime],
        boundary: datetime,
    ) -> None:
        """Require the anchor annual report's cover to show that ``ticker`` is the company's only common share.

        The SEC's ticker list does not say which of a company's tickers is a common share, so a per-share figure of a
        company with several tickers is used only on this proof. A Canadian-listed ticker is looked for under the US
        ticker of its listing link. A ticker renamed since the anchor filing is proved as ``resolve_cover_listing``
        proves it.

        Raises:
            UnprovenCommonShareError: When the cover does not give the proof, with the reason.
            FinancialProviderError: On a transport fault while reading a cover.
        """
        cover_ticker = self._linked_us_ticker(ticker) or ticker
        finding = CommonShareFinding.COVER_UNUSABLE
        form = forms.get(accession) if accession is not None else None
        accepted_at = acceptance.get(accession) if accession is not None else None
        if accession is not None and form and accepted_at is not None and accepted_at <= boundary:
            cached = self._cover_text(cik, accession)
            if cached is not None:
                text, url, retrieved_at = cached
                finding = read_common_share_finding(
                    text,
                    ticker=cover_ticker,
                    cik=cik,
                    accession=accession,
                    form=form,
                    accepted_at=accepted_at,
                    boundary=boundary,
                    source_url=url,
                    retrieved_at=retrieved_at,
                )
                if finding is CommonShareFinding.NOT_LISTED:
                    unlisted = ListingResolution(reason=CoverUnavailableReason.NO_REGISTRATION_TABLE)
                    renamed = self._renamed_listing(
                        cover_ticker,
                        cik=cik,
                        acceptance=acceptance,
                        forms=forms,
                        anchor=(accession, form, text),
                        fallback=unlisted,
                    )
                    if renamed is not unlisted:
                        finding = CommonShareFinding.ONLY_COMMON_SHARE
        if finding is not CommonShareFinding.ONLY_COMMON_SHARE:
            msg = _SEVERAL_TICKERS + _UNPROVEN_SHARE_MESSAGES[finding].format(ticker=ticker)
            raise UnprovenCommonShareError(msg)


def _earlier_company_candidates(company_facts: object, submissions: object, cik: str) -> tuple[str, ...]:
    """Return the companies that may have come before ``cik``, or nothing when it has filed an annual report itself."""
    forms = _submission_strings(submissions, "form")
    if (
        _submission_pages(submissions, cik)
        or any(form in _COMPLETED_ANNUAL_FORMS for form in forms.values())
        or _reports_annual_form(company_facts)
    ):
        return ()
    return candidate_ciks(forms, cik)


def _document_text(document: object, name: str) -> str:
    """Return one text of an SEC document, or an empty one."""
    value = document.get(name) if isinstance(document, Mapping) else None
    return " ".join(value.split()) if isinstance(value, str) else ""


def _reports_annual_form(company_facts: object) -> bool:
    """Return whether any Company Facts observation was reported on an annual form."""
    facts = company_facts.get("facts") if isinstance(company_facts, Mapping) else None
    if not isinstance(facts, Mapping):
        return False
    for concepts in facts.values():
        if not isinstance(concepts, Mapping):
            continue
        for concept in concepts.values():
            units = concept.get("units") if isinstance(concept, Mapping) else None
            if not isinstance(units, Mapping):
                continue
            for observations in units.values():
                if isinstance(observations, Sequence) and not isinstance(observations, (str, bytes)):
                    for observation in observations:
                        if isinstance(observation, Mapping) and observation.get("form") in _COMPLETED_ANNUAL_FORMS:
                            return True
    return False


def _accepted_date(acceptance: Mapping[str, datetime], accession: str) -> date | None:
    """Return the date a filing was accepted, or ``None`` when the data gives no acceptance time."""
    stamp = acceptance.get(accession)
    return None if stamp is None else stamp.date()


def _require_mapping(payload: object, name: str) -> None:
    """Reject an SEC document that is not a JSON object, which is not the form the adapter reads."""
    if not isinstance(payload, Mapping):
        msg = f"SEC {name} document is not a JSON object."
        raise FinancialProviderError(msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID)


def _resolve_sec_user_agent(user_agent: str) -> str:
    """Return the declared SEC identity, rejecting an empty one."""
    if not user_agent.strip():
        msg = "SEC EDGAR requires a declared User-Agent; pass a non-empty user_agent."
        raise ValueError(msg)
    return user_agent.strip()


class _TickerRow(NamedTuple):
    """One row of SEC's ticker file, with the CIK as SEC writes it and the exchange as SEC writes it, or ``None``."""

    cik: object
    name: object
    ticker: object
    exchange: object


_TICKER_FILE_FIELDS = ("cik", "name", "ticker", "exchange")


def _ticker_rows(payload: object) -> tuple[_TickerRow, ...]:
    """Read the rows of SEC ``company_tickers_exchange.json``, refusing a layout other than the expected one."""
    if not isinstance(payload, Mapping):
        msg = "SEC company-ticker payload is not an object."
        raise ValueError(msg)
    fields, data = payload.get("fields"), payload.get("data")
    if (
        not isinstance(fields, (list, tuple))
        or tuple(fields) != _TICKER_FILE_FIELDS
        or not isinstance(data, (list, tuple))
    ):
        msg = f"SEC company-ticker document does not have the fields {_TICKER_FILE_FIELDS} and a data list."
        raise FinancialProviderError(msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=SEC_PROVIDER_ID)
    rows: list[_TickerRow] = []
    for item in data:
        if isinstance(item, (list, tuple)) and len(item) == len(_TICKER_FILE_FIELDS):
            rows.append(_TickerRow(*item))
    return tuple(rows)


def _row_cik(row: _TickerRow) -> str | None:
    """Return the row's zero-padded CIK, or ``None`` when SEC wrote none that is a number."""
    if isinstance(row.cik, bool) or not isinstance(row.cik, (int, str)):
        return None
    cik_text = str(row.cik).strip()
    return cik_text.zfill(10) if cik_text.isdigit() else None


# The outcomes that show no SEC registrant to read; an override file cannot help, because it needs a CIK.
_NO_SEC_FILER_OUTCOMES = frozenset({ListingLinkOutcome.NO_US_LISTING, ListingLinkOutcome.NOT_IN_SEC_LIST})


def _unlinked_message(ticker: str, record: ListingLinkRecord) -> str:
    """Return the reason shown for a Canadian-listed ticker that no link could be made for."""
    details = {
        ListingLinkOutcome.TICKER_NOT_FOUND: f"OpenFIGI knows no common stock under {ticker}.",
        ListingLinkOutcome.SHARE_CLASS_AMBIGUOUS: f"OpenFIGI gives {ticker} more than one share class.",
        ListingLinkOutcome.NO_US_LISTING: (
            f"OpenFIGI shows no US listing of the share class of {ticker} ({record.share_class_figi})."
        ),
        ListingLinkOutcome.US_LISTING_AMBIGUOUS: (
            f"OpenFIGI shows more than one US listing of the share class of {ticker} ({record.share_class_figi})."
        ),
        ListingLinkOutcome.NOT_IN_SEC_LIST: (f"its US listing {record.us_ticker} is not in SEC EDGAR's ticker list."),
        ListingLinkOutcome.SEC_FILER_AMBIGUOUS: (
            f"SEC EDGAR's ticker list names its US listing {record.us_ticker} under more than one CIK."
        ),
    }
    if record.outcome in _NO_SEC_FILER_OUTCOMES:
        return (
            f"SEC EDGAR's ticker list does not include {ticker}, and {ticker} could not be linked to a US listing: "
            f"{details[record.outcome]} This application reads company statements from SEC filings only. "
            "A company that files only in Canada is not supported."
        )
    example = _OVERRIDE_EXAMPLE.format(ticker=ticker, cik="<cik>")
    return (
        f"SEC EDGAR's ticker list does not include {ticker}, and {ticker} could not be linked to a US listing: "
        f"{details[record.outcome]} SEC EDGAR lists companies under their US ticker symbols only. To read {ticker} "
        f"as a registrant you name, set an override in {_OVERRIDE_FILE}: {example}."
    )


def _ticker_cik_map(rows: Sequence[_TickerRow]) -> dict[str, str]:
    """Map each ticker in SEC's ticker file to its zero-padded CIK."""
    result: dict[str, str] = {}
    for row in rows:
        cik = _row_cik(row)
        if not isinstance(row.ticker, str) or cik is None:
            continue
        # SEC's own entry, which may be blank; compared as SEC writes it, not validated.
        result[row.ticker.strip().upper()] = cik
    return result


def _ambiguous_ticker_ciks(rows: Sequence[_TickerRow]) -> dict[str, tuple[str, ...]]:
    """Return, for every ticker SEC's file lists under more than one CIK, those CIKs zero-padded and sorted."""
    found: dict[str, set[str]] = {}
    for row in rows:
        cik = _row_cik(row)
        if not isinstance(row.ticker, str) or cik is None:
            continue
        # SEC's own entry, which may be blank; compared as SEC writes it, not validated.
        found.setdefault(row.ticker.strip().upper(), set()).add(cik)
    return {ticker: tuple(sorted(ciks)) for ticker, ciks in found.items() if len(ciks) > 1}


def _cik_tickers_map(rows: Sequence[_TickerRow]) -> dict[str, frozenset[str]]:
    """Map each zero-padded CIK in SEC's ticker file to its distinct listed tickers."""
    mutable: dict[str, set[str]] = {}
    for row in rows:
        cik = _row_cik(row)
        if not isinstance(row.ticker, str) or cik is None:
            continue
        # SEC's own entry, which may be blank; compared as SEC writes it, not validated.
        ticker_text = row.ticker.strip().upper()
        if ticker_text:
            mutable.setdefault(cik, set()).add(ticker_text)
    return {cik: frozenset(tickers) for cik, tickers in mutable.items()}


def _ticker_identity_map(rows: Sequence[_TickerRow], *, resolved_at: datetime) -> dict[str, SecurityIdentity]:
    """Build identity snapshots from SEC's ticker file: the name, the CIK and the exchange SEC lists today.

    A row whose exchange is missing or blank gives a ``None`` listing venue; any other exchange is served as SEC
    writes it, trimmed of surrounding space.
    """
    result: dict[str, SecurityIdentity] = {}
    for row in rows:
        cik = _row_cik(row)
        if not isinstance(row.ticker, str) or not isinstance(row.name, str) or cik is None:
            continue
        # SEC's own entry, which may be blank; compared as SEC writes it, not validated.
        ticker_text = row.ticker.strip().upper()
        if not ticker_text or not row.name.strip():
            continue
        exchange = row.exchange.strip() if isinstance(row.exchange, str) else ""
        result[ticker_text] = SecurityIdentity(
            ticker=ticker_text,
            instrument_name=row.name,
            issuer_identifier=cik,
            provider_id=SEC_PROVIDER_ID,
            listing_venue=exchange or None,
            resolved_at=resolved_at,
        )
    return result


def _submission_strings(payload: object, field_name: str) -> dict[str, str]:
    """Retain exact recent-filing fields without guessing historical filenames."""
    if not isinstance(payload, Mapping):
        return {}
    filings = payload.get("filings")
    if not isinstance(filings, Mapping):
        return {}
    recent = filings.get("recent")
    if not isinstance(recent, Mapping):
        return {}
    accessions, values = recent.get("accessionNumber"), recent.get(field_name)
    if not isinstance(accessions, (list, tuple)) or not isinstance(values, (list, tuple)):
        return {}
    return {
        accession: value
        for accession, value in zip(accessions, values, strict=False)
        if isinstance(accession, str) and isinstance(value, str)
    }


def _submission_filing_dates(payload: object) -> dict[str, date]:
    """Return accession -> SEC filing date for recent submissions, skipping any value that is not a date."""
    result: dict[str, date] = {}
    for accession, value in _submission_strings(payload, "filingDate").items():
        try:
            result[accession] = date.fromisoformat(value)
        except ValueError:
            continue
    return result


def taxonomy_of_provider_field(provider_field: str) -> str | None:
    """Return the taxonomy of a provider field the adapter emits for a financial fact, or ``None``.

    Two forms are read: the plain ``<taxonomy>:<concept>`` (``us-gaap:Assets``), and the derived form the adapter gives
    a value built from several concepts, ``derived:`` followed by the parts joined by ``-``
    (``derived:us-gaap:CommonStockSharesIssued-us-gaap:TreasuryStockCommonShares``), which has the taxonomy its parts
    share. A derived field whose parts are on different taxonomies, and any other form (the cover-page ``dei`` field,
    an inferred field, a bare name), has no taxonomy.
    """
    plain = _PLAIN_PROVIDER_FIELD.fullmatch(provider_field)
    if plain is not None:
        return provider_field.partition(":")[0]
    derived = _DERIVED_PROVIDER_FIELD.fullmatch(provider_field)
    if derived is None:
        return None
    taxonomies = {part.partition(":")[0] for part in _PART_BOUNDARY.split(derived.group("parts"))}
    return next(iter(taxonomies)) if len(taxonomies) == 1 else None


def _submission_report_dates(payload: object) -> dict[str, date]:
    """Return accession -> report date (the fiscal period end) for recent submissions, skipping any non-date value."""
    result: dict[str, date] = {}
    for accession, value in _submission_strings(payload, "reportDate").items():
        try:
            result[accession] = date.fromisoformat(value)
        except ValueError:
            continue
    return result


# The concepts each completed-annual field reads, per taxonomy, so that the filings that report them can be listed.
_ANNUAL_CONCEPT_NAMES: Mapping[FinancialField, Mapping[str, tuple[str, ...]]] = {
    FinancialField.OPERATING_CASH_FLOW: {
        "us-gaap": (
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ),
        "ifrs-full": ("CashFlowsFromUsedInOperatingActivities",),
    },
    FinancialField.CAPITAL_EXPENDITURES: {
        "us-gaap": (
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PaymentsToAcquireProductiveAssets",
            "PaymentsToAcquireOtherProductiveAssets",
        ),
        "ifrs-full": ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",),
    },
    FinancialField.EPS: {"us-gaap": ("EarningsPerShareDiluted",), "ifrs-full": ("DilutedEarningsLossPerShare",)},
    FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES: {
        "us-gaap": ("WeightedAverageNumberOfDilutedSharesOutstanding",),
        "ifrs-full": ("AdjustedWeightedAverageShares",),
    },
}


def _annual_concept_names(field_name: FinancialField, taxonomy: str) -> tuple[str, ...]:
    """Return the concepts a completed-annual field reads under a taxonomy."""
    return _ANNUAL_CONCEPT_NAMES.get(field_name, {}).get(taxonomy, ()) or annual_concepts(field_name, taxonomy)


def _annual_filing_dates(payload: object, concepts: tuple[str, ...]) -> dict[str, date]:
    """Return accession -> filing date for the annual filings that report any of ``concepts`` in Company Facts."""
    found: dict[str, date] = {}
    if not isinstance(payload, Mapping):
        return found
    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return found
    for namespace in facts.values():
        if not isinstance(namespace, Mapping):
            continue
        for name in concepts:
            units = namespace.get(name)
            units = units.get("units") if isinstance(units, Mapping) else None
            for observations in units.values() if isinstance(units, Mapping) else ():
                for observation in observations if isinstance(observations, Sequence) else ():
                    if not isinstance(observation, Mapping) or observation.get("form") not in _COMPLETED_ANNUAL_FORMS:
                        continue
                    accession, filed = observation.get("accn"), observation.get("filed")
                    if isinstance(accession, str) and isinstance(filed, str):
                        try:
                            found[accession] = date.fromisoformat(filed)
                        except ValueError:
                            continue
    return found


def _submission_pages(payload: object, cik: str) -> tuple[SubmissionPage, ...]:
    """Return the extra submissions pages the issuer's own document lists, skipping any entry that is not usable.

    A page is usable when its name is the issuer's own `CIK<cik>-submissions-NNN.json` and its filing range is valid.
    """
    filings = payload.get("filings") if isinstance(payload, Mapping) else None
    listed = filings.get("files") if isinstance(filings, Mapping) else None
    if not isinstance(listed, Sequence) or isinstance(listed, (str, bytes)):
        return ()
    pages: list[SubmissionPage] = []
    for entry in listed:
        if not isinstance(entry, Mapping):
            continue
        name, first, last = entry.get("name"), entry.get("filingFrom"), entry.get("filingTo")
        if not isinstance(name, str) or not isinstance(first, str) or not isinstance(last, str):
            continue
        matched = _SUBMISSION_PAGE_NAME.match(name)
        try:
            filing_from, filing_to = date.fromisoformat(first), date.fromisoformat(last)
        except ValueError:
            continue
        if matched is None or matched.group(1) != cik or filing_from > filing_to:
            continue
        pages.append(SubmissionPage(name, filing_from, filing_to))
    return tuple(pages)


def _submission_tickers(payload: object) -> tuple[str, ...]:
    """Retain current issuer symbols for positive request identity confirmation."""
    tickers = payload.get("tickers") if isinstance(payload, Mapping) else None
    return tuple(value for value in tickers if isinstance(value, str)) if isinstance(tickers, (list, tuple)) else ()


def _acceptance_times(payload: object) -> dict[str, datetime]:
    """Return accession -> EDGAR acceptance timestamp for recent submissions."""
    if not isinstance(payload, Mapping):
        return {}
    filings = payload.get("filings")
    if not isinstance(filings, Mapping):
        return {}
    recent = filings.get("recent")
    if not isinstance(recent, Mapping):
        return {}

    accessions = recent.get("accessionNumber")
    accepted = recent.get("acceptanceDateTime")
    if not isinstance(accessions, Sequence) or isinstance(accessions, (str, bytes)):
        return {}
    if not isinstance(accepted, Sequence) or isinstance(accepted, (str, bytes)):
        return {}

    result: dict[str, datetime] = {}
    for accession, timestamp in zip(accessions, accepted, strict=False):
        if not isinstance(accession, str) or not isinstance(timestamp, str):
            continue
        parsed = _parse_sec_acceptance_datetime(timestamp)
        if parsed is not None:
            result[accession] = parsed
    return result


def _freeze_json(value: object) -> object:
    """Recursively freeze a JSON-compatible payload without changing values."""
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze_json(item) for key, item in value.items()})
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return tuple(_freeze_json(item) for item in value)
    return value


def _accession_taxonomies(payload: object) -> dict[str, frozenset[str]]:
    """Return exact SEC taxonomy namespaces observed for each accession."""
    if not isinstance(payload, Mapping):
        return {}
    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return {}
    mutable: dict[str, set[str]] = {}
    for namespace in ("us-gaap", "ifrs-full"):
        concepts = facts.get(namespace)
        if not isinstance(concepts, Mapping):
            continue
        for concept in concepts.values():
            if not isinstance(concept, Mapping):
                continue
            units = concept.get("units")
            if not isinstance(units, Mapping):
                continue
            for observations in units.values():
                if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
                    continue
                for observation in observations:
                    if not isinstance(observation, Mapping):
                        continue
                    accession = observation.get("accn")
                    if isinstance(accession, str) and accession:
                        mutable.setdefault(accession, set()).add(namespace)
    return {accession: frozenset(namespaces) for accession, namespaces in mutable.items()}


class _FilingColumns:
    """The per-filing columns of the submissions data read so far: the recent block, then any extra pages added."""

    def __init__(self, payload: object) -> None:
        self.acceptance: dict[str, datetime] = {}
        self.forms: dict[str, str] = {}
        self.filing_dates: dict[str, date] = {}
        self.report_dates: dict[str, date] = {}
        self.primary_documents: dict[str, str] = {}
        self.add(payload)

    def add(self, payload: object) -> None:
        """Add the filings of one submissions document (the recent block, or an extra page wrapped as one)."""
        self.acceptance.update(_acceptance_times(payload))
        self.forms.update(_submission_strings(payload, "form"))
        self.filing_dates.update(_submission_filing_dates(payload))
        self.report_dates.update(_submission_report_dates(payload))
        self.primary_documents.update(_submission_strings(payload, "primaryDocument"))

    def has_original(self, boundary: datetime) -> bool:
        """Return whether an original annual report (not an amendment) was accepted at or before ``boundary``."""
        return _anchor_accession(self.forms, self.acceptance, self.report_dates, boundary) is not None


def _eligible_from(
    forms: Mapping[str, str], acceptance_by_accession: Mapping[str, datetime], as_of: datetime
) -> tuple[str, ...]:
    """Return the annual accessions among ``forms`` accepted at or before ``as_of``, latest first."""
    eligible: list[tuple[datetime, str]] = []
    for accession, form in forms.items():
        if form not in _COMPLETED_ANNUAL_FORMS:
            continue
        accepted_at = acceptance_by_accession.get(accession)
        if accepted_at is not None and accepted_at <= as_of:
            eligible.append((accepted_at, accession))
    return tuple(accession for _, accession in sorted(eligible, reverse=True))


def _anchor_accession(
    forms: Mapping[str, str],
    acceptance_by_accession: Mapping[str, datetime],
    report_dates: Mapping[str, date],
    as_of: datetime,
    accessions_with_facts: Collection[str] | None = None,
) -> str | None:
    """Return the anchor annual filing's accession at ``as_of``, or ``None`` when no original annual report exists.

    The annual filings accepted at or before ``as_of`` are read newest first. The first original (a form that is not an
    amendment) fixes the anchor's fiscal year, matched on the filing's report date. The anchor is the newest filing of
    that fiscal year, so it is an amendment of that year when one was accepted after the original. An amendment of an
    older fiscal year is never the anchor, however recently it was filed. An original with no report date is the anchor
    itself, because no amendment can be matched to it.

    When ``accessions_with_facts`` is given (the accessions that Company Facts holds facts for), the anchor is the
    newest filing of the fiscal year that has facts: an amendment that only completes the report (its Part III, for
    example) carries none, and the original's facts are the year's financial statements. When no filing of the year
    has facts, the newest filing is the anchor, as before.
    """
    eligible = _eligible_from(forms, acceptance_by_accession, as_of)
    original = next((accession for accession in eligible if not forms[accession].endswith("/A")), None)
    if original is None:
        return None
    year_end = report_dates.get(original)
    if year_end is None:
        return original
    same_year = [accession for accession in eligible if report_dates.get(accession) == year_end]
    if accessions_with_facts is None:
        return same_year[0]
    return next((accession for accession in same_year if accession in accessions_with_facts), same_year[0])


def _holds_annual_facts(payload: object, boundary: date) -> bool:
    """Return whether Company Facts holds a us-gaap or ifrs-full fact of an annual report filed by ``boundary``."""
    facts = payload.get("facts") if isinstance(payload, Mapping) else None
    if not isinstance(facts, Mapping):
        return False
    latest = boundary.isoformat()
    for namespace in ("us-gaap", "ifrs-full"):
        concepts = facts.get(namespace)
        if not isinstance(concepts, Mapping):
            continue
        for concept in concepts.values():
            units = concept.get("units") if isinstance(concept, Mapping) else None
            if not isinstance(units, Mapping):
                continue
            for observations in units.values():
                if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
                    continue
                for observation in observations:
                    if not isinstance(observation, Mapping) or observation.get("form") not in _COMPLETED_ANNUAL_FORMS:
                        continue
                    filed = observation.get("filed")
                    if isinstance(filed, str) and filed <= latest:
                        return True
    return False


def _anchor_without_facts_message(
    anchor: str | None,
    accession_taxonomies: Mapping[str, frozenset[str]],
    company_facts: object,
    filings: _FilingColumns,
    boundary: datetime,
) -> str | None:
    """Return the message for a newest annual report that Company Facts does not hold yet, or ``None``.

    It applies when no filing of the anchor's fiscal year has facts while an earlier annual report does: the newest
    report has not reached SEC's structured data, and an earlier year's facts are not used in its place. The earlier
    report is found in Company Facts itself, because a company that files very often has pushed it off the recent
    block of its submissions data. A filer none of whose annual reports has facts gets no message: nothing says the
    facts are coming, so the plain absence of the field is reported.
    """
    if anchor is None or anchor in accession_taxonomies:
        return None
    if not _holds_annual_facts(company_facts, boundary.date()):
        return None
    form = filings.forms.get(anchor, "annual report")
    filed = filings.filing_dates.get(anchor)
    detail = f"{form}, filed {filed.isoformat()}" if filed is not None else form
    return (
        f"The company's newest annual report ({detail}) is not yet in SEC's structured financial data, "
        "so none of its figures can be read yet. Figures of an earlier year are not used in its place."
    )


def _enforce_snapshot_regime(
    facts: tuple[ProviderFact, ...],
    *,
    request: FinancialFactRequest,
    snapshot: SecEdgarAnalysisSnapshot | None,
) -> tuple[ProviderFact, ...]:
    """Reject facts or requested spans not proven homogeneous in the locked taxonomy.

    The check covers the facts an analysis uses: those of the newest ``observation_count`` period ends. One of them
    resting on a filing that is not proven to tag only the locked taxonomy rejects everything. A fact older than
    that, from such a filing, is left out and the rest stay, so an old change of accounting standard does not
    discard the recent years.
    """
    if snapshot is None:
        return facts
    if snapshot.taxonomy not in {"us-gaap", "ifrs-full"}:
        return ()
    expected_taxonomy = frozenset({snapshot.taxonomy})

    def homogeneous(fact: ProviderFact) -> bool:
        accession = _note_value(fact.notes, "accession")
        return accession is None or snapshot.accession_taxonomies.get(accession, frozenset()) == expected_taxonomy

    period_ends = sorted({fact.observation_period_end for fact in facts if fact.observation_period_end}, reverse=True)
    in_use = set(period_ends[: request.observation_count])
    if any(not homogeneous(fact) for fact in facts if fact.observation_period_end in in_use):
        return ()
    facts = tuple(fact for fact in facts if fact.observation_period_end in in_use or homogeneous(fact))
    if len(facts) < request.observation_count:
        # An amendment that holds no facts, such as one that only completes the report, says nothing about the taxonomy.
        relevant = [
            accession
            for accession in snapshot.eligible_annual_accessions
            if accession in snapshot.accession_taxonomies or not snapshot.filing_forms.get(accession, "").endswith("/A")
        ][: request.observation_count]
        if any(
            snapshot.accession_taxonomies.get(accession, frozenset()) != expected_taxonomy for accession in relevant
        ):
            return ()
    return facts


def _note_value(notes: Sequence[str], key: str) -> str | None:
    """Read one exact ``key=value`` provenance note."""
    prefix = f"{key}="
    return next((note.removeprefix(prefix) for note in notes if note.startswith(prefix)), None)


def _annual_eps_candidates(  # noqa: PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    taxonomy: str = "us-gaap",
) -> tuple[ProviderFact, ...]:
    """Parse annual ``EarningsPerShareDiluted`` Company Facts observations."""
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    if not _company_facts_matches_cik(payload, cik):
        return ()

    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return ()
    namespace = facts.get(taxonomy)
    if not isinstance(namespace, Mapping):
        return ()
    concept_name = "DilutedEarningsLossPerShare" if taxonomy == "ifrs-full" else "EarningsPerShareDiluted"
    provider_field = SEC_IFRS_EPS_FIELD if taxonomy == "ifrs-full" else SEC_EPS_FIELD
    eps = namespace.get(concept_name)
    if not isinstance(eps, Mapping):
        return ()
    units = eps.get("units")
    if not isinstance(units, Mapping):
        return ()

    result: list[ProviderFact] = []
    for unit_name, observations in units.items():
        currency = _currency_from_sec_unit(unit_name)
        if currency is None:
            continue
        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        context = _AnnualEpsParseContext(
            request=request,
            cik=cik,
            currency=currency,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=provider_field,
        )
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            fact = _parse_eps_observation(
                observation,
                context=context,
            )
            if fact is not None:
                result.append(fact)
    return tuple(result)


def _annual_diluted_share_candidates(  # noqa: PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    taxonomy: str = "us-gaap",
) -> tuple[ProviderFact, ...]:
    """Parse exact-concept annual weighted-average diluted-share facts."""
    if not isinstance(payload, Mapping) or not _company_facts_matches_cik(payload, cik):
        return ()
    facts = payload.get("facts")
    namespace = facts.get(taxonomy) if isinstance(facts, Mapping) else None
    concept_name = (
        "AdjustedWeightedAverageShares"
        if taxonomy == "ifrs-full"
        else "WeightedAverageNumberOfDilutedSharesOutstanding"
    )
    provider_field = (
        SEC_IFRS_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD
        if taxonomy == "ifrs-full"
        else SEC_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD
    )
    concept = namespace.get(concept_name) if isinstance(namespace, Mapping) else None
    units = concept.get("units") if isinstance(concept, Mapping) else None
    observations = units.get("shares") if isinstance(units, Mapping) else None
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        return ()
    result: list[ProviderFact] = []
    for observation in observations:
        if not isinstance(observation, Mapping):
            continue
        fact = _parse_diluted_share_observation(
            observation,
            request=request,
            cik=cik,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=provider_field,
        )
        if fact is not None:
            result.append(fact)
    return tuple(result)


def _annual_operating_cash_flow_candidates(  # noqa: PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    taxonomy: str = "us-gaap",
) -> tuple[ProviderFact, ...]:
    """Return the completed-annual operating cash flow, with the continuing operations of a year that has no total.

    A US-GAAP filer with discontinued operations can state only the cash flow of its continuing operations for a year.
    That figure is used for a fiscal year-end that no observation of the total concept covers.
    """
    if taxonomy == _IFRS_FULL:
        return _operating_cash_flow_observations(
            payload,
            request=request,
            cik=cik,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=SEC_IFRS_OPERATING_CASH_FLOW_FIELD,
        )
    total, continuing = (
        _operating_cash_flow_observations(
            payload,
            request=request,
            cik=cik,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=provider_field,
        )
        for provider_field in (SEC_OPERATING_CASH_FLOW_FIELD, SEC_CONTINUING_OPERATING_CASH_FLOW_FIELD)
    )
    boundary = request.as_of or retrieved_at
    covered = {
        fact.observation_period_end for fact in total if fact.available_at is not None and fact.available_at <= boundary
    }
    return (*total, *(fact for fact in continuing if fact.observation_period_end not in covered))


def _operating_cash_flow_observations(  # noqa: PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    provider_field: str,
) -> tuple[ProviderFact, ...]:
    """Parse the completed-annual operating-cash-flow observations of the concept that ``provider_field`` names."""
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    if not _company_facts_matches_cik(payload, cik):
        return ()

    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return ()
    taxonomy, _, concept_name = provider_field.partition(":")
    namespace = facts.get(taxonomy)
    if not isinstance(namespace, Mapping):
        return ()
    concept = namespace.get(concept_name)
    if not isinstance(concept, Mapping):
        return ()
    units = concept.get("units")
    if not isinstance(units, Mapping):
        return ()

    result: list[ProviderFact] = []
    for unit_name, observations in units.items():
        currency = _currency_from_sec_monetary_unit(unit_name)
        if currency is None:
            continue
        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        context = _AnnualCashFlowParseContext(
            request=request,
            cik=cik,
            currency=currency,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=provider_field,
        )
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            fact = _parse_operating_cash_flow_observation(
                observation,
                context=context,
            )
            if fact is not None:
                result.append(fact)
    return tuple(result)


def _annual_capital_expenditure_candidates(  # noqa: PLR0912, PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    taxonomy: str = "us-gaap",
    provider_field: str = SEC_CAPITAL_EXPENDITURES_FIELD,
) -> tuple[ProviderFact, ...]:
    """Parse the completed-annual capital-expenditure payments of the concept that ``provider_field`` names."""
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    if not _company_facts_matches_cik(payload, cik):
        return ()

    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return ()
    namespace = facts.get(taxonomy)
    if not isinstance(namespace, Mapping):
        return ()
    concept = namespace.get(provider_field.partition(":")[2])
    if not isinstance(concept, Mapping):
        return ()
    units = concept.get("units")
    if not isinstance(units, Mapping):
        return ()

    result: list[ProviderFact] = []
    for unit_name, observations in units.items():
        currency = _currency_from_sec_monetary_unit(unit_name)
        if currency is None:
            continue
        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        context = _AnnualCashFlowParseContext(
            request=request,
            cik=cik,
            currency=currency,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            provider_field=provider_field,
        )
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            fact = _parse_capital_expenditure_observation(observation, context=context)
            if fact is not None:
                result.append(fact)
    return tuple(result)


def _company_facts_matches_cik(payload: Mapping[object, object], expected_cik: str) -> bool:
    """Return whether Company Facts declares the exact resolved CIK and an entity."""
    payload_cik = payload.get("cik")
    entity_name = payload.get("entityName")
    if not isinstance(payload_cik, (int, str)) or not isinstance(entity_name, str) or not entity_name.strip():
        return False
    cik_text = str(payload_cik).strip()
    return cik_text.isdigit() and cik_text.zfill(10) == expected_cik


def _parse_operating_cash_flow_observation(  # noqa: PLR0911
    observation: Mapping[object, object],
    *,
    context: _AnnualCashFlowParseContext,
) -> ProviderFact | None:
    """Parse one exact-concept annual operating-cash-flow observation."""
    form = observation.get("form")
    if form not in _COMPLETED_ANNUAL_FORMS or observation.get("fp") != "FY":
        return None

    value = observation.get("val")
    start = observation.get("start")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    numeric_value = float(value)
    if not math.isfinite(numeric_value):
        return None
    if not all(isinstance(item, str) for item in (start, end, accession, filed)):
        return None

    start_text = cast(str, start)
    end_text = cast(str, end)
    accession_text = cast(str, accession)
    filed_text = cast(str, filed)
    period_start = _parse_date_start(start_text)
    period_end = _parse_date_end(end_text)
    if period_start is None or period_end is None or not _is_completed_annual_period(period_start, period_end):
        return None

    available_at = context.acceptance_by_accession.get(accession_text)
    if available_at is None:
        available_at = _parse_sec_filed_date_end(filed_text)
        if available_at is None:
            return None
        availability_note = (
            "availability_source=SEC filed date end in America/New_York, converted to UTC; "
            "acceptanceDateTime unavailable"
        )
    else:
        availability_note = "availability_source=SEC submissions acceptanceDateTime, normalized to UTC"

    provider_fy = observation.get("fy")
    fiscal_year = period_end.year
    provider_fact_id = f"{accession_text}:{context.provider_field}:{context.currency}:{start_text}:{end_text}"
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=context.request.subject_id,
        field_name=FinancialField.OPERATING_CASH_FLOW,
        value=numeric_value,
        units=FinancialUnit.CURRENCY,
        provider_id=SEC_PROVIDER_ID,
        provider_field=context.provider_field,
        retrieved_at=context.retrieved_at,
        basis="fiscal_year",
        currency=context.currency,
        observation_period_start=period_start,
        observation_period_end=period_end,
        available_at=available_at,
        notes=(
            f"cik={context.cik}",
            f"accession={accession_text}",
            f"form={form}",
            f"provider_fiscal_year={provider_fy}"
            if isinstance(provider_fy, (int, str))
            else "provider_fiscal_year=unknown",
            "fiscal_year_source=calendar year containing exact SEC period end",
            "definition=net cash provided by or used in all operating activities; signed raw value preserved",
            availability_note,
        ),
        fiscal_year=fiscal_year,
        period_kind=PeriodKind.COMPLETED_ANNUAL,
        accounting_scope=AccountingScope.CONSOLIDATED,
        provider_fact_id=provider_fact_id,
    )


_CAPEX_DEFINITIONS: Mapping[str, str] = {
    SEC_CAPITAL_EXPENDITURES_FIELD: "definition=cash paid to acquire property, plant, and equipment; "
    "non-negative raw value preserved",
    SEC_IFRS_CAPITAL_EXPENDITURES_FIELD: "definition=cash paid to acquire property, plant, and equipment; "
    "non-negative raw value preserved",
    SEC_OTHER_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD: "definition=cash paid to acquire productive assets, under "
    "the concept for other productive assets because the filer uses neither usual concept; non-negative raw value "
    "preserved",
    SEC_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD: "definition=cash paid to acquire productive assets, which can "
    "include intangible assets the filer reports with property and equipment; non-negative raw value preserved",
}


def _parse_capital_expenditure_observation(  # noqa: PLR0911
    observation: Mapping[object, object],
    *,
    context: _AnnualCashFlowParseContext,
) -> ProviderFact | None:
    """Parse one non-negative exact-concept annual PP&E payment observation."""
    form = observation.get("form")
    if form not in _COMPLETED_ANNUAL_FORMS or observation.get("fp") != "FY":
        return None

    value = observation.get("val")
    start = observation.get("start")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    numeric_value = float(value)
    if not math.isfinite(numeric_value) or numeric_value < 0:
        return None
    if not all(isinstance(item, str) for item in (start, end, accession, filed)):
        return None

    start_text = cast(str, start)
    end_text = cast(str, end)
    accession_text = cast(str, accession)
    filed_text = cast(str, filed)
    period_start = _parse_date_start(start_text)
    period_end = _parse_date_end(end_text)
    if period_start is None or period_end is None or not _is_completed_annual_period(period_start, period_end):
        return None

    available_at = context.acceptance_by_accession.get(accession_text)
    if available_at is None:
        available_at = _parse_sec_filed_date_end(filed_text)
        if available_at is None:
            return None
        availability_note = (
            "availability_source=SEC filed date end in America/New_York, converted to UTC; "
            "acceptanceDateTime unavailable"
        )
    else:
        availability_note = "availability_source=SEC submissions acceptanceDateTime, normalized to UTC"

    provider_fy = observation.get("fy")
    provider_fact_id = f"{accession_text}:{context.provider_field}:{context.currency}:{start_text}:{end_text}"
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=context.request.subject_id,
        field_name=FinancialField.CAPITAL_EXPENDITURES,
        value=numeric_value,
        units=FinancialUnit.CURRENCY,
        provider_id=SEC_PROVIDER_ID,
        provider_field=context.provider_field,
        retrieved_at=context.retrieved_at,
        basis="fiscal_year",
        currency=context.currency,
        observation_period_start=period_start,
        observation_period_end=period_end,
        available_at=available_at,
        notes=(
            f"cik={context.cik}",
            f"accession={accession_text}",
            f"form={form}",
            f"provider_fiscal_year={provider_fy}"
            if isinstance(provider_fy, (int, str))
            else "provider_fiscal_year=unknown",
            "fiscal_year_source=calendar year containing exact SEC period end",
            _CAPEX_DEFINITIONS[context.provider_field],
            availability_note,
        ),
        fiscal_year=period_end.year,
        period_kind=PeriodKind.COMPLETED_ANNUAL,
        accounting_scope=AccountingScope.CONSOLIDATED,
        capital_expenditure_sign=CapitalExpenditureSign.POSITIVE_EXPENDITURE,
        provider_fact_id=provider_fact_id,
    )


def _concept_run(facts: Sequence[ProviderFact], newest_end: date) -> int:
    """Return how many consecutive annual periods ``facts`` cover, counting back from the one ending ``newest_end``."""
    starts_by_end: dict[date, set[date]] = {}
    for fact in facts:
        assert fact.observation_period_start is not None
        assert fact.observation_period_end is not None
        starts_by_end.setdefault(fact.observation_period_end.date(), set()).add(fact.observation_period_start.date())
    run = 0
    end = newest_end
    while end in starts_by_end:
        run += 1
        previous = {start - timedelta(days=1) for start in starts_by_end[end]}
        earlier_ends = [day for day in previous if day in starts_by_end]
        if not earlier_ends:
            break
        end = max(earlier_ends)
    return run


def _longest_capital_expenditure_run(
    concepts: Sequence[tuple[ProviderFact, ...]],
) -> tuple[ProviderFact, ...]:
    """Return the facts of the one capital-expenditure concept that covers the longer run of the newest periods.

    ``concepts`` are in priority order; the first wins a tie. The run counts the consecutive annual periods a concept
    covers back from the newest annual period any concept reports. Facts of two concepts are never returned
    together, because the broader concept can include intangible assets the narrower one excludes. The third concept,
    other productive assets, can be a small line beside either of the first two, so it is used only when neither of
    them reports the newest period.
    """
    newest = [cast(datetime, fact.observation_period_end).date() for facts in concepts for fact in facts]
    if not newest:
        return ()
    newest_end = max(newest)
    runs = [_concept_run(facts, newest_end) for facts in concepts[:_USUAL_CAPITAL_EXPENDITURE_CONCEPTS]]
    if not any(runs):
        runs = [_concept_run(facts, newest_end) for facts in concepts]
    return concepts[runs.index(max(runs))]


def _is_completed_annual_period(period_start: datetime, period_end: datetime) -> bool:
    """Return whether exact dates have a plausible completed fiscal-year duration."""
    inclusive_days = (period_end.date() - period_start.date()).days + 1
    return _MIN_ANNUAL_DURATION_DAYS <= inclusive_days <= _MAX_ANNUAL_DURATION_DAYS


def _eligible_annual_candidates(
    facts: tuple[ProviderFact, ...],
    *,
    request: FinancialFactRequest,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Retain annual candidates knowable at the boundary in stable evidence order.

    Restatements and equal-rank duplicates deliberately remain present. The C2
    annual-series resolver owns evidence-aware grouping, latest-version
    selection, deterministic identical-duplicate handling, and ambiguity.
    """
    boundary = request.as_of or now
    eligible = (
        fact
        for fact in facts
        if fact.observation_period_end is not None
        and fact.available_at is not None
        and fact.observation_period_end <= boundary
        and fact.available_at <= boundary
    )
    return tuple(
        sorted(
            eligible,
            key=lambda fact: (
                cast(datetime, fact.observation_period_end),
                cast(datetime, fact.observation_period_start),
                cast(datetime, fact.available_at),
                fact.provider_fact_id or "",
            ),
        )
    )


def _balance_sheet_concept_units(
    payload: Mapping[object, object],
    concept_name: str,
    namespace: str = _US_GAAP,
) -> Mapping[object, object] | None:
    """Return the SEC units mapping for one balance-sheet concept of a taxonomy (US-GAAP unless stated)."""
    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return None
    us_gaap = facts.get(namespace)
    if not isinstance(us_gaap, Mapping):
        return None
    concept = us_gaap.get(concept_name)
    if not isinstance(concept, Mapping):
        return None
    units = concept.get("units")
    if not isinstance(units, Mapping):
        return None
    return units


def _balance_sheet_fact_candidates(  # noqa: PLR0912, PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    namespace: str = _US_GAAP,
    concept_override: str | None = None,
    refused: list[tuple[datetime, datetime]] | None = None,
) -> tuple[ProviderFact, ...]:
    """Parse fiscal-year-end SEC facts used by the conservative BVPS derivation.

    An IFRS concept (``concept_override`` with ``namespace="ifrs-full"``) is read from the annual forms of a foreign
    private issuer as well; the US-GAAP concepts keep the 10-K forms.

    A share count that the fact check refuses (see ``_refused_share_count``) makes no fact. When ``refused`` is given,
    the period end and availability time of each such value are appended to it.
    """
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)

    mapping = _BALANCE_SHEET_FIELDS.get(request.field_name)
    if mapping is None:
        return ()
    concept_name, expected_unit = mapping
    if concept_override is not None:
        concept_name = concept_override

    units = _balance_sheet_concept_units(payload, concept_name, namespace) or {}

    result: list[ProviderFact] = []
    for unit_name, observations in units.items():
        currency: str | None
        if expected_unit is FinancialUnit.CURRENCY:
            currency = _currency_from_sec_monetary_unit(unit_name)
            if currency is None:
                continue
        else:
            if unit_name != "shares":
                continue
            currency = None

        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        context = _BalanceSheetParseContext(
            request=request,
            provider_field=f"{namespace}:{concept_name}",
            unit=expected_unit,
            currency=currency,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            forms=_COMPLETED_ANNUAL_FORMS if namespace == _IFRS_FULL else _BALANCE_SHEET_FORMS,
            refused=refused,
        )
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            fact = _parse_balance_sheet_observation(
                observation,
                context=context,
            )
            if fact is not None:
                result.append(fact)
    if request.field_name is FinancialField.STOCKHOLDERS_EQUITY and concept_override is None:
        result.extend(
            _derived_stockholders_equity(
                payload,
                request=request,
                acceptance_by_accession=acceptance_by_accession,
                retrieved_at=retrieved_at,
                filed=result,
            )
        )
    return tuple(result)


def _derived_stockholders_equity(
    payload: Mapping[object, object],
    *,
    request: FinancialFactRequest,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    filed: Sequence[ProviderFact],
) -> tuple[ProviderFact, ...]:
    """Derive stockholders' equity for the year-ends where no filing knowable at the boundary tags it.

    Each value is total equity less the noncontrolling interest of one filing, at one date and in one currency. A
    filing that tags no noncontrolling interest gives its total equity, and only when nothing else in it points to
    outside owners: a missing noncontrolling interest alone is never read as zero.
    """
    filed_periods = {
        fact.observation_period_end
        for fact in filed
        if request.as_of is None or (fact.available_at is not None and fact.available_at <= request.as_of)
    }
    total, noncontrolling = (
        _single_values(
            _balance_sheet_fact_candidates(
                payload,
                request=request,
                acceptance_by_accession=acceptance_by_accession,
                retrieved_at=retrieved_at,
                concept_override=concept,
            )
        )
        for concept in (_TOTAL_EQUITY_CONCEPT, _NONCONTROLLING_INTEREST_CONCEPT)
    )
    found: list[ProviderFact] = []
    for key in sorted(total):
        accession, period_end, _ = key
        if period_end in filed_periods:
            continue
        if key in noncontrolling:
            found.append(_stockholders_equity_from(total[key], noncontrolling[key]))
        elif not points_to_outside_owners(payload, accession, period_end.date()):
            found.append(
                replace(
                    total[key],
                    notes=(
                        *total[key].notes,
                        "the filing tags total equity only, and nothing in it belongs to outside owners",
                    ),
                )
            )
    return tuple(found)


def _single_values(facts: Sequence[ProviderFact]) -> dict[tuple[str, datetime, str], ProviderFact]:
    """Return the facts by filing, period end and currency, leaving out a key whose values disagree."""
    grouped: dict[tuple[str, datetime, str], list[ProviderFact]] = {}
    for fact in facts:
        accession = fact.notes[0].removeprefix("accession=")
        key = (accession, cast(datetime, fact.observation_period_end), cast(str, fact.currency))
        grouped.setdefault(key, []).append(fact)
    return {key: items[0] for key, items in grouped.items() if len({item.value for item in items}) == 1}


def _stockholders_equity_from(total: ProviderFact, noncontrolling: ProviderFact) -> ProviderFact:
    """Build the derived stockholders' equity from the two terms of one filing."""
    value = float(Decimal(str(total.value)) - Decimal(str(noncontrolling.value)))
    sources = tuple(
        ProviderAmountSource(
            subject_id=term.subject_id,
            provider_id=SEC_PROVIDER_ID,
            provider_field=term.provider_field,
            value=term.value,
            currency=cast(str, term.currency),
            retrieved_at=term.retrieved_at,
            observation_period_end=cast(datetime, term.observation_period_end),
            available_at=cast(datetime, term.available_at),
            provider_fact_id=cast(str, term.provider_fact_id),
        )
        for term in (total, noncontrolling)
    )
    return replace(
        total,
        value=value,
        provider_field=SEC_DERIVED_STOCKHOLDERS_EQUITY_FIELD,
        source_facts=sources,
        source_transformation=_STOCKHOLDERS_EQUITY_DERIVATION,
        notes=(
            *total.notes,
            f"derivation={_STOCKHOLDERS_EQUITY_DERIVATION}",
            "every term tagged at the same date in the same filing",
        ),
        provider_fact_id=(
            f"{total.notes[0].removeprefix('accession=')}:{SEC_DERIVED_STOCKHOLDERS_EQUITY_FIELD}:"
            f"{total.currency}:{cast(datetime, total.observation_period_end).date().isoformat()}"
        ),
    )


def _share_concept_observations(
    payload: Mapping[object, object],
    *,
    concept_name: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
) -> tuple[_SecShareObservation, ...]:
    """Parse raw share observations without imposing semantic-field invariants."""
    units = _balance_sheet_concept_units(payload, concept_name)
    if units is None:
        return ()
    observations = units.get("shares")
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        return ()

    result: list[_SecShareObservation] = []
    provider_field = f"us-gaap:{concept_name}"
    for observation in observations:
        if not isinstance(observation, Mapping):
            continue
        parsed = _parse_share_observation(
            observation,
            provider_field=provider_field,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
        )
        if parsed is not None:
            result.append(parsed)
    return tuple(result)


def _parse_share_observation(  # noqa: PLR0911
    observation: Mapping[object, object],
    *,
    provider_field: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
) -> _SecShareObservation | None:
    """Parse one raw fiscal-year-end share observation."""
    if observation.get("form") not in _BALANCE_SHEET_FORMS:
        return None

    value = observation.get("val")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    numeric_value = float(value)
    if not math.isfinite(numeric_value):
        return None
    if not all(isinstance(item, str) for item in (end, accession, filed)):
        return None

    period_end = _parse_date_end(cast(str, end))
    if period_end is None:
        return None
    accession_text = cast(str, accession)
    available_at = acceptance_by_accession.get(accession_text)
    if available_at is None:
        available_at = _parse_date_end(cast(str, filed))
    if available_at is None:
        return None

    return _SecShareObservation(
        value=numeric_value,
        provider_field=provider_field,
        accession=accession_text,
        retrieved_at=retrieved_at,
        observation_period_end=period_end,
        available_at=available_at,
    )


def _select_latest_share_observation(
    observations: tuple[_SecShareObservation, ...],
    *,
    request: FinancialFactRequest,
    now: datetime,
) -> tuple[_SecShareObservation, ...]:
    """Select one unambiguous latest raw share observation at the boundary."""
    boundary = request.as_of or now
    eligible = tuple(
        observation
        for observation in observations
        if observation.observation_period_end <= boundary and observation.available_at <= boundary
    )
    if not eligible:
        return ()

    latest_period = max(observation.observation_period_end for observation in eligible)
    period_observations = tuple(
        observation for observation in eligible if observation.observation_period_end == latest_period
    )
    latest_available = max(observation.available_at for observation in period_observations)
    latest_version = tuple(
        observation for observation in period_observations if observation.available_at == latest_available
    )
    if len({observation.value for observation in latest_version}) != 1:
        return ()
    return (latest_version[0],)


def _common_shares_facts(
    payload: object,
    *,
    request: FinancialFactRequest,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Resolve period-end common shares directly or as issued minus treasury shares."""
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)

    refused: list[tuple[datetime, datetime]] = []
    direct = _balance_sheet_fact_candidates(
        payload,
        request=request,
        acceptance_by_accession=acceptance_by_accession,
        retrieved_at=retrieved_at,
        refused=refused,
    ) + _balance_sheet_fact_candidates(
        payload,
        request=request,
        acceptance_by_accession=acceptance_by_accession,
        retrieved_at=retrieved_at,
        namespace=_IFRS_FULL,
        concept_override=IFRS_SHARES_OUTSTANDING_CONCEPT,
        refused=refused,
    )
    selected_direct = _unless_newer_refused(
        _select_latest_balance_sheet_fact(direct, request=request, now=now),
        refused,
        request=request,
        now=now,
    )
    if selected_direct:
        return selected_direct

    issued = _select_latest_share_observation(
        _share_concept_observations(
            payload,
            concept_name=SHARES_ISSUED_CONCEPT,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
        ),
        request=request,
        now=now,
    )
    treasury = _select_latest_share_observation(
        _share_concept_observations(
            payload,
            concept_name=TREASURY_SHARES_CONCEPT,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
        ),
        request=request,
        now=now,
    )
    if len(issued) != 1 or len(treasury) != 1:
        return ()

    issued_fact = issued[0]
    treasury_fact = treasury[0]
    if issued_fact.observation_period_end != treasury_fact.observation_period_end:
        return ()
    if issued_fact.value <= 0 or treasury_fact.value < 0:
        return ()

    derived_value = issued_fact.value - treasury_fact.value
    if derived_value <= 0:
        return ()

    return (
        ProviderFact(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=request.subject_id,
            field_name=FinancialField.COMMON_SHARES_OUTSTANDING,
            value=derived_value,
            units=FinancialUnit.SHARES,
            provider_id=SEC_PROVIDER_ID,
            provider_field=SEC_DERIVED_COMMON_SHARES_FIELD,
            retrieved_at=max(issued_fact.retrieved_at, treasury_fact.retrieved_at),
            basis="fiscal_year_end",
            observation_period_end=issued_fact.observation_period_end,
            available_at=max(issued_fact.available_at, treasury_fact.available_at),
            source_facts=tuple(_share_source_fact(item, request) for item in (issued_fact, treasury_fact)),
            source_transformation="common shares issued - treasury common shares",
            notes=(
                "derivation=common shares outstanding = common shares issued - treasury common shares",
                f"issued_source={issued_fact.provider_field}; accession={issued_fact.accession}; "
                f"value={issued_fact.value}",
                f"treasury_source={treasury_fact.provider_field}; accession={treasury_fact.accession}; "
                f"value={treasury_fact.value}",
                "same-period source observations required; no cover-date DEI share substitution applied",
            ),
        ),
    )


def _cover_page_shares_facts(  # noqa: PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    anchor_accession: str | None,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Return the cover-page share count of the anchor annual filing, or nothing.

    The count is used only where the filing tags exactly one non-dimensional total (Company Facts holds no dimensional
    value, so a filer that reports its classes separately has none here). Its own date, the date of the cover page, is
    the share-count date; it is not a balance-sheet fact and the year-end path never returns it.
    """
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    if anchor_accession is None:
        return ()
    boundary = request.as_of or now
    available_at = acceptance_by_accession.get(anchor_accession)
    if available_at is None or available_at > boundary:
        return ()
    units = _balance_sheet_concept_units(payload, "EntityCommonStockSharesOutstanding", "dei")
    observations = units.get("shares") if units is not None else None
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        return ()
    found: set[tuple[str, float]] = set()
    for observation in observations:
        if not isinstance(observation, Mapping) or observation.get("accn") != anchor_accession:
            continue
        value, end = observation.get("val"), observation.get("end")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isinstance(end, str):
            continue
        found.add((end, float(value)))
    if len(found) != 1:
        return ()
    end_text, value_number = next(iter(found))
    period_end = _parse_date_end(end_text)
    if period_end is None or period_end > boundary or not math.isfinite(value_number) or value_number <= 0:
        return ()
    return (
        ProviderFact(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=request.subject_id,
            field_name=FinancialField.COMMON_SHARES_OUTSTANDING,
            value=value_number,
            units=FinancialUnit.SHARES,
            provider_id=SEC_PROVIDER_ID,
            provider_field=SEC_COVER_PAGE_SHARES_FIELD,
            retrieved_at=retrieved_at,
            basis=COVER_PAGE_BASIS,
            observation_period_end=period_end,
            available_at=available_at,
            notes=(
                f"accession={anchor_accession}",
                "definition=cover-page common shares outstanding of the anchor annual filing "
                "as one non-dimensional total",
                "not a balance-sheet fact; for market capitalization only; its own date is the share-count date",
            ),
            provider_fact_id=f"{anchor_accession}:{SEC_COVER_PAGE_SHARES_FIELD}:shares:{end_text}",
        ),
    )


def _period_day(fact: ProviderFact) -> date | None:
    """Return the date a balance-sheet fact is for."""
    return fact.observation_period_end.date() if fact.observation_period_end is not None else None


def _states_one_eps(company_facts: object, accession: str) -> bool:
    """Return whether a filing states a diluted EPS for the company as a whole.

    Company Facts holds only what a filing states for the company as a whole, never what it states for one class.
    """
    units = (
        _balance_sheet_concept_units(company_facts, "EarningsPerShareDiluted")
        if isinstance(company_facts, Mapping)
        else None
    )
    return any(
        isinstance(observation, Mapping) and observation.get("accn") == accession
        for observations in (units or {}).values()
        if isinstance(observations, Sequence)
        for observation in observations
    )


def _class_shares_fact(  # noqa: PLR0913
    subject_id: str,
    counted: ClassShareCount,
    *,
    accession: str,
    available_at: datetime,
    retrieved_at: datetime,
    basis: str,
) -> ProviderFact:
    """Return the common share count that adds up the classes of one filing, keeping each class as a source."""
    day = counted.day.isoformat()
    provider_field = SEC_COVER_PAGE_CLASS_SHARES_FIELD if basis == COVER_PAGE_BASIS else SEC_CLASS_COMMON_SHARES_FIELD
    concept = provider_field.partition(":")[2]
    period_end = cast(datetime, _parse_date_end(day))
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=subject_id,
        field_name=FinancialField.COMMON_SHARES_OUTSTANDING,
        value=float(counted.total),
        units=FinancialUnit.SHARES,
        provider_id=SEC_PROVIDER_ID,
        provider_field=provider_field,
        retrieved_at=retrieved_at,
        basis=basis,
        observation_period_end=period_end,
        available_at=available_at,
        source_facts=tuple(
            ProviderShareSource(
                subject_id=subject_id,
                provider_id=SEC_PROVIDER_ID,
                provider_field=f"{concept}[{member}]",
                value=float(count),
                retrieved_at=retrieved_at,
                observation_period_end=period_end,
                available_at=available_at,
                provider_fact_id=f"{accession}:{concept}[{member}]:shares:{day}",
            )
            for member, count in counted.classes
        ),
        source_transformation=CLASS_SHARES_TRANSFORMATION,
        notes=(
            f"accession={accession}",
            "share_classes=" + "; ".join(f"{member}={count}" for member, count in counted.classes),
            "the classes are added because the filing states one diluted EPS for all of them and one class is traded",
        ),
        provider_fact_id=f"{accession}:{provider_field}:shares:{day}",
    )


def _all_absent(request: InstantSeriesRequest, reason: InstantAbsenceReason, detail: str) -> InstantSeriesFacts:
    """Report every requested year-end as absent for one reason."""
    return InstantSeriesFacts(
        absences=tuple(InstantAbsence(period_end=day, reason=reason, detail=detail) for day in request.period_ends)
    )


def _share_source_fact(item: _SecShareObservation, request: FinancialFactRequest) -> ProviderShareSource:
    """Preserve exact raw share observations behind the adapter derivation."""
    return ProviderShareSource(
        subject_id=request.subject_id,
        value=item.value,
        provider_id=SEC_PROVIDER_ID,
        provider_field=item.provider_field,
        retrieved_at=item.retrieved_at,
        observation_period_end=item.observation_period_end,
        available_at=item.available_at,
        provider_fact_id=f"{item.accession}:{item.provider_field}:shares:{item.observation_period_end.date()}",
    )


def _preferred_shares_facts(  # noqa: PLR0911, PLR0912, PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    read_instance: Callable[[str, date, str], PreferredShareReading],
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Resolve explicit preferred shares or one of the verified zero-preferred evidence shapes.

    Company Facts leaves out what a filing states for each share class, so its silence proves zero only when the
    equity lines add up. In the other shapes the filing's own instance must show no preferred shares either.
    When nothing else settles it, an instance that gives no figure above zero about preferred shares for the year or its
    end is the evidence that there are none.
    """
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)

    refused: list[tuple[datetime, datetime]] = []
    direct = _balance_sheet_fact_candidates(
        payload,
        request=request,
        acceptance_by_accession=acceptance_by_accession,
        retrieved_at=retrieved_at,
        refused=refused,
    )
    selected_direct = _unless_newer_refused(
        _select_latest_balance_sheet_fact(direct, request=request, now=now),
        refused,
        request=request,
        now=now,
    )
    equity_request = replace(request, field_name=FinancialField.STOCKHOLDERS_EQUITY)
    selected_equity = _select_latest_balance_sheet_fact(
        _balance_sheet_fact_candidates(
            payload,
            request=equity_request,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
        ),
        request=equity_request,
        now=now,
    )
    anchor = selected_equity[0] if len(selected_equity) == 1 else None
    # A count of an older year-end says nothing about the newest annual report.
    if selected_direct and (
        anchor is None or selected_direct[0].observation_period_end == anchor.observation_period_end
    ):
        return selected_direct
    if anchor is None or anchor.observation_period_end is None or anchor.available_at is None:
        return ()
    accession = _note_value(anchor.notes, "accession")
    if accession is None:
        return ()
    common = _common_shares_facts(
        payload,
        request=replace(request, field_name=FinancialField.COMMON_SHARES_OUTSTANDING),
        acceptance_by_accession=acceptance_by_accession,
        retrieved_at=retrieved_at,
        now=now,
    )
    common_fact = common[0] if common and _period_day(common[0]) == _period_day(anchor) else None

    boundary = request.as_of or now
    anchor_period = anchor.observation_period_end
    zero_concept = _stated_preferred_zero(payload, accession=accession, period_end=anchor_period, boundary=boundary)
    neutral_concepts, blocked, neutral_available = _classify_preferred_concepts(
        payload,
        boundary=boundary,
        anchor_period=anchor_period,
        acceptance_by_accession=acceptance_by_accession,
    )
    if blocked and zero_concept is None:
        return ()

    equity_lines = _equity_lines_summing_to_equity(payload, anchor=anchor, boundary=boundary)
    reading: PreferredShareReading | None = None
    classes = "the equity lines add up without any"
    if zero_concept is not None or neutral_concepts or equity_lines is None:
        reading = read_instance(accession, anchor_period.date(), anchor.currency or "USD")
        if reading.outstanding:
            return ()
        classes = "the filing states none" if reading.outstanding is None else "the filing states that none is held"

    evidence_pattern: str | None = None
    if zero_concept is not None:
        evidence_pattern = f"the filing states {zero_concept} as zero"
    elif not neutral_concepts:
        if common_fact is not None and common_fact.provider_field == SEC_DERIVED_COMMON_SHARES_FIELD:
            evidence_pattern = "no preferred/preference concepts plus same-period issued-minus-treasury common shares"
    elif "PreferredStockSharesAuthorized" in neutral_concepts:
        evidence_pattern = "preferred concepts limited to shares-authorized/par-value-per-share disclosures"
    used_lines = None
    if evidence_pattern is None and equity_lines is not None:
        used_lines = equity_lines
        evidence_pattern = "equity lines add up exactly to stockholders' equity, no preferred concept"
    if evidence_pattern is None and not neutral_concepts and reading is not None and reading.none_at_year_end:
        evidence_pattern = (
            "the filing's own data states no preferred share, amount or dividend for the year, for any share class"
        )
    if evidence_pattern is None:
        return ()
    return _zero_preferred_fact(
        request,
        sources=(anchor, common_fact) if common_fact is not None else (anchor,),
        neutral_available=neutral_available,
        evidence_pattern=evidence_pattern,
        equity_lines=used_lines,
        classes=classes,
    )


def _stated_preferred_zero(
    payload: Mapping[object, object], *, accession: str, period_end: datetime, boundary: datetime
) -> str | None:
    """Return the concept by which the filing states that it has no preferred shares, or ``None``.

    That is a count of shares issued, or a balance-sheet amount, of zero at the year-end. Any other count or amount
    above zero, or dividends on preferred shares, contradicts it.
    """
    facts = payload.get("facts")
    namespace = facts.get(_US_GAAP) if isinstance(facts, Mapping) else None
    if not isinstance(namespace, Mapping):
        return None
    zero: str | None = None
    for names, unit in (
        (PREFERRED_SHARE_COUNT_CONCEPTS, "shares"),
        ((*PREFERRED_AMOUNT_CONCEPTS, _PREFERRED_VALUE_OUTSTANDING_CONCEPT), "USD"),
    ):
        for name in names:
            value = _equity_line_value(
                namespace.get(name), accession=accession, period_end=period_end, boundary=boundary, unit=unit
            )
            if value is None:
                continue
            if value is _UNUSABLE_LINE or value != 0:
                return None
            zero = zero or name
    if _states_preferred_dividends(namespace, accession=accession, period_end=period_end, boundary=boundary):
        return None
    return zero


def _money_observations(units: object) -> Iterator[object]:
    """Yield the observations of a concept in every currency it is stated in."""
    for unit_name, observations in units.items() if isinstance(units, Mapping) else ():
        if (
            _currency_from_sec_monetary_unit(unit_name) is not None
            and isinstance(observations, Sequence)
            and not isinstance(observations, (str, bytes))
        ):
            yield from observations


def _states_preferred_dividends(
    namespace: Mapping[object, object], *, accession: str, period_end: datetime, boundary: datetime
) -> bool:
    """Return whether the filing states dividends on preferred shares for a period that ends at the year-end."""
    for name in _PREFERRED_DIVIDEND_CONCEPTS:
        concept = namespace.get(name)
        units = concept.get("units") if isinstance(concept, Mapping) else None
        for observation in _money_observations(units):
            if not isinstance(observation, Mapping) or observation.get("accn") != accession:
                continue
            end = observation.get("end")
            value = observation.get("val")
            if (
                isinstance(end, str)
                and _parse_date_end(end) == period_end <= boundary
                and isinstance(value, (int, float))
                and value > 0
            ):
                return True
    return False


def _preferred_equity_anchor(
    payload: Mapping[object, object],
    *,
    request: FinancialFactRequest,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> ProviderFact | None:
    """Return the equity fact of the latest year-end: stockholders' equity, or total equity where only it is stated."""
    equity_request = replace(request, field_name=FinancialField.STOCKHOLDERS_EQUITY)
    stockholders, total = (
        _balance_sheet_fact_candidates(
            payload,
            request=equity_request,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
            concept_override=concept,
        )
        for concept in (None, _TOTAL_EQUITY_CONCEPT)
    )
    covered = {fact.observation_period_end for fact in stockholders}
    selected = _select_latest_balance_sheet_fact(
        (*stockholders, *(fact for fact in total if fact.observation_period_end not in covered)),
        request=equity_request,
        now=now,
    )
    return selected[0] if len(selected) == 1 else None


def _preferred_equity_facts(  # noqa: PLR0911, PLR0912, PLR0913
    payload: object,
    *,
    request: FinancialFactRequest,
    read_instance: Callable[[str, date, str], PreferredShareReading],
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Return the preferred equity amount of the filing that gives stockholders' equity.

    The amount is the larger of the liquidation preference and the balance sheet amount, or the one that the filing
    states. A liquidation preference stated for one share is multiplied by the shares of each series. The balance sheet
    amount is the one that includes paid-in capital, or else the plain preferred stock amount where the equity lines
    prove that it is whole, or where the shares have no par value. Unpaid cumulative dividends that the
    filing states are added.

    Company Facts leaves out what a filing states for each share class. The filing's own instance is read when Company
    Facts shows preferred shares without an amount that can be trusted, and when its silence does not prove that there
    are none.

    Returns no fact when the filing shows no preferred share at the balance-sheet date.

    Raises:
        UnestablishedPreferredAmountError: The filing shows preferred shares and no amount can be trusted.
    """
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    anchor = _preferred_equity_anchor(
        payload,
        request=request,
        acceptance_by_accession=acceptance_by_accession,
        retrieved_at=retrieved_at,
        now=now,
    )
    facts = payload.get("facts")
    namespace = facts.get(_US_GAAP) if isinstance(facts, Mapping) else None
    if anchor is None or not isinstance(namespace, Mapping):
        return ()
    accession = _note_value(anchor.notes, "accession")
    period_end = anchor.observation_period_end
    currency = anchor.currency
    if accession is None or period_end is None or anchor.available_at is None or currency is None:
        return ()

    boundary = request.as_of or now
    stated = {
        name: _equity_line_value(
            namespace.get(name), accession=accession, period_end=period_end, boundary=boundary, unit=unit
        )
        for names, unit in ((PREFERRED_AMOUNT_CONCEPTS, currency), (PREFERRED_SHARE_COUNT_CONCEPTS, "shares"))
        for name in names
    }
    shown = any(value is _UNUSABLE_LINE or (isinstance(value, Decimal) and value > 0) for value in stated.values())
    dividends = _states_preferred_dividends(namespace, accession=accession, period_end=period_end, boundary=boundary)
    if not shown and not dividends:
        if any(stated[name] is not None for name in PREFERRED_SHARE_COUNT_CONCEPTS):
            return ()  # every stated count is zero
        neutral, blocked, _ = _classify_preferred_concepts(
            payload, boundary=boundary, anchor_period=period_end, acceptance_by_accession=acceptance_by_accession
        )
        if (
            not neutral
            and not blocked
            and _equity_lines_summing_to_equity(payload, anchor=anchor, boundary=boundary) is not None
        ):
            return ()
    if (shown or dividends) and any(stated[name] is _UNUSABLE_LINE for name in PREFERRED_AMOUNT_CONCEPTS):
        raise UnestablishedPreferredAmountError(UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE)

    balance_sheet_concept = next((name for name in PREFERRED_WITH_PAID_IN_CONCEPTS if stated[name] is not None), None)
    if balance_sheet_concept is None:
        balance_sheet_concept = PREFERRED_PLAIN_CONCEPT
        if _equity_lines_summing_to_equity(payload, anchor=anchor, boundary=boundary, preferred_line=True) is None:
            stated[balance_sheet_concept] = None
    amounts = {
        name: value
        for name in (PREFERRED_LIQUIDATION_CONCEPT, balance_sheet_concept)
        if isinstance(value := stated[name], Decimal) and value > 0
    }
    class_notes: tuple[str, ...] = ()
    if not amounts:
        reading = read_instance(accession, period_end.date(), currency)
        if not shown and (reading.outstanding is False or (reading.outstanding is None and not dividends)):
            return ()
        if not reading.amounts:
            raise UnestablishedPreferredAmountError(UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE)
        amounts = {name: amount.value for name, amount in reading.amounts.items()}
        class_notes = (
            "amounts read from the filing's own data, where they are stated for each share class",
            *(
                f"share_classes[{name}]=" + "; ".join(f"{member}={value}" for member, value in amount.classes)
                for name, amount in reading.amounts.items()
                if amount.classes
            ),
            *(
                ("the liquidation preference is the amount stated for one share times the shares outstanding",)
                if PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT in amounts
                else ()
            ),
        )

    # The liquidation preference is listed first, so it names the amount when the two are equal.
    used = max(amounts, key=lambda name: amounts[name])
    arrears = _stated_dividends_in_arrears(
        namespace.get(_PREFERRED_ARREARS_CONCEPT), accession=accession, period_end=period_end
    )
    provider_field = f"us-gaap:{used}"
    if arrears:
        provider_field = f"derived:{provider_field}+us-gaap:{_PREFERRED_ARREARS_CONCEPT}"
    return (
        replace(
            anchor,
            field_name=FinancialField.PREFERRED_EQUITY,
            value=float(amounts[used] + arrears),
            provider_field=provider_field,
            source_facts=(),
            source_transformation=None,
            notes=(
                f"accession={accession}",
                "stated_amounts=" + "; ".join(f"{name}={value}" for name, value in amounts.items()),
                f"amount_used={used}",
                f"{PREFERRED_ARREARS_NOTE}{arrears}",
                "preferred equity is the larger of the stated liquidation preference and balance sheet amounts",
                *class_notes,
            ),
            provider_fact_id=f"{accession}:us-gaap:{used}:{anchor.currency}:{period_end.date().isoformat()}",
        ),
    )


def _stated_dividends_in_arrears(concept: object, *, accession: str, period_end: datetime) -> Decimal:
    """Return the unpaid cumulative preferred dividends at the balance-sheet date, zero when the filing states none.

    Filers state the amount with a period that ends on the balance-sheet date or with that date alone. The largest one
    is read, so the book value is never overstated by the choice.

    Raises:
        UnestablishedPreferredAmountError: The filing states an amount that cannot be used.
    """
    units = concept.get("units") if isinstance(concept, Mapping) else None
    observations = units.get("USD") if isinstance(units, Mapping) else None
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        return Decimal(0)
    largest = Decimal(0)
    for observation in observations:
        if not isinstance(observation, Mapping) or observation.get("accn") != accession:
            continue
        end = observation.get("end")
        if not isinstance(end, str) or _parse_date_end(end) != period_end:
            continue
        value = observation.get("val")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
            raise UnestablishedPreferredAmountError(UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE)
        largest = max(largest, Decimal(str(value)))
    return largest


@dataclass(frozen=True)
class _FilingInstant:
    """The filing, currency and dates that every amount of one balance-sheet reading shares."""

    accession: str
    currency: str
    retrieved_at: datetime
    period_end: datetime
    available_at: datetime


def _intangible_asset_facts(
    payload: object,
    *,
    request: FinancialFactRequest,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Return goodwill and other intangible assets from the filing that gives stockholders' equity.

    Returns no fact when that filing cannot be named.

    Raises:
        UnestablishedIntangibleAmountError: The filing states an amount that conflicts or cannot be used.
    """
    if not isinstance(payload, Mapping):
        msg = "SEC Company Facts payload is not an object."
        raise ValueError(msg)
    equity_request = replace(request, field_name=FinancialField.STOCKHOLDERS_EQUITY)
    selected_equity = _select_latest_balance_sheet_fact(
        _balance_sheet_fact_candidates(
            payload,
            request=equity_request,
            acceptance_by_accession=acceptance_by_accession,
            retrieved_at=retrieved_at,
        ),
        request=equity_request,
        now=now,
    )
    facts = payload.get("facts")
    namespace = facts.get(_US_GAAP) if isinstance(facts, Mapping) else None
    if len(selected_equity) != 1 or not isinstance(namespace, Mapping):
        return ()
    anchor = selected_equity[0]
    accession = _note_value(anchor.notes, "accession")
    period_end, available_at, currency = anchor.observation_period_end, anchor.available_at, anchor.currency
    if accession is None or period_end is None or available_at is None or currency is None:
        return ()

    stated: dict[str, Decimal] = {}
    for name in US_GAAP_INTANGIBLES.names:
        value = _equity_line_value(
            namespace.get(name),
            accession=accession,
            period_end=period_end,
            boundary=request.as_of or now,
            unit=currency,
        )
        if isinstance(value, _UnusableLine):
            raise UnestablishedIntangibleAmountError(UNESTABLISHED_INTANGIBLE_AMOUNT_MESSAGE)
        if value is not None:
            stated[name] = value
    return (
        _intangible_asset_fact(
            request,
            stated=stated,
            concepts=US_GAAP_INTANGIBLES,
            namespace=_US_GAAP,
            filing=_FilingInstant(accession, currency, anchor.retrieved_at, period_end, available_at),
        ),
    )


def _intangible_asset_fact(
    request: FinancialFactRequest,
    *,
    stated: Mapping[str, Decimal],
    concepts: IntangibleConcepts,
    namespace: str,
    filing: _FilingInstant,
) -> ProviderFact:
    """Build the amount of goodwill and other intangible assets from what one filing states.

    A filing that states none gives zero. Goodwill is a required line of the balance sheet and a class of intangible
    assets above five percent of total assets must be stated, so an annual report without either has none to subtract,
    or only a small amount. The fact says that the zero is inferred.

    Raises:
        UnestablishedIntangibleAmountError: A stated amount is negative.
    """
    if any(amount < 0 for amount in stated.values()):
        raise UnestablishedIntangibleAmountError(UNESTABLISHED_INTANGIBLE_AMOUNT_MESSAGE)
    parts = intangible_parts(stated, concepts)
    fields = [f"{namespace}:{name}" for name, _ in parts]
    day = filing.period_end.date().isoformat()
    sources: tuple[ProviderAmountSource, ...] = ()
    if len(parts) > 1:
        sources = tuple(
            ProviderAmountSource(
                subject_id=request.subject_id,
                provider_id=SEC_PROVIDER_ID,
                provider_field=name,
                value=float(amount),
                currency=filing.currency,
                retrieved_at=filing.retrieved_at,
                observation_period_end=filing.period_end,
                available_at=filing.available_at,
                provider_fact_id=f"{filing.accession}:{name}:{filing.currency}:{day}",
            )
            for name, (_, amount) in zip(fields, parts, strict=True)
        )
    provider_field = ("derived:" if sources else "") + "+".join(fields) if fields else _NO_INTANGIBLES_FIELD
    notes = [f"accession={filing.accession}"]
    if stated:
        notes.append("stated_amounts=" + "; ".join(f"{name}={amount}" for name, amount in stated.items()))
    else:
        notes.append("evidence=the annual report states no goodwill or other intangible assets; not an explicit zero")
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=request.subject_id,
        field_name=FinancialField.INTANGIBLE_ASSETS,
        value=float(sum((amount for _, amount in parts), Decimal(0))),
        units=FinancialUnit.CURRENCY,
        provider_id=SEC_PROVIDER_ID,
        provider_field=provider_field,
        retrieved_at=filing.retrieved_at,
        basis="fiscal_year_end",
        currency=filing.currency,
        observation_period_end=filing.period_end,
        available_at=filing.available_at,
        source_facts=sources,
        source_transformation="goodwill + other intangible assets" if sources else None,
        notes=tuple(notes),
        provider_fact_id=f"{filing.accession}:{provider_field}:{filing.currency}:{day}",
    )


def _zero_preferred_fact(  # noqa: PLR0913
    request: FinancialFactRequest,
    *,
    sources: tuple[ProviderFact, ...],
    neutral_available: datetime | None,
    evidence_pattern: str,
    equity_lines: tuple[tuple[str, Decimal], ...] | None,
    classes: str,
) -> tuple[ProviderFact, ...]:
    """Return the zero preferred-share fact, given the facts it rests on, the equity first."""
    anchor = sources[0]
    inferred_available_at = max(cast(datetime, fact.available_at) for fact in sources)
    if neutral_available is not None:
        inferred_available_at = max(inferred_available_at, neutral_available)

    notes = [
        "evidence=inferred zero preferred-share guard; not an explicit PreferredStockSharesOutstanding fact",
        f"evidence_pattern={evidence_pattern}",
        f"{PREFERRED_CLASSES_NOTE}{classes}",
    ]
    if equity_lines is not None:
        notes.append("equity_lines=" + "; ".join(f"{name}={value}" for name, value in equity_lines))
    notes += [
        f"reporting_period_anchor={anchor.provider_field}",
        f"inferred_available_at={inferred_available_at.isoformat()}",
        "generic missing preferred-share data remains unavailable outside the verified evidence patterns",
    ]
    return (
        ProviderFact(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=request.subject_id,
            field_name=FinancialField.PREFERRED_SHARES_OUTSTANDING,
            value=0.0,
            units=FinancialUnit.SHARES,
            provider_id=SEC_PROVIDER_ID,
            provider_field=_SEC_INFERRED_PREFERRED_ABSENCE_FIELD
            if equity_lines is None
            else _SEC_EQUITY_LINES_ABSENCE_FIELD,
            retrieved_at=anchor.retrieved_at,
            basis="fiscal_year_end",
            observation_period_end=anchor.observation_period_end,
            available_at=inferred_available_at,
            source_facts=sources,
            source_transformation=(
                "zero preferred-share guard verified against SEC Company Facts"
                if equity_lines is None
                else "zero preferred-share guard from equity lines summing exactly to stockholders' equity"
            ),
            notes=tuple(notes),
        ),
    )


class _UnusableLine:
    """Marks an equity line that is stated but cannot be used: a non-finite value or two disagreeing observations."""


_UNUSABLE_LINE = _UnusableLine()


def _equity_lines_summing_to_equity(  # noqa: PLR0911
    payload: Mapping[object, object],
    *,
    anchor: ProviderFact,
    boundary: datetime,
    preferred_line: bool = False,
) -> tuple[tuple[str, Decimal], ...] | None:
    """Return the equity lines that add up exactly to the anchor's stockholders' equity, or None.

    Each line is the dimensionless USD instant observation of the anchor's own accession at the anchor's period end.
    The sum is exact, with no tolerance. Lines that would be counted twice, a missing common-stock or
    retained-earnings line, or a sum that differs from the stockholders' equity give None. With ``preferred_line``,
    the plain preferred stock amount is one of the lines: it must be stated, beside a paid-in capital line that is for
    common shares only.
    """
    accession = next((note.removeprefix("accession=") for note in anchor.notes if note.startswith("accession=")), None)
    facts = payload.get("facts")
    if accession is None or anchor.observation_period_end is None or anchor.currency != "USD":
        return None
    namespace = facts.get(_US_GAAP) if isinstance(facts, Mapping) else None
    if not isinstance(namespace, Mapping):
        return None

    added_names = _EQUITY_LINES_ADDED | ({PREFERRED_PLAIN_CONCEPT} if preferred_line else set())
    lines: dict[str, Decimal] = {}
    for name in sorted(added_names | _EQUITY_LINES_SUBTRACTED):
        value = _equity_line_value(
            namespace.get(name),
            accession=accession,
            period_end=anchor.observation_period_end,
            boundary=boundary,
        )
        if value is _UNUSABLE_LINE:
            return None
        if isinstance(value, Decimal):
            lines[name] = value

    if not _equity_lines_are_unambiguous(set(lines)):
        return None
    if preferred_line and (PREFERRED_PLAIN_CONCEPT not in lines or not lines.keys() & _COMMON_ONLY_PAID_IN):
        return None
    added = sum((amount for name, amount in lines.items() if name in added_names), Decimal(0))
    subtracted = sum((amount for name, amount in lines.items() if name in _EQUITY_LINES_SUBTRACTED), Decimal(0))
    if added - subtracted != Decimal(str(anchor.value)):
        return None
    return tuple(sorted(lines.items()))


def _equity_lines_are_unambiguous(names: set[str]) -> bool:
    """Return True when the stated lines name a common stock and retained earnings and count nothing twice."""
    if not names & _EQUITY_LINES_COMMON_STOCK or _EQUITY_LINES_RETAINED_EARNINGS not in names:
        return False
    if _EQUITY_LINES_COMMON_INCLUDING_PAID_IN in names and names & (
        {"CommonStockValue"} | _EQUITY_LINES_PAID_IN_CAPITAL
    ):
        return False
    return len(names & _EQUITY_LINES_PAID_IN_CAPITAL) <= 1 and len(names & _EQUITY_LINES_SUBTRACTED) <= 1


def _equity_line_value(
    concept: object,
    *,
    accession: str,
    period_end: datetime,
    boundary: datetime,
    unit: str = "USD",
) -> Decimal | None | _UnusableLine:
    """Return one equity line's value, None when the filing does not state it, or the unusable marker."""
    units = concept.get("units") if isinstance(concept, Mapping) else None
    observations = units.get(unit) if isinstance(units, Mapping) else None
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        return None
    values: set[Decimal] = set()
    for observation in observations:
        if not isinstance(observation, Mapping) or observation.get("form") not in _BALANCE_SHEET_FORMS:
            continue
        end = observation.get("end")
        value = observation.get("val")
        if observation.get("accn") != accession or "start" in observation or not isinstance(end, str):
            continue
        observed_end = _parse_date_end(end)
        if observed_end is None or observed_end != period_end or observed_end > boundary:
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            return _UNUSABLE_LINE
        values.add(Decimal(str(value)))
    if not values:
        return None
    return next(iter(values)) if len(values) == 1 else _UNUSABLE_LINE


def _classify_preferred_concepts(
    payload: Mapping[object, object],
    *,
    boundary: datetime,
    anchor_period: datetime,
    acceptance_by_accession: Mapping[str, datetime],
) -> tuple[frozenset[str], bool, datetime | None]:
    """Classify all preferred/preference concepts as neutral or blocking.

    Returns a tuple of (neutral_concept_names, blocked, neutral_evidence_available_at).
    ``blocked`` is True when any non-neutral preferred-equity concept has an
    eligible observation known at the boundary. An observation of zero, such as
    a repurchase of nothing, blocks nothing.
    ``neutral_evidence_available_at`` is the latest ``available_at`` across all
    qualifying neutral observations (or None when no neutral concepts qualify).
    """
    facts = payload.get("facts")
    if not isinstance(facts, Mapping):
        return frozenset(), False, None

    neutral: set[str] = set()
    neutral_available: datetime | None = None
    for namespace_name, namespace in facts.items():
        if not isinstance(namespace_name, str) or not isinstance(namespace, Mapping):
            continue
        for concept_name, metadata in namespace.items():
            if not isinstance(concept_name, str) or not isinstance(metadata, Mapping):
                continue
            if not names_preferred_shares(concept_name):
                continue
            neutral_name = concept_name in _PREFERRED_NEUTRAL_CONCEPTS and namespace_name == "us-gaap"
            available = _concept_eligible_annual_observation_available_at(
                metadata,
                boundary=boundary,
                anchor_period=anchor_period,
                acceptance_by_accession=acceptance_by_accession,
                zero_counts=neutral_name,
            )
            if available is None:
                continue
            if neutral_name:
                neutral.add(concept_name)
                if neutral_available is None or available > neutral_available:
                    neutral_available = available
            else:
                return frozenset(), True, None
    return frozenset(neutral), False, neutral_available


def _concept_eligible_annual_observation_available_at(
    metadata: Mapping[object, object],
    *,
    boundary: datetime,
    anchor_period: datetime,
    acceptance_by_accession: Mapping[str, datetime],
    zero_counts: bool,
) -> datetime | None:
    """Return the available_at of a 10-K observation at the anchor period, or None."""
    units = metadata.get("units")
    if not isinstance(units, Mapping):
        return None

    for observations in units.values():
        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        for observation in observations:
            if not isinstance(observation, Mapping) or observation.get("form") not in _BALANCE_SHEET_FORMS:
                continue
            if observation.get("val") == 0 and not zero_counts:
                continue
            end = observation.get("end")
            accession = observation.get("accn")
            filed = observation.get("filed")
            if not all(isinstance(item, str) for item in (end, accession, filed)):
                continue
            period_end = _parse_date_end(cast(str, end))
            if period_end is None or period_end != anchor_period:
                continue
            if period_end > boundary:
                continue
            accession_text = cast(str, accession)
            available_at = acceptance_by_accession.get(accession_text)
            if available_at is None:
                available_at = _parse_date_end(cast(str, filed))
            if available_at is not None and available_at <= boundary:
                return available_at
    return None


def _parse_balance_sheet_observation(  # noqa: PLR0911
    observation: Mapping[object, object],
    *,
    context: _BalanceSheetParseContext,
) -> ProviderFact | None:
    request = context.request
    form = observation.get("form")
    if form not in context.forms:
        return None

    value = observation.get("val")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if not all(isinstance(item, str) for item in (end, accession, filed)):
        return None

    end_text = cast(str, end)
    accession_text = cast(str, accession)
    filed_text = cast(str, filed)
    period_end = _parse_date_end(end_text)
    if period_end is None:
        return None

    available_at = context.acceptance_by_accession.get(accession_text)
    if available_at is None:
        available_at = _parse_date_end(filed_text)
        if available_at is None:
            return None
        availability_note = "available_at conservatively uses end of SEC filed date; EDGAR acceptance time unavailable"
    else:
        availability_note = "available_at uses EDGAR acceptanceDateTime"

    if _refused_share_count(request.field_name, float(value)):
        if context.refused is not None:
            context.refused.append((period_end, available_at))
        return None

    fy = observation.get("fy")
    fp = observation.get("fp")
    notes = (
        f"accession={accession_text}",
        f"form={form}",
        f"fiscal_year={fy}" if isinstance(fy, (int, str)) else "fiscal_year=unknown",
        f"fiscal_period={fp}" if isinstance(fp, str) else "fiscal_period=unknown",
        _balance_sheet_definition_note(request.field_name),
        availability_note,
    )
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=request.subject_id,
        field_name=request.field_name,
        value=float(value),
        units=context.unit,
        provider_id=SEC_PROVIDER_ID,
        provider_field=context.provider_field,
        retrieved_at=context.retrieved_at,
        basis="fiscal_year_end",
        currency=context.currency,
        observation_period_end=period_end,
        available_at=available_at,
        notes=notes,
        provider_fact_id=f"{accession_text}:{context.provider_field}:{context.currency or 'shares'}:{end_text}",
    )


def _parse_diluted_share_observation(  # noqa: PLR0911, PLR0913
    observation: Mapping[object, object],
    *,
    request: FinancialFactRequest,
    cik: str,
    acceptance_by_accession: Mapping[str, datetime],
    retrieved_at: datetime,
    provider_field: str,
) -> ProviderFact | None:
    """Parse one completed-annual diluted-share denominator observation."""
    if observation.get("form") not in _COMPLETED_ANNUAL_FORMS or observation.get("fp") != "FY":
        return None
    value = observation.get("val")
    start = observation.get("start")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    numeric_value = float(value)
    if not math.isfinite(numeric_value) or numeric_value <= 0:
        return None
    if not all(isinstance(item, str) for item in (start, end, accession, filed)):
        return None
    start_text, end_text, accession_text, filed_text = cast(tuple[str, str, str, str], (start, end, accession, filed))
    period_start = _parse_date_start(start_text)
    period_end = _parse_date_end(end_text)
    if period_start is None or period_end is None or not _is_completed_annual_period(period_start, period_end):
        return None
    available_at = acceptance_by_accession.get(accession_text) or _parse_sec_filed_date_end(filed_text)
    if available_at is None:
        return None
    provider_fact_id = f"{accession_text}:{provider_field}:shares:{start_text}:{end_text}"
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=request.subject_id,
        field_name=FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES,
        value=numeric_value,
        units=FinancialUnit.SHARES,
        provider_id=SEC_PROVIDER_ID,
        provider_field=provider_field,
        retrieved_at=retrieved_at,
        basis="fiscal_year",
        currency=None,
        observation_period_start=period_start,
        observation_period_end=period_end,
        available_at=available_at,
        notes=(f"cik={cik}", f"accession={accession_text}", "definition=weighted-average diluted shares"),
        fiscal_year=period_end.year,
        period_kind=PeriodKind.COMPLETED_ANNUAL,
        accounting_scope=AccountingScope.CONSOLIDATED,
        provider_fact_id=provider_fact_id,
    )


def _parse_eps_observation(  # noqa: PLR0911
    observation: Mapping[object, object],
    *,
    context: _AnnualEpsParseContext,
) -> ProviderFact | None:
    """Parse one exact-concept completed-annual diluted-EPS observation."""
    form = observation.get("form")
    fp = observation.get("fp")
    if form not in _COMPLETED_ANNUAL_FORMS or fp != "FY":
        return None

    value = observation.get("val")
    start = observation.get("start")
    end = observation.get("end")
    accession = observation.get("accn")
    filed = observation.get("filed")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    numeric_value = float(value)
    if not math.isfinite(numeric_value):
        return None
    if not all(isinstance(item, str) for item in (start, end, accession, filed)):
        return None

    start_text = cast(str, start)
    end_text = cast(str, end)
    accession_text = cast(str, accession)
    filed_text = cast(str, filed)
    period_start = _parse_date_start(start_text)
    period_end = _parse_date_end(end_text)
    if period_start is None or period_end is None or not _is_completed_annual_period(period_start, period_end):
        return None

    available_at = context.acceptance_by_accession.get(accession_text)
    availability_note: str
    if available_at is None:
        available_at = _parse_sec_filed_date_end(filed_text)
        if available_at is None:
            return None
        availability_note = (
            "availability_source=SEC filed date end in America/New_York, converted to UTC; "
            "acceptanceDateTime unavailable"
        )
    else:
        availability_note = "availability_source=SEC submissions acceptanceDateTime, normalized to UTC"

    provider_fy = observation.get("fy")
    provider_fact_id = f"{accession_text}:{context.provider_field}:{context.currency}:{start_text}:{end_text}"
    notes = (
        f"cik={context.cik}",
        f"accession={accession_text}",
        f"form={form}",
        f"provider_fiscal_year={provider_fy}"
        if isinstance(provider_fy, (int, str))
        else "provider_fiscal_year=unknown",
        "fiscal_year_source=calendar year containing exact SEC period end",
        "definition=diluted earnings per common share; signed raw value preserved",
        availability_note,
    )
    return ProviderFact(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=context.request.subject_id,
        field_name=FinancialField.EPS,
        value=numeric_value,
        units=FinancialUnit.CURRENCY_PER_SHARE,
        provider_id=SEC_PROVIDER_ID,
        provider_field=context.provider_field,
        retrieved_at=context.retrieved_at,
        basis="fiscal_year",
        currency=context.currency,
        observation_period_start=period_start,
        observation_period_end=period_end,
        available_at=available_at,
        notes=notes,
        fiscal_year=period_end.year,
        period_kind=PeriodKind.COMPLETED_ANNUAL,
        accounting_scope=AccountingScope.CONSOLIDATED,
        provider_fact_id=provider_fact_id,
    )


def _reconcile_annual_eps(
    facts: tuple[ProviderFact, ...],
    *,
    request: FinancialFactRequest,
    now: datetime,
    left_out: _SeriesLeftOut | None = None,
) -> tuple[ProviderFact, ...]:
    """Return the longest run of the newest requested periods that share one basis and have one value each.

    A changed value for an exact period is evidence of a remeasurement event,
    such as a split-adjusted comparative amount. The latest event among the
    periods of a run establishes the earliest acceptable filing boundary for
    every period of that run. The full requested span is tried first; when an
    older period was not re-presented on the run's basis, or its latest
    versions disagree, the oldest period is dropped and the shorter run is
    judged on its own events, so the bases are never mixed. When the newest
    period itself has disagreeing latest versions the series is empty.

    ``left_out``, when given, receives each dropped period as its latest version: as ``earlier_basis`` when it was
    reported only before the run's boundary, as ``conflicting`` when its latest versions disagree. A period older
    than a conflicting one is dropped with it and is reported only when it is also earlier-basis.
    """
    eligible = _eligible_annual_candidates(facts, request=request, now=now)
    by_period: dict[tuple[datetime, datetime], list[ProviderFact]] = {}
    for fact in eligible:
        assert fact.observation_period_start is not None
        assert fact.observation_period_end is not None
        by_period.setdefault((fact.observation_period_start, fact.observation_period_end), []).append(fact)

    periods = sorted(by_period, key=lambda period: (period[1], period[0]))[-request.observation_count :]
    failures: dict[int, bool] = {}  # index of a period that failed its run -> whether its versions conflict
    for first in range(len(periods)):
        run = periods[first:]
        boundary = _common_basis_boundary(by_period, run)
        selected: list[ProviderFact] = []
        for offset, period in enumerate(run):
            candidates = [
                fact for fact in by_period[period] if boundary is None or cast(datetime, fact.available_at) >= boundary
            ]
            if not candidates:
                failures[first + offset] = False
                break
            latest_time = max(cast(datetime, fact.available_at) for fact in candidates)
            latest = [fact for fact in candidates if fact.available_at == latest_time]
            if len({fact.value for fact in latest}) != 1:
                failures[first + offset] = True
                break
            selected.append(min(latest, key=lambda fact: fact.provider_fact_id or ""))
        else:
            if left_out is not None:
                _record_dropped(by_period, periods, first, boundary, failures, left_out)
            return tuple(selected)
    if left_out is not None and failures.get(len(periods) - 1):
        left_out.conflicting.append(_latest_version(by_period[periods[-1]]))
    return ()


def _record_dropped(  # noqa: PLR0913, PLR0917
    by_period: Mapping[tuple[datetime, datetime], list[ProviderFact]],
    periods: Sequence[tuple[datetime, datetime]],
    first: int,
    boundary: datetime | None,
    failures: Mapping[int, bool],
    left_out: _SeriesLeftOut,
) -> None:
    """Report the periods before ``first`` that a run starting at ``first`` dropped, by reason."""
    newest_conflict = max((index for index in range(first) if failures.get(index)), default=-1)
    for index in range(first):
        versions = by_period[periods[index]]
        if failures.get(index):
            left_out.conflicting.append(_latest_version(versions))
        elif index > newest_conflict or (
            boundary is not None and all(cast(datetime, fact.available_at) < boundary for fact in versions)
        ):
            left_out.earlier_basis.append(_latest_version(versions))


def _common_basis_boundary(
    by_period: Mapping[tuple[datetime, datetime], list[ProviderFact]], run: Sequence[tuple[datetime, datetime]]
) -> datetime | None:
    """Return the filing time of the latest remeasurement event among the periods of ``run``, if any."""
    boundary: datetime | None = None
    for period in run:
        ordered = sorted(
            by_period[period],
            key=lambda fact: (cast(datetime, fact.available_at), fact.provider_fact_id or ""),
        )
        prior_value = ordered[0].value
        for fact in ordered[1:]:
            if fact.value != prior_value:
                event_time = cast(datetime, fact.available_at)
                boundary = event_time if boundary is None else max(boundary, event_time)
            prior_value = fact.value
    return boundary


def _latest_version(facts: Sequence[ProviderFact]) -> ProviderFact:
    """Return the version of a period filed last, the lowest fact ID among versions filed together."""
    latest_time = max(cast(datetime, fact.available_at) for fact in facts)
    return min(
        (fact for fact in facts if fact.available_at == latest_time), key=lambda fact: fact.provider_fact_id or ""
    )


def _refused_share_count(field_name: FinancialField, value: float) -> bool:
    """Say whether ``ProviderFact`` refuses this share count.

    The rules match the fact check: a common share count must be more than zero, and a preferred share count must not
    be negative. A refused value is a correct SEC figure that no analysis can use, for example the zero count of a
    company before its spin-off. It is not an unreadable answer.
    """
    if field_name is FinancialField.COMMON_SHARES_OUTSTANDING:
        return value <= 0
    if field_name is FinancialField.PREFERRED_SHARES_OUTSTANDING:
        return value < 0
    return False


def _unless_newer_refused(
    selected: tuple[ProviderFact, ...],
    refused: Sequence[tuple[datetime, datetime]],
    *,
    request: FinancialFactRequest,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Return no fact when a refused share count is newer than the selected one.

    Newer means a later period end, or the same period end and a later availability time, which is the order
    ``_select_latest_balance_sheet_fact`` uses. A refused value that is not newer never blocks a valid one. A valid
    earlier value never replaces a refused latest value.
    """
    if not selected:
        return selected
    boundary = request.as_of or now
    chosen = selected[0]
    chosen_key = (cast(datetime, chosen.observation_period_end), cast(datetime, chosen.available_at))
    for period_end, available_at in refused:
        if period_end <= boundary and available_at <= boundary and (period_end, available_at) > chosen_key:
            return ()
    return selected


def _select_latest_balance_sheet_fact(
    facts: tuple[ProviderFact, ...],
    *,
    request: FinancialFactRequest,
    now: datetime,
) -> tuple[ProviderFact, ...]:
    """Select one unambiguous latest fiscal-year-end fact knowable at the boundary.

    Company Facts can contain dimensional observations for multiple share
    classes. If the latest filing exposes differing values for the same
    concept/reporting period end, returning empty is safer than guessing or
    silently summing dimensions.
    """
    boundary = request.as_of or now
    eligible = tuple(
        fact
        for fact in facts
        if fact.observation_period_end is not None
        and fact.available_at is not None
        and fact.observation_period_end <= boundary
        and fact.available_at <= boundary
    )
    if not eligible:
        return ()

    latest_period = max(cast(datetime, fact.observation_period_end) for fact in eligible)
    period_facts = tuple(fact for fact in eligible if fact.observation_period_end == latest_period)
    latest_available = max(cast(datetime, fact.available_at) for fact in period_facts)
    latest_version = tuple(fact for fact in period_facts if fact.available_at == latest_available)
    signatures = {(fact.value, fact.currency) for fact in latest_version}
    if len(signatures) != 1:
        return ()
    return (latest_version[0],)


def _balance_sheet_definition_note(field_name: FinancialField) -> str:
    """Describe the accounting/share semantics retained for a balance-sheet concept."""
    if field_name is FinancialField.STOCKHOLDERS_EQUITY:
        return "definition=stockholders equity attributable to parent; preferred-stock guard required for BVPS"
    if field_name is FinancialField.COMMON_SHARES_OUTSTANDING:
        return "definition=period-end common stock shares outstanding; ambiguous class values are rejected"
    return "definition=nonredeemable preferred stock shares outstanding as reported by us-gaap taxonomy"


def _currency_from_sec_unit(unit_name: object) -> str | None:
    if not isinstance(unit_name, str) or not unit_name.endswith("/shares"):
        return None
    currency = unit_name.removesuffix("/shares")
    if len(currency) != 3 or not currency.isalpha():
        return None
    return currency.upper()


def _currency_from_sec_monetary_unit(unit_name: object) -> str | None:
    """Return an ISO-like three-letter currency code for a monetary SEC unit."""
    if not isinstance(unit_name, str):
        return None
    currency = unit_name.strip()
    if len(currency) != 3 or not currency.isalpha():
        return None
    return currency.upper()


def _parse_sec_acceptance_datetime(value: str) -> datetime | None:
    """Parse SEC acceptance time, treating only legacy naive values as Eastern."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.tzinfo.utcoffset(parsed) is None:
        parsed = parsed.replace(tzinfo=_SEC_EASTERN)
    return parsed.astimezone(UTC)


def _parse_date_start(value: str) -> datetime | None:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    return datetime.combine(parsed, time.min, tzinfo=UTC)


def _parse_date_end(value: str) -> datetime | None:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    return datetime.combine(parsed, time.max, tzinfo=UTC)


def _parse_sec_filed_date_end(value: str) -> datetime | None:
    """Return end of the SEC filed date in Eastern time, normalized to UTC."""
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    return datetime.combine(parsed, time.max, tzinfo=_SEC_EASTERN).astimezone(UTC)
