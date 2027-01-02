"""The Altman Z-Score strategy's result and analyzer.

The analyzer assembles the operands of the model the issuer's industry class selects through
``analysis/shared/metric_inputs.py`` and passes them to the pure calculation. It takes no configuration: the models,
their coefficients and their zones are fixed by the method, and the SIC code selects the model, so it runs on the
ticker and the ``AnalysisContext`` alone.

Every operand is read at the anchor annual filing's fiscal year-end. A financial issuer is refused, an unknown industry
class stops the run without a default model, and a provider failure stops the assembly: the result then holds the
failure and no score.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Final

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext, BaseAnalyzer
from investment_analysis_engine.analysis.shared.anchor_filing import (
    AnchorFilingEvidence,
    assess_anchor_filing,
    filing_source_warnings,
    stale_anchor_warnings,
)
from investment_analysis_engine.analysis.shared.applicability import (
    Applicability,
    IndustryClass,
    SectorGate,
    applicability_of,
)
from investment_analysis_engine.analysis.shared.financial_resolution import is_known_etf, validate_profile_ticker
from investment_analysis_engine.analysis.shared.market_cap import MarketCapEvidence
from investment_analysis_engine.analysis.shared.metric_evidence import (
    AnnualValue,
    BalanceSheetValue,
    InputUnavailable,
    MetricEvidence,
    absence_reason_code,
)
from investment_analysis_engine.analysis.shared.metric_inputs import (
    AsFiledSicSource,
    MetricInputsFailure,
    anchor_year_end_scope,
    resolve_annual_values,
    resolve_balance_sheet_values,
    resolve_industry_class,
    resolve_market_cap_inputs,
    resolve_preferred_equity,
)
from investment_analysis_engine.analysis.shared.operating_metrics import compute_ebit
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_stopped_status_of_record
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureRecord
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.financial.facts import FinancialField, InstantAbsence
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.data.market_data import DatedSplitAdjustedHistoryProvider
from investment_analysis_engine.data.sec_edgar.cover_listing import CoverListingProvider
from investment_analysis_engine.data.sec_edgar.financial_facts import AnchorYearEnd
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID
from investment_analysis_engine.reporting.provider_messages import input_label, is_no_data, no_data_message
from investment_analysis_engine.strategies.altman.calculation import AltmanInputs, AltmanScore, Value, calculate_altman
from investment_analysis_engine.strategies.altman.vocabulary import (
    ANALYSIS_ID,
    METHOD_ID,
    METHOD_VERSION,
    OLDER_METHOD_VERSIONS,
    RESULT_SCHEMA_VERSION,
    AltmanModel,
    AnalysisId,
    MethodId,
)

ALTMAN_SECTOR_GATE: Final = SectorGate(gated=True, not_applicable=frozenset({IndustryClass.FINANCIAL}))
"""The strategy's row of the applicability matrix: a financial issuer is refused and an unknown class stops the run."""

_BALANCE_FIELDS: Final = (
    FinancialField.TOTAL_ASSETS,
    FinancialField.TOTAL_LIABILITIES,
    FinancialField.CURRENT_ASSETS,
    FinancialField.CURRENT_LIABILITIES,
    FinancialField.RETAINED_EARNINGS,
)
"""The balance-sheet fields both models read at the anchor year-end."""

_FINANCIAL_REASON: Final = (
    "The Altman Z-Score does not apply to banks, insurers, real estate trusts and other financial companies. "
    "Their working capital and debts are part of their business, so the score would say nothing about the risk of "
    "failure."
)

_PREFERRED_LEFT_OUT: Final = (
    "The company has preferred shares, but its annual report gives no amount for them that can be relied on. The score "
    "counts common shares only, so it is slightly too low."
)


@dataclass(frozen=True)
class MarketCapDependencies:
    """What the classic Z needs to value the company at the boundary, composed once per run.

    Attributes:
        resolver: Resolves the share counts and the current quote.
        split_history: Gives the split-adjusted close and the split history.
        listing: Reads the anchor filing's cover for the listing check.
    """

    resolver: InputResolver
    split_history: DatedSplitAdjustedHistoryProvider
    listing: CoverListingProvider


@dataclass(frozen=True, kw_only=True)
class AltmanResult:
    """The complete evidence of one Altman Z-Score run.

    A run that assembled its inputs holds the model and its score; a run that did not holds neither: a
    provider-confirmed ETF or a financial issuer (``not_applicable``), an anchor or an industry class that is
    unavailable (``input_unavailable``), or a provider failure while assembling (``provider_error``, or
    ``input_unavailable`` when every failed input was ``no_data``), with the failure in ``input_failure``. A value that
    is unavailable is not a failure: the calculation ran and its variables carry the reasons.

    Attributes:
        ticker: The normalized ticker.
        requested_as_of: The requested point-in-time boundary, or ``None``.
        effective_as_of: The boundary the run applied.
        instrument_profile: The identity evidence the run was given.
        execution_status: ``ok`` for a score, ``input_unavailable`` when the score or the industry class is unavailable
            or after a ``no_data`` provider failure, ``provider_error`` after any other provider failure and
            ``not_applicable`` for an ETF or a financial issuer.
        reason_code: Why the run is not ``ok``; ``None`` for ``ok``.
        reason: A non-empty explanation exactly when ``reason_code`` is set.
        industry_class: The class of the as-filed SIC code, ``None`` when it is unknown or was not resolved.
        industry_class_unknown: Why the class is unknown (``industry_class_unknown``); ``None`` otherwise.
        anchor: The anchor filing with its next due date and whether it is stale, ``None`` when it was not found or the
            run did not get that far.
        model: The model the industry class selected; ``None`` when no model was selected.
        altman: The calculation's variables, score and zone; ``None`` unless the calculation ran.
        market_capitalization: The market capitalization the classic Z used; ``None`` for Z'' and for a run that did
            not reach it.
        input_failure: The provider failure that stopped the assembly; ``None`` otherwise.
        warnings: Warnings about the run, in order.
        diagnostics: Notes on how the inputs were assembled, in order.
        method_version: The version of the calculation that made the result; a stored result keeps its own.
    """

    ticker: str
    requested_as_of: datetime | None
    effective_as_of: datetime
    instrument_profile: InstrumentProfile | None
    execution_status: CalculationStatus
    reason_code: ReasonCode | None
    reason: str | None
    industry_class: IndustryClass | None
    industry_class_unknown: InputUnavailable | None
    anchor: AnchorFilingEvidence | None
    model: AltmanModel | None
    altman: AltmanScore | None
    market_capitalization: MarketCapEvidence | None
    input_failure: MetricInputsFailure | None
    warnings: tuple[str, ...]
    diagnostics: tuple[str, ...]
    method_version: int = METHOD_VERSION
    schema_version: int = field(init=False, default=RESULT_SCHEMA_VERSION)
    strategy_id: AnalysisId = field(init=False, default=ANALYSIS_ID)
    method_id: MethodId = field(init=False, default=METHOD_ID)

    def __post_init__(self) -> None:
        """Require the fields of each status to agree: a reason exactly when not ok, a score exactly when it ran."""
        if self.method_version not in (*OLDER_METHOD_VERSIONS, METHOD_VERSION):
            raise ValueError("The method version is not one this strategy reads.")
        status = self.execution_status
        if (status is CalculationStatus.OK) != (self.reason_code is None):
            raise ValueError("A reason code is set exactly when the run is not ok.")
        if (self.reason_code is None) != (self.reason is None):
            raise ValueError("A reason is set exactly when there is a reason code.")
        if (self.model is None) != (self.altman is None) or (
            self.altman is not None and self.altman.model is not self.model
        ):
            raise ValueError("The model and its calculation are held together.")
        if self.input_failure is None:
            if status is CalculationStatus.PROVIDER_ERROR:
                raise ValueError("A provider failure is held exactly when the run is stopped by one.")
        else:
            if self.altman is not None or status is not provider_stopped_status_of_record(
                self.input_failure.provider_failure
            ):
                raise ValueError("A run a provider failure stopped holds no score and the status that failure gives.")
            expected = (
                ReasonCode.PROVIDER_NO_DATA
                if status is CalculationStatus.INPUT_UNAVAILABLE
                else ReasonCode.PROVIDER_ERROR
            )
            if self.reason_code is not expected:
                raise ValueError(f"A run a provider failure stopped has the reason code {expected.value}.")
        if self.altman is not None and status is CalculationStatus.OK and self.altman.zone is None:
            raise ValueError("An ok run holds a score with a zone.")
        if self.altman is not None and (self.industry_class is None) == (self.industry_class_unknown is None):
            raise ValueError("A run that ran holds exactly one of the industry class and why it is unknown.")
        if self.market_capitalization is not None and self.model is not AltmanModel.Z:
            raise ValueError("Only the classic Z reads a market capitalization.")

    @property
    def provider_failure(self) -> ProviderFailureRecord | None:
        """Return the record of the provider failure that stopped the run, when it was classified."""
        return None if self.input_failure is None else self.input_failure.provider_failure


def _balance_operand(item: BalanceSheetValue | InputUnavailable) -> Value:
    """Return a balance-sheet operand as a resolved input, or the unavailable input that states why."""
    if isinstance(item, InstantAbsence):
        return InputUnavailable(
            absence_reason_code(item.reason), f"The balance sheet reports none at {item.period_end}: {item.detail}"
        )
    return item


def _annual_operand(item: AnnualValue | InputUnavailable) -> Value:
    """Return an annual operand as a resolved input, or the unavailable input that states why."""
    if item is None:
        return InputUnavailable(ReasonCode.MISSING_FACT, "The filings report none for that fiscal year.")
    return item


_EBIT_PARTS = (FinancialField.PRETAX_INCOME, FinancialField.INTEREST_EXPENSE)
"""What EBIT is worked out from when the filings report no operating income."""


def _model_of(industry_class: IndustryClass) -> AltmanModel:
    """Return the model of an industry class: the classic Z for a manufacturer, Z'' for every other class."""
    return AltmanModel.Z if industry_class is IndustryClass.MANUFACTURER else AltmanModel.Z_DOUBLE_PRIME


class AltmanAnalyzer(BaseAnalyzer[AltmanResult]):
    """Assemble the operands of the selected model and calculate the Altman Z-Score.

    Args:
        resolver: Resolves the balance-sheet series and the annual series through the SEC adapter.
        industry_classes: Gives the as-filed SIC code of the anchor filing, which classifies the issuer.
        market_data: What the classic Z needs for its market capitalization.
    """

    def __init__(
        self, resolver: InputResolver, industry_classes: AsFiledSicSource, market_data: MarketCapDependencies
    ) -> None:
        """Retain the resolver, the as-filed SIC source and the market-data dependencies."""
        self._resolver = resolver
        self._industry_classes = industry_classes
        self._market_data = market_data

    def run_analysis(self, ticker: str, context: AnalysisContext) -> AltmanResult:
        """Return the evidence of one Altman Z-Score run for ``ticker``."""
        boundary = context.effective_as_of
        if boundary.utcoffset() is None:
            raise ValueError("Altman effective execution time must be timezone-aware.")
        normalized = normalize_ticker(ticker)
        validate_profile_ticker(
            ticker,
            context.instrument_profile,
            mismatch_message="Instrument profile ticker does not match the Altman analysis ticker.",
        )
        if is_known_etf(context.instrument_profile):
            return self._stopped(
                normalized,
                context,
                CalculationStatus.NOT_APPLICABLE,
                ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE,
                "The Altman Z-Score is a company-level analysis of reported financial statements and does not apply "
                "to an ETF. No holdings-level analysis was performed.",
            )
        with anchor_year_end_scope(self._resolver, ticker=normalized, as_of=context.as_of) as anchor:
            return self._at_anchor(anchor, normalized, context)

    def _stopped(  # noqa: PLR0913
        self,
        ticker: str,
        context: AnalysisContext,
        status: CalculationStatus,
        reason_code: ReasonCode,
        reason: str,
        *,
        filing: AnchorFilingEvidence | None = None,
        industry_class: IndustryClass | None = None,
        unknown: InputUnavailable | None = None,
    ) -> AltmanResult:
        """Return a run that holds no score, for a reason that is not a provider failure."""
        return AltmanResult(
            ticker=ticker,
            requested_as_of=context.as_of,
            effective_as_of=context.effective_as_of,
            instrument_profile=context.instrument_profile,
            execution_status=status,
            reason_code=reason_code,
            reason=reason,
            industry_class=industry_class,
            industry_class_unknown=unknown,
            anchor=filing,
            model=None,
            altman=None,
            market_capitalization=None,
            input_failure=None,
            warnings=stale_anchor_warnings(filing, context.effective_as_of),
            diagnostics=(),
        )

    def _failure_result(
        self,
        failure: MetricInputsFailure,
        ticker: str,
        context: AnalysisContext,
        filing: AnchorFilingEvidence | None = None,
    ) -> AltmanResult:
        """Return the outcome of a provider failure: the failure and no score.

        A ``no_data`` failure is ``input_unavailable`` with ``provider_no_data`` and the message the provider names;
        any other failure is ``provider_error``. A failure after the anchor was resolved keeps the anchor filing.
        """
        record = failure.provider_failure
        if record is not None and is_no_data(record):
            failure = replace(
                failure, reason=no_data_message(record, what=input_label(failure.input_name), ticker=ticker)
            )
            reason_code = ReasonCode.PROVIDER_NO_DATA
        else:
            reason_code = failure.reason_code
        return AltmanResult(
            ticker=ticker,
            requested_as_of=context.as_of,
            effective_as_of=context.effective_as_of,
            instrument_profile=context.instrument_profile,
            execution_status=provider_stopped_status_of_record(record),
            reason_code=reason_code,
            reason=failure.reason,
            industry_class=None,
            industry_class_unknown=None,
            anchor=filing,
            model=None,
            altman=None,
            market_capitalization=None,
            input_failure=failure,
            warnings=stale_anchor_warnings(filing, context.effective_as_of),
            diagnostics=(f"The assembly stopped at the input {failure.input_name.replace('_', ' ')}.",),
        )

    def _at_anchor(
        self, anchor: AnchorYearEnd | InputUnavailable | MetricInputsFailure, ticker: str, context: AnalysisContext
    ) -> AltmanResult:
        """Assemble the inputs at the open scope's anchor, or stop with the anchor's reason."""
        if isinstance(anchor, MetricInputsFailure):
            return self._failure_result(anchor, ticker, context)
        if isinstance(anchor, InputUnavailable):
            return self._stopped(
                ticker, context, CalculationStatus.INPUT_UNAVAILABLE, anchor.reason_code, anchor.reason
            )
        filing = assess_anchor_filing(anchor, context.effective_as_of)
        classified = resolve_industry_class(self._industry_classes, ticker=ticker, as_of=context.as_of)
        if isinstance(classified, MetricInputsFailure):
            return self._failure_result(classified, ticker, context, filing)
        outcome = applicability_of(ALTMAN_SECTOR_GATE, classified.industry_class)
        if outcome.outcome is Applicability.NOT_APPLICABLE:
            return self._stopped(
                ticker,
                context,
                CalculationStatus.NOT_APPLICABLE,
                ReasonCode.INDUSTRY_CLASS_NOT_APPLICABLE,
                _FINANCIAL_REASON,
                filing=filing,
                industry_class=classified.industry_class,
            )
        if classified.industry_class is None:
            unknown = classified.unknown
            assert unknown is not None  # the resolution holds exactly one of the class and the reason
            return self._stopped(
                ticker,
                context,
                CalculationStatus.INPUT_UNAVAILABLE,
                ReasonCode.INDUSTRY_CLASS_UNKNOWN,
                f"{unknown.reason} The Altman Z-Score selects its model from the industry class and uses no default.",
                filing=filing,
                unknown=unknown,
            )
        return self._calculate(anchor, ticker, context, filing, classified.industry_class)

    def _ebit(
        self,
        operating_income: AnnualValue | InputUnavailable,
        anchor: AnchorYearEnd,
        ticker: str,
        context: AnalysisContext,
    ) -> MetricEvidence | InputUnavailable | MetricInputsFailure:
        """Return the shared EBIT of the year, reading its two parts only when no operating income is reported."""
        if isinstance(operating_income, InputUnavailable):
            return operating_income
        if operating_income is not None:
            return compute_ebit(operating_income)
        parts = resolve_annual_values(
            self._resolver, anchor=anchor, ticker=ticker, fields=_EBIT_PARTS, as_of=context.as_of
        )
        if isinstance(parts, (InputUnavailable, MetricInputsFailure)):
            return parts
        pretax, interest = (parts[name] for name in _EBIT_PARTS)
        if isinstance(pretax, InputUnavailable):
            return pretax
        if isinstance(interest, InputUnavailable):
            return interest
        return compute_ebit(None, pretax, interest)

    def _calculate(
        self,
        anchor: AnchorYearEnd,
        ticker: str,
        context: AnalysisContext,
        filing: AnchorFilingEvidence,
        industry_class: IndustryClass,
    ) -> AltmanResult:
        """Read the operands of the class's model at the anchor year-end and calculate the score."""
        model = _model_of(industry_class)
        fields = (
            (*_BALANCE_FIELDS, FinancialField.TOTAL_EQUITY) if model is AltmanModel.Z_DOUBLE_PRIME else _BALANCE_FIELDS
        )
        balance = resolve_balance_sheet_values(
            self._resolver, anchor=anchor, ticker=ticker, fields=fields, as_of=context.as_of
        )
        if isinstance(balance, MetricInputsFailure):
            return self._failure_result(balance, ticker, context, filing)
        annual_fields = (FinancialField.OPERATING_INCOME, *((FinancialField.SALES,) if model is AltmanModel.Z else ()))
        annual = resolve_annual_values(
            self._resolver, anchor=anchor, ticker=ticker, fields=annual_fields, as_of=context.as_of
        )
        if isinstance(annual, MetricInputsFailure):
            return self._failure_result(annual, ticker, context, filing)

        ebit = self._ebit(
            annual if isinstance(annual, InputUnavailable) else annual[FinancialField.OPERATING_INCOME],
            anchor,
            ticker,
            context,
        )
        if isinstance(ebit, MetricInputsFailure):
            return self._failure_result(ebit, ticker, context, filing)

        def held(name: FinancialField) -> Value:
            return balance if isinstance(balance, InputUnavailable) else _balance_operand(balance[name])

        def yearly(name: FinancialField) -> Value:
            return annual if isinstance(annual, InputUnavailable) else _annual_operand(annual[name])

        total_assets = held(FinancialField.TOTAL_ASSETS)
        market: MarketCapEvidence | InputUnavailable | None = None
        preferred: Value | None = None
        if model is AltmanModel.Z:
            fetched = self._market_capitalization(anchor, ticker, context, total_assets)
            if isinstance(fetched, MetricInputsFailure):
                return self._failure_result(fetched, ticker, context, filing)
            market = fetched
            if isinstance(market, MarketCapEvidence) and market.result.status is MetricStatus.OK:
                amount = resolve_preferred_equity(
                    self._resolver, anchor=anchor, ticker=ticker, as_of=context.as_of, use_cache=context.use_cache
                )
                if isinstance(amount, MetricInputsFailure):
                    return self._failure_result(amount, ticker, context, filing)
                preferred = amount
        inputs = AltmanInputs(
            model=model,
            current_assets=held(FinancialField.CURRENT_ASSETS),
            current_liabilities=held(FinancialField.CURRENT_LIABILITIES),
            total_assets=total_assets,
            total_liabilities=held(FinancialField.TOTAL_LIABILITIES),
            retained_earnings=held(FinancialField.RETAINED_EARNINGS),
            ebit=ebit,
            total_equity=held(FinancialField.TOTAL_EQUITY) if model is AltmanModel.Z_DOUBLE_PRIME else None,
            sales=yearly(FinancialField.SALES) if model is AltmanModel.Z else None,
            market_capitalization=market,
            preferred_equity=preferred,
            year_end=anchor.year_end,
        )
        score = calculate_altman(inputs)
        status = CalculationStatus.OK if score.zone is not None else CalculationStatus.INPUT_UNAVAILABLE
        return AltmanResult(
            ticker=ticker,
            requested_as_of=context.as_of,
            effective_as_of=context.effective_as_of,
            instrument_profile=context.instrument_profile,
            execution_status=status,
            reason_code=score.score.reason_code,
            reason=score.score.reason,
            industry_class=industry_class,
            industry_class_unknown=None,
            anchor=filing,
            model=model,
            altman=score,
            market_capitalization=market if isinstance(market, MarketCapEvidence) else None,
            input_failure=None,
            warnings=(
                *stale_anchor_warnings(filing, context.effective_as_of),
                *filing_source_warnings(inputs),
                *((_PREFERRED_LEFT_OUT,) if isinstance(preferred, InputUnavailable) else ()),
            ),
            diagnostics=(f"Model {model.value} was selected for the industry class {industry_class.value}.",),
        )

    def _market_capitalization(
        self, anchor: AnchorYearEnd, ticker: str, context: AnalysisContext, total_assets: Value
    ) -> MarketCapEvidence | InputUnavailable | MetricInputsFailure:
        """Return the market capitalization at the anchor year-end, or the reason the classic Z cannot have one.

        The filing currency is the currency of the total assets. Without total assets no currency is known and the
        score is unavailable anyway, so no market-data request is made.
        """
        if isinstance(total_assets, InputUnavailable):
            return InputUnavailable(
                ReasonCode.MARKET_CAP_UNAVAILABLE,
                "No market capitalization was requested: total assets are unavailable.",
            )
        inputs = resolve_market_cap_inputs(
            self._market_data.resolver,
            self._market_data.split_history,
            self._market_data.listing,
            anchor=anchor,
            ticker=ticker,
            filing_currency=total_assets.currency,
            quote_provider_id=YFINANCE_PROVIDER_ID,
            as_of=context.as_of,
            effective_as_of=context.effective_as_of,
            use_cache=context.use_cache,
        )
        if isinstance(inputs, MetricInputsFailure):
            return inputs
        return inputs.market_cap()
