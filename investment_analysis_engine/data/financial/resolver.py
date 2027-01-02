"""Provider-neutral valuation input resolution with provenance and temporal integrity."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.clock import effective_as_of
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind, ProviderFailureRecord
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.financial.cache import ResolvedInputCacheKey, ResolvedInputCacheProtocol
from investment_analysis_engine.data.financial.facts import (
    ANNUAL_PERIOD_FIELDS,
    COVER_PAGE_BASIS,
    FINANCIAL_FIELD_LABELS,
    INSTANT_SERIES_FIELDS,
    MAX_COVER_PAGE_DAYS,
    PREFERRED_ARREARS_NOTE,
    PREFERRED_CLASSES_NOTE,
    UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE,
    AnnualSeriesFacts,
    AnnualSeriesProvider,
    FactsNotAvailableAsOf,
    FinancialFactRequest,
    FinancialFactsProvider,
    FinancialField,
    FinancialProviderError,
    FinancialUnit,
    InstantAbsence,
    InstantSeriesProvider,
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
    ComponentLineage,
    PeriodKind,
    ResolvedInput,
    SourceKind,
)
from investment_analysis_engine.data.financial.quality import financial_quality_error
from investment_analysis_engine.data.financial.quote_freshness import (
    DEFAULT_QUOTE_FRESHNESS_POLICY,
    QuoteFreshnessEvidence,
    QuoteFreshnessPolicy,
    evaluate_quote_freshness,
    quote_timing_message,
)
from investment_analysis_engine.data.financial.resolution_trace import (
    ResolutionEvent,
    ResolutionOutcome,
    ResolutionStage,
    ResolutionTrace,
)
from investment_analysis_engine.data.market_data import DatedSplitAdjustedHistoryProvider
from investment_analysis_engine.data.provider_failure import failure_record
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.quality import QualityContext, QualityDecision, QualityOutcome
from investment_analysis_engine.data.quality_reporting import publish_quality

# ---------------------------------------------------------------------------
# InputResolutionResult
# ---------------------------------------------------------------------------


def _provider_lineage(fact: ProviderFact, *, resolved_at: datetime, as_of: datetime | None) -> ComponentLineage | None:
    """Retain typed adapter derivation sources through ordinary cache serialization."""
    if not fact.source_facts:
        return None
    assert fact.source_transformation is not None
    return ComponentLineage(
        transformation=fact.source_transformation,
        components=tuple(
            _resolved_share_source(source, resolved_at=resolved_at, as_of=as_of)
            if isinstance(source, ProviderShareSource)
            else _resolved_amount_source(source, resolved_at=resolved_at, as_of=as_of)
            if isinstance(source, ProviderAmountSource)
            else ResolvedInput(
                field_name=source.field_name.value,
                value=source.value,
                source_kind=SourceKind.DERIVED if source.source_facts else SourceKind.PROVIDER,
                resolved_at=resolved_at,
                basis=source.basis,
                units=source.units.value,
                currency=source.currency,
                provider_id=source.provider_id,
                provider_field=source.provider_field,
                observation_period_start=source.observation_period_start,
                observation_period_end=source.observation_period_end,
                available_at=source.available_at,
                as_of=as_of,
                retrieved_at=source.retrieved_at,
                notes=source.notes,
                provider_fact_id=source.provider_fact_id,
                lineage=_provider_lineage(source, resolved_at=resolved_at, as_of=as_of),
            )
            for source in fact.source_facts
        ),
    )


def _resolved_share_source(
    source: ProviderShareSource, *, resolved_at: datetime, as_of: datetime | None
) -> ResolvedInput:
    """Carry raw shares without relabelling treasury shares as outstanding."""
    return ResolvedInput(
        field_name=source.provider_field,
        value=source.value,
        source_kind=SourceKind.PROVIDER,
        resolved_at=resolved_at,
        basis="fiscal_year_end",
        units="shares",
        provider_id=source.provider_id,
        provider_field=source.provider_field,
        observation_period_end=source.observation_period_end,
        available_at=source.available_at,
        as_of=as_of,
        retrieved_at=source.retrieved_at,
        provider_fact_id=source.provider_fact_id,
    )


def _resolved_amount_source(
    source: ProviderAmountSource, *, resolved_at: datetime, as_of: datetime | None
) -> ResolvedInput:
    """Carry one term of a derived currency amount with its own period end and filing time."""
    return ResolvedInput(
        field_name=source.provider_field,
        value=source.value,
        source_kind=SourceKind.PROVIDER,
        resolved_at=resolved_at,
        basis="fiscal_year_end",
        units=FinancialUnit.CURRENCY.value,
        currency=source.currency,
        provider_id=source.provider_id,
        provider_field=source.provider_field,
        observation_period_end=source.observation_period_end,
        available_at=source.available_at,
        as_of=as_of,
        retrieved_at=source.retrieved_at,
        period_kind=PeriodKind.INSTANT,
        provider_fact_id=source.provider_fact_id,
    )


@dataclass(frozen=True)
class InstantSeriesResolution:
    """Outcome of resolving one balance-sheet field at named fiscal year-ends.

    Invariants:
        - ``OK`` requires at least one resolved input and no ``reason``.
        - ``INPUT_UNAVAILABLE`` and ``PROVIDER_ERROR`` carry no resolved input and a non-empty ``reason``;
          ``INPUT_UNAVAILABLE`` still lists the absences it found.
        - ``provider_failure`` is present only with ``PROVIDER_ERROR``.

    Attributes:
        status: The resolution outcome.
        inputs: One resolved input per requested date that has a value, oldest year-end first.
        absences: The requested dates with no value, each with its reason.
        reason: Non-empty explanation when status is not ``OK``.
        resolution_trace: Ordered resolver events actually observed for this resolution.
        provider_failure: The kind and provider of a ``PROVIDER_ERROR`` outcome.
    """

    status: CalculationStatus
    inputs: tuple[ResolvedInput, ...] = ()
    absences: tuple[InstantAbsence, ...] = ()
    reason: str | None = None
    resolution_trace: ResolutionTrace = field(default_factory=ResolutionTrace, compare=False)
    provider_failure: ProviderFailureRecord | None = None

    def __post_init__(self) -> None:
        """Enforce status/value invariants."""
        if self.status is CalculationStatus.OK:
            if not self.inputs or self.reason is not None or self.provider_failure is not None:
                raise ValueError("InstantSeriesResolution: OK requires inputs and no reason or failure.")
        elif self.inputs or not self.reason:
            raise ValueError("InstantSeriesResolution: a non-OK status requires a reason and no inputs.")
        if self.provider_failure is not None and self.status is not CalculationStatus.PROVIDER_ERROR:
            raise ValueError("InstantSeriesResolution: provider_failure requires PROVIDER_ERROR.")


class LeftOutReason(StrEnum):
    """Why ``InputResolver.resolve_annual_series`` left an observation out of the series it returned."""

    NOT_AVAILABLE_AT_BOUNDARY = "not_available_at_boundary"
    FAILED_QUALITY_CHECK = "failed_quality_check"
    EARLIER_BASIS = "earlier_basis"
    CONFLICTING_VERSIONS = "conflicting_versions"


EARLIER_BASIS_MESSAGE: Final = (
    "Reported only before a later filing restated other years (for example after a stock split); "
    "not combined with the restated years."
)
"""The reason of an observation left out as ``LeftOutReason.EARLIER_BASIS``, which states only what was observed."""

CONFLICTING_VERSIONS_MESSAGE: Final = "Filings filed together give different values for this year; not used."
"""The reason of an observation left out as ``LeftOutReason.CONFLICTING_VERSIONS``."""


@dataclass(frozen=True)
class LeftOutObservation:
    """One observation a provider reported that is not in the series, with the reason it was left out.

    Attributes:
        observation_period_end: The end of the observation's period.
        why: The kind of reason, which a caller branches on.
        reason: The explanation, for display only.
    """

    observation_period_end: datetime | None
    why: LeftOutReason
    reason: str


@dataclass(frozen=True)
class AnnualSeriesResolution:
    """Outcome of resolving one completed-annual field as a series of fiscal years.

    Invariants:
        - ``OK`` requires at least one resolved input and no ``reason`` or ``provider_failure``.
        - Any other status carries no resolved input and a non-empty ``reason``.
        - ``provider_failure`` is present only with ``PROVIDER_ERROR``.
        - ``not_available_as_of`` is set only with ``INPUT_UNAVAILABLE``.

    Attributes:
        status: The resolution outcome.
        inputs: Every observation the provider reported that passed the checks, oldest period first and, within a
            period, earliest available first. No selection among them is made here.
        reason: Non-empty explanation when status is not ``OK``.
        resolution_trace: Ordered resolver events actually observed for this resolution.
        provider_failure: The kind and provider of a ``PROVIDER_ERROR`` outcome.
        not_available_as_of: Whether the provider said the subject has nothing public at the boundary
            (``FactsNotAvailableAsOf``), as against having no observation of this field.
        left_out: The observations the provider reported that are not in ``inputs``, in the provider's order, each
            with the reason it was left out. Empty when none was.
        provider_error_detail: The provider's own error message, present only when the provider failed (as against
            an answer the resolver rejected, whose explanation is ``reason``).
        reason_code: The code of why the input is unavailable, set only with ``INPUT_UNAVAILABLE`` and only when the
            provider gave a reason that the other attributes do not carry.
    """

    status: CalculationStatus
    inputs: tuple[ResolvedInput, ...] = ()
    reason: str | None = None
    resolution_trace: ResolutionTrace = field(default_factory=ResolutionTrace, compare=False)
    provider_failure: ProviderFailureRecord | None = None
    not_available_as_of: bool = False
    left_out: tuple[LeftOutObservation, ...] = ()
    provider_error_detail: str | None = None
    reason_code: ReasonCode | None = None

    def __post_init__(self) -> None:
        """Enforce status/value invariants."""
        if self.reason_code is not None and self.status is not CalculationStatus.INPUT_UNAVAILABLE:
            raise ValueError("AnnualSeriesResolution: reason_code requires INPUT_UNAVAILABLE.")
        if self.provider_error_detail is not None and self.status is not CalculationStatus.PROVIDER_ERROR:
            raise ValueError("AnnualSeriesResolution: provider_error_detail requires PROVIDER_ERROR.")
        if self.status is CalculationStatus.OK:
            if not self.inputs or self.reason is not None or self.provider_failure is not None:
                raise ValueError("AnnualSeriesResolution: OK requires inputs and no reason or failure.")
        elif self.inputs or not self.reason:
            raise ValueError("AnnualSeriesResolution: a non-OK status requires a reason and no inputs.")
        if self.provider_failure is not None and self.status is not CalculationStatus.PROVIDER_ERROR:
            raise ValueError("AnnualSeriesResolution: provider_failure requires PROVIDER_ERROR.")
        if self.not_available_as_of and self.status is not CalculationStatus.INPUT_UNAVAILABLE:
            raise ValueError("AnnualSeriesResolution: not_available_as_of requires INPUT_UNAVAILABLE.")


@dataclass(frozen=True)
class InputResolutionResult:
    """Outcome of a single-fact input resolution.

    Invariants:
        - ``OK`` requires ``resolved_input`` present and ``reason`` is ``None``.
        - ``INVALID_INPUT``, ``INPUT_UNAVAILABLE``, ``PROVIDER_ERROR`` require
          ``resolved_input`` is ``None`` and a non-empty ``reason``.
        - ``provider_failure`` is present only with ``PROVIDER_ERROR``; it is absent there only for a failure
          the adapter did not classify.
        - ``NOT_APPLICABLE`` is calculator-level semantics and is rejected here.

    Attributes:
        status: The resolution outcome.
        resolved_input: Present only when status is ``OK``.
        reason: Non-empty explanation when status is not ``OK``.
        resolution_trace: Ordered resolver events actually observed for this resolution.
        provider_failure: The kind and provider of a ``PROVIDER_ERROR`` outcome.
        left_out: The observations of a series the provider reported that are not in it because they were reported
            only on an earlier basis or their latest versions disagree, each with the reason. Set only by the
            three-year-average EPS resolution, and only when it comes up short of three years.
        reason_code: The code of why the input is unavailable; set exactly when status is ``INPUT_UNAVAILABLE``.
    """

    status: CalculationStatus
    resolved_input: ResolvedInput | None = None
    reason: str | None = None
    resolution_trace: ResolutionTrace = field(default_factory=ResolutionTrace, compare=False)
    quote_freshness: QuoteFreshnessEvidence | None = None
    provider_failure: ProviderFailureRecord | None = None
    left_out: tuple[LeftOutObservation, ...] = ()
    reason_code: ReasonCode | None = None

    def __post_init__(self) -> None:
        """Enforce status/value invariants."""
        if self.status is CalculationStatus.NOT_APPLICABLE:
            msg = "InputResolutionResult does not permit CalculationStatus.NOT_APPLICABLE."
            raise ValueError(msg)
        if self.provider_failure is not None and self.status is not CalculationStatus.PROVIDER_ERROR:
            msg = "InputResolutionResult: provider_failure requires status PROVIDER_ERROR."
            raise ValueError(msg)
        if self.reason_code is not None and self.status is not CalculationStatus.INPUT_UNAVAILABLE:
            msg = "InputResolutionResult: reason_code requires status INPUT_UNAVAILABLE."
            raise ValueError(msg)
        if self.status is CalculationStatus.INPUT_UNAVAILABLE and self.reason_code is None:
            msg = "InputResolutionResult: status INPUT_UNAVAILABLE requires a reason_code."
            raise ValueError(msg)
        if self.status is CalculationStatus.OK:
            if self.resolved_input is None:
                msg = "InputResolutionResult: status OK requires resolved_input to be present."
                raise ValueError(msg)
            if self.reason is not None:
                msg = "InputResolutionResult: status OK requires reason to be None."
                raise ValueError(msg)
        else:
            if self.resolved_input is not None:
                msg = f"InputResolutionResult: status {self.status} requires resolved_input to be None."
                raise ValueError(msg)
            if not self.reason:
                msg = f"InputResolutionResult: status {self.status} requires a non-empty reason."
                raise ValueError(msg)


# ---------------------------------------------------------------------------
# InputResolver
# ---------------------------------------------------------------------------


# The version of every financial fact stored through ``InputResolver``. It is bumped when a stored shape or a
# value-bearing enumeration changes, and an entry stored under an older version is refused and fetched again.
# Version 2: ``PeriodKind`` gained ``instant`` and the share-count fact gained the IFRS and cover-page paths.
# Version 3: a preferred share count is that of the newest annual report, never of an older one.
DEFAULT_CACHE_SCHEMA_VERSION = 3

_FISCAL_YEAR_BASIS = "fiscal_year"

_CACHE_SET_ASIDE = (
    "The cached entry was set aside because its period is not the anchor filing's; the provider's answer replaces it."
)

_CACHE_READS_SUSPENDED: ContextVar[bool] = ContextVar("financial_cache_reads_suspended", default=False)
"""Whether resolutions in this context skip reading the cache. Writes still happen, so the provider's answer replaces
the entry that was set aside."""


class InputResolver:
    """Resolve a single financial fact through override, cache, or provider.

    Precedence for one field:
        1. Explicit override (short-circuits cache and provider).
        2. Valid cache entry (relabelled as CACHE source).
        3. Configured provider (validated, then optionally cached).
        4. Explicit unavailable / provider-error outcome.

    Args:
        provider: The configured ``FinancialFactsProvider``.
        cache: Optional resolved-input cache implementation.
        clock: Required zero-argument callable returning a timezone-aware datetime.
        cache_schema_version: Positive integer schema version for cache keys.
    """

    def __init__(  # noqa: PLR0913
        self,
        provider: FinancialFactsProvider,
        cache: ResolvedInputCacheProtocol | None = None,
        cache_schema_version: int = DEFAULT_CACHE_SCHEMA_VERSION,
        *,
        clock: Callable[[], datetime],
        quote_freshness_policy: QuoteFreshnessPolicy = DEFAULT_QUOTE_FRESHNESS_POLICY,
        exchange_rates: ExchangeRates | None = None,
        split_history: DatedSplitAdjustedHistoryProvider | None = None,
    ) -> None:
        """Create an ``InputResolver``.

        Args:
            provider: The configured ``FinancialFactsProvider``.
            quote_freshness_policy: Independent maximum age for quote-response reuse.
            exchange_rates: Where a price comparison finds the rate to convert a quote in another currency; ``None``
                leaves such a comparison unavailable.
            split_history: Where a price comparison finds the stock splits since a filing; ``None`` compares the quote
                as it is.
            cache: Optional resolved-input cache.
            clock: Required clock callable returning a timezone-aware datetime.
            cache_schema_version: Positive integer schema version for cache keys.

        Raises:
            ValueError: If ``cache_schema_version`` is less than 1.
        """
        if cache_schema_version < 1:
            msg = f"cache_schema_version must be >= 1 (received {cache_schema_version})."
            raise ValueError(msg)
        self._provider = provider
        self._cache = cache
        self._clock = clock
        self._schema_version = cache_schema_version
        self._quote_freshness_policy = quote_freshness_policy
        self._exchange_rates = exchange_rates
        self._split_history = split_history

    @property
    def split_history(self) -> DatedSplitAdjustedHistoryProvider | None:
        """Return where a price comparison finds stock splits, or ``None`` when it does not look for them."""
        return self._split_history

    @property
    def exchange_rates(self) -> ExchangeRates | None:
        """Return where a price comparison finds exchange rates, or ``None`` when conversion is not offered."""
        return self._exchange_rates

    def resolve_instant_series(self, request: InstantSeriesRequest) -> InstantSeriesResolution:
        """Resolve one balance-sheet field at the requested fiscal year-ends.

        Returns one resolved input for each date the provider reports and the dates it does not, each with its
        reason. No convention fills an absent date: whether an absent component counts as zero is decided by the
        metric that uses it. The series is not cached.
        """
        field_name = request.field_name.value
        trace = _trace_event(
            field_name,
            ResolutionStage.PROVIDER,
            ResolutionOutcome.ATTEMPTED,
            f"Requested {field_name} at {len(request.period_ends)} year-end(s) from provider {request.provider_id!r}.",
            now=self._clock(),
        )
        if not isinstance(self._provider, InstantSeriesProvider):
            return self._instant_failure(
                request,
                trace,
                CalculationStatus.INPUT_UNAVAILABLE,
                f"Provider {request.provider_id!r} does not serve balance-sheet series.",
            )
        try:
            answer = self._provider.fetch_instant_series(
                request, effective_as_of=effective_as_of(request.as_of, self._clock())
            )
        except FinancialProviderError as exc:
            return self._instant_failure(
                request, trace, CalculationStatus.PROVIDER_ERROR, f"Provider error: {exc}", failure=failure_record(exc)
            )
        rejected = _instant_answer_error(request, answer.facts, answer.absences, self._clock())
        if rejected is not None:
            return self._instant_failure(
                request,
                trace,
                CalculationStatus.PROVIDER_ERROR,
                rejected,
                failure=_rejected_instant_answer(request),
            )
        if not answer.facts:
            return self._instant_failure(
                request,
                trace,
                CalculationStatus.INPUT_UNAVAILABLE,
                f"Provider reported no {field_name} at any requested year-end.",
                absences=answer.absences,
            )
        resolved_at = self._clock()
        inputs = tuple(
            ResolvedInput(
                field_name=field_name,
                value=fact.value,
                source_kind=SourceKind.DERIVED if fact.source_facts else SourceKind.PROVIDER,
                resolved_at=resolved_at,
                basis=fact.basis,
                units=fact.units.value,
                currency=fact.currency,
                provider_id=fact.provider_id,
                provider_field=fact.provider_field,
                observation_period_end=fact.observation_period_end,
                available_at=fact.available_at,
                as_of=request.as_of,
                retrieved_at=fact.retrieved_at,
                notes=fact.notes,
                period_kind=fact.period_kind,
                provider_fact_id=fact.provider_fact_id,
                lineage=_provider_lineage(fact, resolved_at=resolved_at, as_of=request.as_of),
            )
            for fact in sorted(answer.facts, key=lambda item: item.observation_period_end or resolved_at)
        )
        return InstantSeriesResolution(
            status=CalculationStatus.OK,
            inputs=inputs,
            absences=answer.absences,
            resolution_trace=trace.append(
                _event(
                    field_name,
                    ResolutionStage.PROVIDER,
                    ResolutionOutcome.SUCCESS,
                    f"{len(inputs)} year-end(s) resolved; {len(answer.absences)} absent.",
                    now=self._clock(),
                )
            ),
        )

    def _instant_failure(  # noqa: PLR0913
        self,
        request: InstantSeriesRequest,
        trace: ResolutionTrace,
        status: CalculationStatus,
        reason: str,
        *,
        failure: ProviderFailureRecord | None = None,
        absences: tuple[InstantAbsence, ...] = (),
    ) -> InstantSeriesResolution:
        """Build a non-OK series resolution with its closing trace event."""
        outcome = (
            ResolutionOutcome.ERROR if status is CalculationStatus.PROVIDER_ERROR else ResolutionOutcome.UNAVAILABLE
        )
        return InstantSeriesResolution(
            status=status,
            absences=absences,
            reason=reason,
            provider_failure=failure,
            resolution_trace=trace.append(
                _event(request.field_name.value, ResolutionStage.PROVIDER, outcome, reason, now=self._clock())
            ),
        )

    def resolve_annual_series(  # noqa: PLR0911, PLR0912
        self, request: FinancialFactRequest
    ) -> AnnualSeriesResolution:
        """Resolve one completed-annual field as the series of fiscal years the provider reports.

        The provider is called once. An answer that does not coherently answer the request (another subject, field,
        provider or basis, or an observation that is not a completed annual period with both ends) is rejected as a
        whole, as a ``PROVIDER_ERROR``. An observation that is not temporally eligible at the boundary, or that fails
        the quality checks, is left out and the others stand. Every remaining observation is returned as a resolved
        input; choosing the year, and between versions of it, is the caller's. The series is not cached.

        The request must have ``basis="fiscal_year"``; any other basis is ``INVALID_INPUT``.
        """
        field_name = request.field_name.value
        if request.basis != _FISCAL_YEAR_BASIS:
            reason = f"resolve_annual_series requires basis={_FISCAL_YEAR_BASIS!r} (received {request.basis!r})."
            return AnnualSeriesResolution(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name, ResolutionStage.VALIDATION, ResolutionOutcome.INVALID, reason, now=self._clock()
                ),
            )
        trace = _trace_event(
            field_name,
            ResolutionStage.PROVIDER,
            ResolutionOutcome.ATTEMPTED,
            f"Requested the {field_name} fiscal-year series from provider {request.provider_id!r}.",
            now=self._clock(),
        )
        try:
            boundary = effective_as_of(request.as_of, self._clock())
            if isinstance(self._provider, AnnualSeriesProvider):
                answer = self._provider.fetch_annual_series(request, effective_as_of=boundary)
            else:
                answer = AnnualSeriesFacts(self._provider.fetch_facts(request, effective_as_of=boundary))
            facts = answer.facts
        except FactsNotAvailableAsOf as exc:
            return self._annual_failure(
                request, trace, CalculationStatus.INPUT_UNAVAILABLE, str(exc), not_available_as_of=True
            )
        except UnprovenCommonShareError as exc:
            return self._annual_failure(
                request,
                trace,
                CalculationStatus.INPUT_UNAVAILABLE,
                str(exc),
                reason_code=ReasonCode.INCOMPATIBLE_SCOPE,
            )
        except FinancialProviderError as exc:
            return self._annual_failure(
                request,
                trace,
                CalculationStatus.PROVIDER_ERROR,
                f"Provider error: {exc}",
                failure=failure_record(exc),
                provider_error_detail=str(exc),
            )
        resolved_at = self._clock()
        kept: list[ProviderFact] = []
        left_out: list[LeftOutObservation] = []
        for fact in facts:
            validation = _validate_provider_response(request, fact, resolved_at)
            rejected = _annual_fact_error(fact)
            if rejected is None and validation is not None and validation[0] is CalculationStatus.PROVIDER_ERROR:
                rejected = validation[1]
            if rejected is not None:
                return self._annual_failure(
                    request,
                    trace,
                    CalculationStatus.PROVIDER_ERROR,
                    rejected,
                    failure=_rejected_answer(request),
                    outcome=ResolutionOutcome.REJECTED,
                )
            if validation is None:
                kept.append(fact)
            else:
                boundary_error = _boundary_error(request, fact)
                left_out.append(
                    LeftOutObservation(
                        observation_period_end=fact.observation_period_end,
                        why=(
                            LeftOutReason.FAILED_QUALITY_CHECK
                            if boundary_error is None
                            else LeftOutReason.NOT_AVAILABLE_AT_BOUNDARY
                        ),
                        reason=validation[1],
                    )
                )
        reported: dict[LeftOutReason, list[LeftOutObservation]] = {}
        for why, message, dropped in (
            (LeftOutReason.EARLIER_BASIS, EARLIER_BASIS_MESSAGE, answer.earlier_basis),
            (LeftOutReason.CONFLICTING_VERSIONS, CONFLICTING_VERSIONS_MESSAGE, answer.conflicting),
        ):
            records, rejected_dropped = _reported_left_out(request, dropped, resolved_at, why, message)
            if rejected_dropped is not None:
                return self._annual_failure(
                    request,
                    trace,
                    CalculationStatus.PROVIDER_ERROR,
                    rejected_dropped,
                    failure=_rejected_answer(request),
                    outcome=ResolutionOutcome.REJECTED,
                )
            reported[why] = records
            left_out.extend(records)
        if not kept:
            label = FINANCIAL_FIELD_LABELS[request.field_name]
            if not facts and not left_out:
                reason = f"{provider_display_name(request.provider_id)} gave no {label} for this company."
            elif left_out[0].why is LeftOutReason.EARLIER_BASIS:
                reason = f"No {label} observation is on the latest basis: {left_out[0].reason}"
            elif left_out[0].why is LeftOutReason.CONFLICTING_VERSIONS:
                reason = f"No {label} observation is usable: {left_out[0].reason}"
            else:
                reason = f"No {label} observation is eligible at the boundary: {left_out[0].reason}"
            return self._annual_failure(
                request, trace, CalculationStatus.INPUT_UNAVAILABLE, reason, left_out=tuple(left_out)
            )
        inputs = tuple(
            _resolved_from_fact(fact, basis=fact.basis, as_of=request.as_of, resolved_at=resolved_at)
            for fact in sorted(kept, key=_annual_order)
        )
        return AnnualSeriesResolution(
            status=CalculationStatus.OK,
            inputs=inputs,
            left_out=tuple(left_out),
            resolution_trace=trace.append(
                _event(
                    field_name,
                    ResolutionStage.PROVIDER,
                    ResolutionOutcome.SUCCESS,
                    _resolved_message(
                        len(inputs),
                        len(left_out) - sum(len(records) for records in reported.values()),
                        len(reported[LeftOutReason.EARLIER_BASIS]),
                        len(reported[LeftOutReason.CONFLICTING_VERSIONS]),
                    ),
                    now=self._clock(),
                )
            ),
        )

    def _annual_failure(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        trace: ResolutionTrace,
        status: CalculationStatus,
        reason: str,
        *,
        failure: ProviderFailureRecord | None = None,
        not_available_as_of: bool = False,
        outcome: ResolutionOutcome | None = None,
        left_out: tuple[LeftOutObservation, ...] = (),
        provider_error_detail: str | None = None,
        reason_code: ReasonCode | None = None,
    ) -> AnnualSeriesResolution:
        """Build a non-OK annual-series resolution with its closing trace event."""
        closing = outcome or (
            ResolutionOutcome.ERROR if status is CalculationStatus.PROVIDER_ERROR else ResolutionOutcome.UNAVAILABLE
        )
        return AnnualSeriesResolution(
            status=status,
            reason=reason,
            provider_failure=failure,
            not_available_as_of=not_available_as_of,
            left_out=left_out,
            provider_error_detail=provider_error_detail,
            reason_code=reason_code,
            resolution_trace=trace.append(
                _event(request.field_name.value, ResolutionStage.PROVIDER, closing, reason, now=self._clock())
            ),
        )

    @staticmethod
    @contextmanager
    def cache_reads_suspended() -> Iterator[None]:
        """Resolve from the provider only inside the block, and let each answer replace its cache entry.

        A caller uses it when an entry the cache holds is for the wrong period: the entry is set aside, the provider
        is asked once, and the answer is stored in its place.
        """
        token = _CACHE_READS_SUSPENDED.set(True)
        try:
            yield
        finally:
            _CACHE_READS_SUSPENDED.reset(token)

    @property
    def provider(self) -> FinancialFactsProvider:
        """Return the injected provider for optional sibling capabilities.

        Callers may inspect narrow runtime-checkable capabilities such as
        security identity without changing the financial-fact resolution path.
        """
        return self._provider

    def resolve(
        self,
        request: FinancialFactRequest,
        *,
        override: float | None = None,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Resolve a fact and retain independently evaluated quote-response timing."""
        result = self._resolve(request, override=override, use_cache=use_cache)
        if request.field_name is not FinancialField.CURRENT_PRICE or result.resolved_input is None:
            return result
        evidence = evaluate_quote_freshness(
            result.resolved_input, now=self._clock(), policy=self._quote_freshness_policy
        )
        if evidence.status in ("expired", "unknown_retrieval_time", "future_timestamp"):
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=quote_timing_message(evidence.status),
                resolution_trace=result.resolution_trace,
                quote_freshness=evidence,
                reason_code=ReasonCode.QUOTE_TIMING_UNUSABLE,
            )
        return replace(result, quote_freshness=evidence)

    def _resolve(
        self,
        request: FinancialFactRequest,
        *,
        override: float | None = None,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Resolve a single financial fact and retain the path actually taken."""
        field_name = request.field_name.value

        # 0. Single-observation contract.
        if request.observation_count != 1:
            reason = f"This single-fact resolver requires observation_count=1 (received {request.observation_count})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.VALIDATION,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )

        # 1. Explicit override — no cache, no provider.
        if override is not None:
            return self._resolve_override(request, override)

        trace = _trace_event(
            field_name,
            ResolutionStage.OVERRIDE,
            ResolutionOutcome.NOT_USED,
            "No explicit override was supplied.",
            now=self._clock(),
        )

        # 2. Cache lookup.
        if not use_cache:
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    "Cache use was disabled for this resolution.",
                    now=self._clock(),
                )
            )
        elif self._cache is None:
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    "No resolved-input cache is configured.",
                    now=self._clock(),
                )
            )
        elif _CACHE_READS_SUSPENDED.get():
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    _CACHE_SET_ASIDE,
                    now=self._clock(),
                )
            )
        else:
            key = self._build_cache_key(request)
            entry = self._cache.get(key)
            if entry is None:
                trace = trace.append(
                    _event(
                        field_name,
                        ResolutionStage.CACHE,
                        ResolutionOutcome.MISS,
                        (
                            "Cache returned no usable entry; its get() contract does not "
                            "distinguish absent, stale, or temporally ineligible entries."
                        ),
                        now=self._clock(),
                    )
                )
            else:
                ri = self._try_cache_hit(request, entry.resolved_input, key)
                if ri is not None:
                    return InputResolutionResult(
                        status=CalculationStatus.OK,
                        resolved_input=ri,
                        resolution_trace=trace.append(
                            _event(
                                field_name,
                                ResolutionStage.CACHE,
                                ResolutionOutcome.HIT,
                                "Cache entry passed resolver temporal checks and was accepted.",
                                now=self._clock(),
                            )
                        ),
                    )
                trace = trace.append(
                    _event(
                        field_name,
                        ResolutionStage.CACHE,
                        ResolutionOutcome.REJECTED,
                        "Cache returned an entry that failed resolver temporal eligibility.",
                        now=self._clock(),
                    )
                )

        # 3. Provider fallback.
        return _prepend_trace(self._resolve_provider(request, use_cache), trace)

    def resolve_bvps(
        self,
        request: FinancialFactRequest,
        *,
        override: float | None = None,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Resolve direct BVPS first, then conservatively derive it from SEC-style components.

        The derived path requires parent stockholders' equity, period-end common
        shares outstanding, and either same-period zero preferred-share evidence or
        a same-period preferred equity amount to subtract. The resolver itself never
        interprets missing preferred-share data as zero. Every derived path also
        subtracts the same-period goodwill and other intangible assets.
        """
        if request.field_name is not FinancialField.BVPS:
            reason = f"resolve_bvps requires a BVPS request (received {request.field_name.value})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    request.field_name.value,
                    ResolutionStage.VALIDATION,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )

        direct = self.resolve(request, override=override, use_cache=use_cache)
        if direct.status is not CalculationStatus.INPUT_UNAVAILABLE or override is not None:
            return direct
        if request.basis is not None:
            return direct

        derived = self._derive_bvps_from_components(request, use_cache=use_cache)
        return _prepend_trace(derived, direct.resolution_trace)

    def resolve_three_year_average_eps(  # noqa: PLR0911, PLR0912, PLR0915
        self,
        request: FinancialFactRequest,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Resolve the three-year average EPS.

        The financial selection/composition behavior is unchanged; this method
        additionally retains the cache/provider/derivation path actually taken.
        """
        field_name = FinancialField.EPS.value

        # --- 1. Request validation (before any cache/provider work) ---
        if request.field_name is not FinancialField.EPS:
            reason = f"resolve_three_year_average_eps requires field_name=EPS (received {request.field_name.name})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.VALIDATION,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )
        if request.observation_count != 3:
            reason = (
                f"resolve_three_year_average_eps requires observation_count=3 (received {request.observation_count})."
            )
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.VALIDATION,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )
        if request.basis != "fiscal_year":
            reason = f'resolve_three_year_average_eps requires basis="fiscal_year" (received {request.basis!r}).'
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.VALIDATION,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )

        trace = _trace_event(
            field_name,
            ResolutionStage.OVERRIDE,
            ResolutionOutcome.NOT_USED,
            "No explicit EPS override was supplied.",
            now=self._clock(),
        )

        # --- 2. Derived cache lookup ---
        if not use_cache:
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    "Cache use was disabled for the derived EPS resolution.",
                    now=self._clock(),
                )
            )
        elif self._cache is None:
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    "No resolved-input cache is configured.",
                    now=self._clock(),
                )
            )
        elif _CACHE_READS_SUSPENDED.get():
            trace = trace.append(
                _event(
                    field_name,
                    ResolutionStage.CACHE,
                    ResolutionOutcome.NOT_USED,
                    _CACHE_SET_ASIDE,
                    now=self._clock(),
                )
            )
        else:
            key = self._build_derived_cache_key(request)
            entry = self._cache.get(key)
            if entry is None:
                trace = trace.append(
                    _event(
                        field_name,
                        ResolutionStage.CACHE,
                        ResolutionOutcome.MISS,
                        (
                            "Cache returned no usable derived EPS entry; its get() "
                            "contract does not distinguish absent, stale, or "
                            "temporally ineligible entries."
                        ),
                        now=self._clock(),
                    )
                )
            else:
                ri = self._try_derived_cache_hit(entry.resolved_input, key)
                if ri is not None:
                    return InputResolutionResult(
                        status=CalculationStatus.OK,
                        resolved_input=ri,
                        resolution_trace=trace.append(
                            _event(
                                field_name,
                                ResolutionStage.CACHE,
                                ResolutionOutcome.HIT,
                                "Derived EPS cache entry passed eligibility checks and was accepted.",
                                now=self._clock(),
                            )
                        ),
                    )
                trace = trace.append(
                    _event(
                        field_name,
                        ResolutionStage.CACHE,
                        ResolutionOutcome.REJECTED,
                        "Derived EPS cache entry failed resolver eligibility checks.",
                        now=self._clock(),
                    )
                )

        # --- 3. Provider call (exactly once) ---
        trace = trace.append(
            _event(
                field_name,
                ResolutionStage.PROVIDER,
                ResolutionOutcome.ATTEMPTED,
                "Requested completed fiscal-year EPS observations from the configured provider.",
                now=self._clock(),
            )
        )
        try:
            boundary = effective_as_of(request.as_of, self._clock())
            if isinstance(self._provider, AnnualSeriesProvider):
                answer = self._provider.fetch_annual_series(request, effective_as_of=boundary)
            else:
                answer = AnnualSeriesFacts(self._provider.fetch_facts(request, effective_as_of=boundary))
            facts = answer.facts
        except FactsNotAvailableAsOf as exc:
            reason = str(exc)
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.NOT_AVAILABLE_AS_OF,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )
        except UnprovenCommonShareError as exc:
            reason = str(exc)
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.INCOMPATIBLE_SCOPE,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )
        except FinancialProviderError as exc:
            reason = f"Provider error: {exc}"
            return InputResolutionResult(
                status=CalculationStatus.PROVIDER_ERROR,
                reason=reason,
                provider_failure=failure_record(exc),
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.ERROR,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        trace = trace.append(
            _event(
                field_name,
                ResolutionStage.PROVIDER,
                ResolutionOutcome.SUCCESS,
                f"Provider returned {len(facts)} fiscal-year EPS candidate(s).",
                now=self._clock(),
            )
        )

        # --- 4. Validate every candidate ---
        for fact in facts:
            err = self._validate_candidate(fact, request)
            if err is not None:
                return InputResolutionResult(
                    status=CalculationStatus.PROVIDER_ERROR,
                    reason=err,
                    provider_failure=_rejected_answer(request),
                    resolution_trace=trace.append(
                        _event(
                            field_name,
                            ResolutionStage.PROVIDER,
                            ResolutionOutcome.REJECTED,
                            f"Rejected provider candidate before composition: {err}",
                            now=self._clock(),
                        )
                    ),
                )

        # --- 5. Temporal eligibility (capture one clock value) ---
        resolver_now = self._clock()
        eligible: list[ProviderFact] = []
        for fact in facts:
            if self._is_temporally_eligible(fact, request, resolver_now):
                eligible.append(fact)

        trace = trace.append(
            _event(
                field_name,
                ResolutionStage.DERIVATION,
                ResolutionOutcome.ATTEMPTED,
                "Selecting three compatible, temporally eligible fiscal-year EPS observations.",
                now=self._clock(),
            )
        )

        # --- 6. Selection ---
        by_period_end: dict[datetime, list[ProviderFact]] = {}
        for fact in eligible:
            assert fact.observation_period_end is not None
            by_period_end.setdefault(fact.observation_period_end, []).append(fact)

        sorted_ends = sorted(by_period_end.keys(), reverse=True)

        if len(sorted_ends) < 3:
            left_out: list[LeftOutObservation] = []
            for why, message, dropped in (
                (LeftOutReason.EARLIER_BASIS, EARLIER_BASIS_MESSAGE, answer.earlier_basis),
                (LeftOutReason.CONFLICTING_VERSIONS, CONFLICTING_VERSIONS_MESSAGE, answer.conflicting),
            ):
                records, rejected_dropped = _reported_left_out(request, dropped, resolver_now, why, message)
                if rejected_dropped is not None:
                    return InputResolutionResult(
                        status=CalculationStatus.PROVIDER_ERROR,
                        reason=rejected_dropped,
                        provider_failure=_rejected_answer(request),
                        resolution_trace=trace.append(
                            _event(
                                field_name,
                                ResolutionStage.PROVIDER,
                                ResolutionOutcome.REJECTED,
                                f"Rejected provider candidate before composition: {rejected_dropped}",
                                now=self._clock(),
                            )
                        ),
                    )
                left_out.extend(records)
            left_out.sort(key=lambda item: item.observation_period_end or resolver_now)
            reason = (
                "The average needs earnings per share for three fiscal years, and the company's filings give "
                f"{('none', 'only one', 'only two')[len(sorted_ends)]} that can be used."
            ) + _left_out_message(left_out)
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                left_out=tuple(left_out),
                reason_code=_left_out_code(left_out),
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.DERIVATION,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        selected_ends = sorted_ends[:3]

        for end in selected_ends:
            if len(by_period_end[end]) > 1:
                reason = (
                    f"{len(by_period_end[end])} reported values share the period ending {end.isoformat()}, "
                    "so none of them is used."
                )
                return InputResolutionResult(
                    status=CalculationStatus.INPUT_UNAVAILABLE,
                    reason=reason,
                    reason_code=ReasonCode.AMBIGUOUS_FACT,
                    resolution_trace=trace.append(
                        _event(
                            field_name,
                            ResolutionStage.DERIVATION,
                            ResolutionOutcome.ERROR,
                            reason,
                            now=self._clock(),
                        )
                    ),
                )

        selected_facts = [by_period_end[end][0] for end in selected_ends]

        # --- 6b. The three years are consecutive, by their reported dates ---
        gap_reason = _consecutive_years_reason(selected_facts)
        if gap_reason is not None:
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=gap_reason,
                reason_code=ReasonCode.MISSING_FACT,
                resolution_trace=_derivation_error_trace(trace, field_name, gap_reason, now=resolver_now),
            )

        # --- 7. Selected-series compatibility ---
        common_units = selected_facts[0].units
        common_currency = selected_facts[0].currency
        compatibility_failure = _earnings_compatibility_failure(selected_facts)
        if compatibility_failure is not None:
            compatibility_code, compatibility_reason = compatibility_failure
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=compatibility_reason,
                reason_code=compatibility_code,
                resolution_trace=_derivation_error_trace(trace, field_name, compatibility_reason, now=resolver_now),
            )

        # --- 8. Composition ---
        def _end_key(f: ProviderFact) -> datetime:
            assert f.observation_period_end is not None
            return f.observation_period_end

        selected_facts_sorted = sorted(selected_facts, key=_end_key)

        resolved_at = resolver_now
        components: list[ResolvedInput] = []
        for fact in selected_facts_sorted:
            comp = ResolvedInput(
                field_name="eps",
                value=fact.value,
                source_kind=SourceKind.PROVIDER,
                resolved_at=resolved_at,
                basis=fact.basis,
                units=fact.units.value,
                currency=fact.currency,
                provider_id=fact.provider_id,
                provider_field=fact.provider_field,
                observation_period_start=fact.observation_period_start,
                observation_period_end=fact.observation_period_end,
                observed_at=fact.observed_at,
                available_at=fact.available_at,
                as_of=request.as_of,
                retrieved_at=fact.retrieved_at,
                notes=fact.notes,
                fiscal_year=fact.fiscal_year,
                period_kind=fact.period_kind,
                accounting_scope=fact.accounting_scope,
                capital_expenditure_sign=fact.capital_expenditure_sign,
                provider_fact_id=fact.provider_fact_id,
            )
            components.append(comp)

        values = [f.value for f in selected_facts_sorted]
        mean_value = sum(values) / 3.0

        oldest = components[0]
        newest = components[-1]
        available_ats = [c.available_at for c in components if c.available_at is not None]
        derived_available_at = max(available_ats) if len(available_ats) == len(components) else None
        retrieved_ats = [c.retrieved_at for c in components if c.retrieved_at is not None]
        derived_retrieved_at = max(retrieved_ats) if retrieved_ats else resolver_now

        lineage = ComponentLineage(
            transformation="arithmetic_mean",
            components=tuple(components),
        )

        derived_ri = ResolvedInput(
            field_name="eps",
            value=mean_value,
            source_kind=SourceKind.DERIVED,
            resolved_at=resolved_at,
            basis="three_year_average",
            units=common_units.value,
            currency=common_currency,
            provider_id=request.provider_id,
            observation_period_start=oldest.observation_period_start,
            observation_period_end=newest.observation_period_end,
            observed_at=None,
            available_at=derived_available_at,
            as_of=request.as_of,
            retrieved_at=derived_retrieved_at,
            lineage=lineage,
            notes=(
                "Annual EPS compatibility established for provider concept, earnings-per-share basis, "
                "currency, units, fiscal periods, and exposed share-class/split metadata.",
                "Duplicate-period restatements are rejected unless the provider adapter has already selected one fact.",
            ),
        )

        # --- 9. Cache the DERIVED result ---
        if use_cache and self._cache is not None:
            key = self._build_derived_cache_key(request)
            self._cache.put(key, derived_ri)

        return InputResolutionResult(
            status=CalculationStatus.OK,
            resolved_input=derived_ri,
            resolution_trace=trace.append(
                _event(
                    field_name,
                    ResolutionStage.DERIVATION,
                    ResolutionOutcome.SUCCESS,
                    "Derived three-year-average EPS from three compatible fiscal-year observations.",
                    now=self._clock(),
                )
            ),
        )

    def _bvps_after_preference_capital(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        equity_result: InputResolutionResult,
        capital_result: InputResolutionResult,
        shares_result: InputResolutionResult,
        trace: ResolutionTrace,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Derive BVPS from reconciled IFRS evidence: owners' equity less preference capital and intangible assets."""
        equity = equity_result.resolved_input
        capital = capital_result.resolved_input
        shares = shares_result.resolved_input
        assert equity is not None
        assert capital is not None
        assert shares is not None
        failure = _bvps_capital_alignment_failure(equity, capital, shares)
        if failure is not None:
            return _bvps_unavailable(*failure, trace, now=self._clock())
        return self._bvps_less_intangibles(
            request,
            equity,
            capital,
            shares,
            trace,
            deducted=capital.value,
            transformation="(owners_equity - preference_capital - intangible_assets) / ordinary_shares_outstanding",
            notes=(
                "measurement_basis=tangible ordinary equity per period-end ordinary share",
                "preference share capital and other equity instruments deducted from owners' equity; "
                "the filing's class and component amounts reconcile exactly",
            ),
            use_cache=use_cache,
        )

    def _derive_bvps_from_components(  # noqa: PLR0911
        self,
        request: FinancialFactRequest,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        now = self._clock()
        trace = _trace_event(
            FinancialField.BVPS.value,
            ResolutionStage.DERIVATION,
            ResolutionOutcome.ATTEMPTED,
            "Direct BVPS was unavailable; attempting conservative component derivation.",
            now=now,
        )

        equity_result = self.resolve(
            _bvps_component_request(request, FinancialField.STOCKHOLDERS_EQUITY),
            use_cache=use_cache,
        )
        trace = trace.extend(equity_result.resolution_trace)
        if equity_result.status is not CalculationStatus.OK:
            return _bvps_component_failure("stockholders_equity", equity_result, trace, now=now)
        equity = equity_result.resolved_input
        assert equity is not None

        capital_result = self.resolve(
            _bvps_component_request(request, FinancialField.PREFERENCE_CAPITAL),
            use_cache=use_cache,
        )
        trace = trace.extend(capital_result.resolution_trace)
        if capital_result.status is CalculationStatus.OK:
            ordinary_result = self.resolve(
                _bvps_component_request(request, FinancialField.ORDINARY_SHARES_OUTSTANDING),
                use_cache=use_cache,
            )
            trace = trace.extend(ordinary_result.resolution_trace)
            if ordinary_result.status is not CalculationStatus.OK:
                return _bvps_component_failure("ordinary_shares_outstanding", ordinary_result, trace, now=now)
            return self._bvps_after_preference_capital(
                request, equity_result, capital_result, ordinary_result, trace, use_cache=use_cache
            )
        if capital_result.reason_code not in _ABSENT_ANSWER_CODES:
            return _bvps_component_failure("preference_capital", capital_result, trace, now=now)

        shares_result = self.resolve(
            _bvps_component_request(request, FinancialField.COMMON_SHARES_OUTSTANDING),
            use_cache=use_cache,
        )
        trace = trace.extend(shares_result.resolution_trace)
        if _lacks_year_end_count(shares_result, equity):
            # The filing states no count at the year-end: the cover page of the same report gives one a few weeks later.
            cover_result = self.resolve(
                replace(
                    _bvps_component_request(request, FinancialField.COMMON_SHARES_OUTSTANDING), basis=COVER_PAGE_BASIS
                ),
                use_cache=use_cache,
            )
            trace = trace.extend(cover_result.resolution_trace)
            if cover_result.status is CalculationStatus.OK or cover_result.reason_code not in _ABSENT_ANSWER_CODES:
                shares_result = cover_result
        if shares_result.status is not CalculationStatus.OK:
            return _bvps_component_failure("common_shares_outstanding", shares_result, trace, now=now)
        shares = shares_result.resolved_input
        assert shares is not None

        return self._bvps_after_preferred_shares(request, equity_result, shares_result, trace, use_cache=use_cache)

    def _bvps_after_preferred_shares(  # noqa: PLR0911
        self,
        request: FinancialFactRequest,
        equity_result: InputResolutionResult,
        shares_result: InputResolutionResult,
        trace: ResolutionTrace,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Derive BVPS from equity and common shares according to what is known about preferred shares.

        With zero preferred shares, equity is common equity. With preferred shares, or no count of them, the preferred
        equity amount is subtracted where the provider can establish it.
        """
        now = self._clock()
        equity = equity_result.resolved_input
        shares = shares_result.resolved_input
        assert equity is not None
        assert shares is not None

        preferred_result = self.resolve(
            _bvps_component_request(request, FinancialField.PREFERRED_SHARES_OUTSTANDING),
            use_cache=use_cache,
        )
        preferred = preferred_result.resolved_input
        counted_trace = trace.extend(preferred_result.resolution_trace)
        count_missing = (
            preferred_result.status is CalculationStatus.INPUT_UNAVAILABLE
            and preferred_result.reason_code in _ABSENT_ANSWER_CODES
        )
        if not count_missing:
            if preferred_result.status is not CalculationStatus.OK:
                return _bvps_component_failure("preferred_shares_outstanding", preferred_result, counted_trace, now=now)
            assert preferred is not None
            alignment_failure = _bvps_component_alignment_failure(equity, preferred, shares)
            if alignment_failure is not None:
                return _bvps_unavailable(*alignment_failure, counted_trace, now=now)
            if preferred.value == 0:
                return self._bvps_after_zero_preferred(
                    request, equity, preferred, shares, counted_trace, use_cache=use_cache
                )

        amount_result = self.resolve(
            _bvps_component_request(request, FinancialField.PREFERRED_EQUITY),
            use_cache=use_cache,
        )
        amount_absent = (
            amount_result.status is CalculationStatus.INPUT_UNAVAILABLE
            and amount_result.reason_code in _ABSENT_ANSWER_CODES
        )
        if count_missing and amount_absent:
            # Nothing shows that the company has preferred shares: the missing count is the finding.
            return _bvps_component_failure("preferred_shares_outstanding", preferred_result, counted_trace, now=now)
        amount_trace = counted_trace.extend(amount_result.resolution_trace)
        if amount_absent or amount_result.reason_code is ReasonCode.INCOMPATIBLE_SCOPE:
            return _bvps_unavailable(
                ReasonCode.INCOMPATIBLE_SCOPE, UNESTABLISHED_PREFERRED_AMOUNT_MESSAGE, amount_trace, now=now
            )
        if amount_result.status is not CalculationStatus.OK:
            return _bvps_component_failure("preferred_equity", amount_result, amount_trace, now=now)
        return self._bvps_after_preferred_equity(
            request, equity_result, amount_result, shares_result, amount_trace, use_cache=use_cache
        )

    def _bvps_after_zero_preferred(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        equity: ResolvedInput,
        preferred: ResolvedInput,
        shares: ResolvedInput,
        trace: ResolutionTrace,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Derive BVPS from stockholders' equity less intangible assets, the preferred share count being zero."""
        return self._bvps_less_intangibles(
            request,
            equity,
            preferred,
            shares,
            trace,
            deducted=0.0,
            transformation=(
                "(stockholders_equity - intangible_assets) / common_shares_outstanding; "
                "zero preferred-share evidence guard"
            ),
            notes=(
                "measurement_basis=tangible common equity per period-end common share",
                "stockholders_equity accepted as common equity only because same-period "
                "preferred-share evidence resolved to zero",
            ),
            use_cache=use_cache,
        )

    def _bvps_after_preferred_equity(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        equity_result: InputResolutionResult,
        amount_result: InputResolutionResult,
        shares_result: InputResolutionResult,
        trace: ResolutionTrace,
        *,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Derive BVPS from stockholders' equity less preferred equity and intangible assets."""
        equity = equity_result.resolved_input
        amount = amount_result.resolved_input
        shares = shares_result.resolved_input
        assert equity is not None
        assert amount is not None
        assert shares is not None

        alignment_failure = _bvps_preferred_equity_alignment_failure(equity, amount, shares)
        if alignment_failure is not None:
            return _bvps_unavailable(*alignment_failure, trace, now=self._clock())
        return self._bvps_less_intangibles(
            request,
            equity,
            amount,
            shares,
            trace,
            deducted=amount.value,
            transformation="(stockholders_equity - preferred_equity - intangible_assets) / common_shares_outstanding",
            notes=(
                "measurement_basis=tangible common equity per period-end common share",
                "preferred equity deducted from stockholders' equity, with the unpaid cumulative preferred dividends "
                "that the filing states for the whole company",
            ),
            use_cache=use_cache,
        )

    def _bvps_less_intangibles(  # noqa: PLR0913
        self,
        request: FinancialFactRequest,
        equity: ResolvedInput,
        preferred: ResolvedInput,
        shares: ResolvedInput,
        trace: ResolutionTrace,
        *,
        deducted: float,
        transformation: str,
        notes: tuple[str, ...],
        use_cache: bool,
    ) -> InputResolutionResult:
        """Subtract goodwill and other intangible assets and divide by the share count: the end of every BVPS path.

        ``preferred`` is the evidence about preferred shares and ``deducted`` the amount it takes from equity. The
        three components already fit together. Missing intangible assets are never read as zero here: the provider
        answers zero, with its evidence, when the filing states none.
        """
        now = self._clock()
        intangible_result = self.resolve(
            _bvps_component_request(request, FinancialField.INTANGIBLE_ASSETS), use_cache=use_cache
        )
        trace = trace.extend(intangible_result.resolution_trace)
        if intangible_result.status is not CalculationStatus.OK:
            return _bvps_component_failure("intangible_assets", intangible_result, trace, now=now)
        intangibles = intangible_result.resolved_input
        assert intangibles is not None
        failure = _bvps_intangibles_alignment_failure(equity, intangibles)
        if failure is not None:
            return _bvps_unavailable(*failure, trace, now=now)

        value = (equity.value - deducted - intangibles.value) / shares.value
        if not math.isfinite(value):
            reason = "BVPS derivation produced a non-finite value."
            return InputResolutionResult(
                status=CalculationStatus.PROVIDER_ERROR,
                reason=reason,
                provider_failure=_rejected_answer(request),
                resolution_trace=_derivation_outcome_trace(
                    trace, FinancialField.BVPS.value, ResolutionOutcome.ERROR, reason, now=now
                ),
            )

        components = (equity, preferred, intangibles, shares)
        available_ats = [component.available_at for component in components if component.available_at is not None]
        retrieved_ats = [component.retrieved_at for component in components if component.retrieved_at is not None]
        derived = ResolvedInput(
            field_name=FinancialField.BVPS.value,
            value=value,
            source_kind=SourceKind.DERIVED,
            resolved_at=now,
            basis=request.basis,
            units=FinancialUnit.CURRENCY_PER_SHARE.value,
            currency=equity.currency,
            provider_id=request.provider_id,
            observation_period_end=equity.observation_period_end,
            available_at=max(available_ats) if len(available_ats) == len(components) else None,
            as_of=request.as_of,
            retrieved_at=max(retrieved_ats) if retrieved_ats else None,
            lineage=ComponentLineage(transformation=transformation, components=components),
            notes=(
                *notes,
                *_cover_count_notes(shares),
                "goodwill and other intangible assets deducted in full; related deferred taxes are not added back",
                "no independent split normalization applied; source filing share/EPS "
                "restatement semantics are retained",
            ),
        )
        if use_cache and self._cache is not None:
            self._cache.put(self._build_cache_key(request), derived)
        return InputResolutionResult(
            status=CalculationStatus.OK,
            resolved_input=derived,
            resolution_trace=_derivation_outcome_trace(
                trace,
                FinancialField.BVPS.value,
                ResolutionOutcome.SUCCESS,
                "Derived tangible book value per share from compatible same-period components.",
                now=now,
            ),
        )

    def _build_derived_cache_key(self, request: FinancialFactRequest) -> ResolvedInputCacheKey:
        """Build the cache key for a derived three-year-average EPS result."""
        return ResolvedInputCacheKey(
            subject_kind=request.subject_kind,
            subject_id=request.subject_id,
            field_name="eps",
            basis="three_year_average",
            provider_id=request.provider_id,
            analysis_as_of=request.as_of,
            schema_version=self._schema_version,
        )

    def _try_derived_cache_hit(
        self,
        stored: ResolvedInput,
        key: ResolvedInputCacheKey,
    ) -> ResolvedInput | None:
        """Relabel a cached DERIVED entry as a CACHE-sourced ResolvedInput.

        Returns None if the entry is not a valid DERIVED source or is temporally unusable.
        """
        if stored.source_kind is not SourceKind.DERIVED:
            return None
        if financial_quality_error(stored, input_id=str(key), now=self._clock(), as_of=key.analysis_as_of):
            return None

        return ResolvedInput(
            field_name=stored.field_name,
            value=stored.value,
            source_kind=SourceKind.CACHE,
            resolved_at=self._clock(),
            origin_source_kind=SourceKind.DERIVED,
            basis=stored.basis,
            units=stored.units,
            currency=stored.currency,
            provider_id=stored.provider_id,
            provider_field=stored.provider_field,
            observation_period_start=stored.observation_period_start,
            observation_period_end=stored.observation_period_end,
            observed_at=stored.observed_at,
            available_at=stored.available_at,
            as_of=key.analysis_as_of,
            retrieved_at=stored.retrieved_at,
            cache_schema_version=key.schema_version,
            lineage=stored.lineage,
            notes=stored.notes,
            fiscal_year=stored.fiscal_year,
            period_kind=stored.period_kind,
            accounting_scope=stored.accounting_scope,
            capital_expenditure_sign=stored.capital_expenditure_sign,
            provider_fact_id=stored.provider_fact_id,
        )

    @staticmethod
    def _validate_candidate(  # noqa: PLR0911
        fact: ProviderFact, request: FinancialFactRequest
    ) -> str | None:
        """Validate a single provider fact candidate. Returns error string or None."""
        if fact.subject_kind is not request.subject_kind:
            return f"Provider fact subject_kind ({fact.subject_kind}) does not match request ({request.subject_kind})."
        if fact.subject_id != request.subject_id:
            return f"Provider fact subject_id ({fact.subject_id!r}) does not match request ({request.subject_id!r})."
        if fact.field_name is not FinancialField.EPS:
            return f"Provider fact field_name ({fact.field_name.name}) is not EPS."
        if fact.provider_id != request.provider_id:
            return f"Provider fact provider_id ({fact.provider_id!r}) does not match request ({request.provider_id!r})."
        if fact.basis != "fiscal_year":
            return f"Provider fact basis ({fact.basis!r}) is not 'fiscal_year'."
        if fact.observation_period_start is None:
            return "Provider fact is missing observation_period_start."
        if fact.observation_period_end is None:
            return "Provider fact is missing observation_period_end."
        return None

    @staticmethod
    def _is_temporally_eligible(  # noqa: PLR0911
        fact: ProviderFact,
        request: FinancialFactRequest,
        resolver_now: datetime,
    ) -> bool:
        """Check temporal eligibility of a single candidate."""
        period_end = fact.observation_period_end
        assert period_end is not None  # guaranteed by prior validation
        if financial_quality_error(
            fact, input_id=f"{request.subject_id}:{request.field_name.value}", now=resolver_now, as_of=request.as_of
        ):
            return False

        if request.as_of is not None:
            # Historical: period_end <= as_of, available_at present and <= as_of
            if period_end > request.as_of:
                return False
            if fact.available_at is None:
                return False
            return not fact.available_at > request.as_of
        else:
            # Current: period_end <= resolver_now, available_at is None or <= resolver_now
            if period_end > resolver_now:
                return False
            return fact.available_at is None or fact.available_at <= resolver_now

    def _resolve_override(
        self,
        request: FinancialFactRequest,
        override: float,
    ) -> InputResolutionResult:
        """Validate and construct an OVERRIDE resolution."""
        field_name = request.field_name.value
        if not math.isfinite(override):
            reason = f"Override value must be finite (received {override!r})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.OVERRIDE,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )

        if request.field_name is FinancialField.CURRENT_PRICE and override <= 0:
            reason = f"current_price override must be strictly positive (received {override})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.OVERRIDE,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )
        if request.field_name is FinancialField.CURRENT_AAA_YIELD and override <= 0:
            reason = f"current_aaa_yield override must be strictly positive (received {override})."
            return InputResolutionResult(
                status=CalculationStatus.INVALID_INPUT,
                reason=reason,
                resolution_trace=_trace_event(
                    field_name,
                    ResolutionStage.OVERRIDE,
                    ResolutionOutcome.INVALID,
                    reason,
                    now=self._clock(),
                ),
            )

        resolved_at = self._clock()
        ri = ResolvedInput(
            field_name=field_name,
            value=override,
            source_kind=SourceKind.OVERRIDE,
            resolved_at=resolved_at,
            basis=request.basis,
            units=_field_unit(request.field_name).value,
            as_of=request.as_of,
        )
        return InputResolutionResult(
            status=CalculationStatus.OK,
            resolved_input=ri,
            resolution_trace=_trace_event(
                field_name,
                ResolutionStage.OVERRIDE,
                ResolutionOutcome.SUCCESS,
                "Explicit override was accepted; cache and provider were bypassed.",
                now=self._clock(),
            ),
        )

    def _build_cache_key(self, request: FinancialFactRequest) -> ResolvedInputCacheKey:
        """Construct the cache key from the request and configured schema version."""
        return ResolvedInputCacheKey(
            subject_kind=request.subject_kind,
            subject_id=request.subject_id,
            field_name=request.field_name.value,
            basis=(
                "latest_provider_quote"
                if request.field_name is FinancialField.CURRENT_PRICE
                and request.as_of is None
                and request.basis is None
                else request.basis
            ),
            provider_id=request.provider_id,
            analysis_as_of=request.as_of,
            schema_version=self._schema_version,
        )

    def _try_cache_hit(
        self,
        request: FinancialFactRequest,
        stored: ResolvedInput,
        key: ResolvedInputCacheKey,
    ) -> ResolvedInput | None:
        """Relabel a valid cached entry as a new CACHE-sourced ``ResolvedInput``.

        Returns ``None`` if the entry is temporally unusable for the request.
        """
        if financial_quality_error(stored, input_id=str(key), now=self._clock(), as_of=request.as_of):
            return None
        if _is_earlier_book_value_measure(stored):
            return None
        if request.field_name is FinancialField.CURRENT_PRICE and request.as_of is None:
            timing = evaluate_quote_freshness(stored, now=self._clock(), policy=self._quote_freshness_policy)
            if (
                timing.status != "recent_retrieval"
                or self._quote_freshness_policy.max_retrieval_age.total_seconds() == 0
            ):
                return None

        return ResolvedInput(
            field_name=stored.field_name,
            value=stored.value,
            source_kind=SourceKind.CACHE,
            resolved_at=self._clock(),
            origin_source_kind=stored.source_kind,
            basis=stored.basis,
            units=stored.units,
            currency=stored.currency,
            provider_id=stored.provider_id,
            provider_field=stored.provider_field,
            observation_period_start=stored.observation_period_start,
            observation_period_end=stored.observation_period_end,
            observed_at=stored.observed_at,
            available_at=stored.available_at,
            as_of=request.as_of,
            retrieved_at=stored.retrieved_at,
            cache_schema_version=key.schema_version,
            lineage=stored.lineage,
            notes=stored.notes,
            fiscal_year=stored.fiscal_year,
            period_kind=stored.period_kind,
            accounting_scope=stored.accounting_scope,
            capital_expenditure_sign=stored.capital_expenditure_sign,
            provider_fact_id=stored.provider_fact_id,
        )

    def _resolve_provider(  # noqa: PLR0911
        self,
        request: FinancialFactRequest,
        use_cache: bool,
    ) -> InputResolutionResult:
        """Call the provider, validate the response, and optionally cache it."""
        field_name = request.field_name.value
        trace = _trace_event(
            field_name,
            ResolutionStage.PROVIDER,
            ResolutionOutcome.ATTEMPTED,
            f"Requested {field_name} from provider {request.provider_id!r}.",
            now=self._clock(),
        )
        try:
            facts = self._provider.fetch_facts(request, effective_as_of=effective_as_of(request.as_of, self._clock()))
        except FactsNotAvailableAsOf as exc:
            reason = str(exc)
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.NOT_AVAILABLE_AS_OF,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )
        except (
            UnprovenCommonShareError,
            UnestablishedPreferredAmountError,
            UnestablishedIntangibleAmountError,
        ) as exc:
            reason = str(exc)
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.INCOMPATIBLE_SCOPE,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )
        except UnsupportedMappingError:
            reason = (
                f"This application does not yet read {FINANCIAL_FIELD_LABELS[request.field_name]} from IFRS filings."
            )
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.UNSUPPORTED_MAPPING,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )
        except FinancialProviderError as exc:
            reason = f"Provider error: {exc}"
            return InputResolutionResult(
                status=CalculationStatus.PROVIDER_ERROR,
                reason=reason,
                provider_failure=failure_record(exc),
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.ERROR,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        if len(facts) == 0:
            label = FINANCIAL_FIELD_LABELS[request.field_name]
            reason = f"{provider_display_name(request.provider_id)} gave no {label} for this company."
            return InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason=reason,
                reason_code=ReasonCode.MISSING_FACT,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.UNAVAILABLE,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        if len(facts) > 1:
            reason = f"Provider returned {len(facts)} facts for a single-observation request; expected exactly 1."
            return InputResolutionResult(
                status=CalculationStatus.PROVIDER_ERROR,
                reason=reason,
                provider_failure=_rejected_answer(request),
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        ResolutionOutcome.ERROR,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        fact = facts[0]

        validation = _validate_provider_response(request, fact, self._clock())
        if validation is not None:
            status, reason = validation
            outcome = (
                ResolutionOutcome.UNAVAILABLE
                if status is CalculationStatus.INPUT_UNAVAILABLE
                else ResolutionOutcome.REJECTED
            )
            return InputResolutionResult(
                status=status,
                reason=reason,
                provider_failure=_rejected_answer(request) if status is CalculationStatus.PROVIDER_ERROR else None,
                reason_code=ReasonCode.NOT_AVAILABLE_AS_OF if status is CalculationStatus.INPUT_UNAVAILABLE else None,
                resolution_trace=trace.append(
                    _event(
                        field_name,
                        ResolutionStage.PROVIDER,
                        outcome,
                        reason,
                        now=self._clock(),
                    )
                ),
            )

        ri = _resolved_from_fact(
            fact,
            basis=(
                "latest_provider_quote"
                if request.field_name is FinancialField.CURRENT_PRICE
                and request.as_of is None
                and request.basis is None
                else fact.basis
            ),
            as_of=request.as_of,
            resolved_at=self._clock(),
        )

        if request.field_name is FinancialField.CURRENT_PRICE:
            timing = evaluate_quote_freshness(ri, now=self._clock(), policy=self._quote_freshness_policy)
            if timing.status in ("expired", "unknown_retrieval_time", "future_timestamp"):
                return InputResolutionResult(
                    status=CalculationStatus.INPUT_UNAVAILABLE,
                    reason=quote_timing_message(timing.status),
                    quote_freshness=timing,
                    reason_code=ReasonCode.QUOTE_TIMING_UNUSABLE,
                    resolution_trace=trace.append(
                        _event(
                            field_name,
                            ResolutionStage.VALIDATION,
                            ResolutionOutcome.REJECTED,
                            quote_timing_message(timing.status),
                            now=self._clock(),
                        )
                    ),
                )
        if use_cache and self._cache is not None:
            key = self._build_cache_key(request)
            self._cache.put(key, ri)

        return InputResolutionResult(
            status=CalculationStatus.OK,
            resolved_input=ri,
            resolution_trace=trace.append(
                _event(
                    field_name,
                    ResolutionStage.PROVIDER,
                    ResolutionOutcome.SUCCESS,
                    "Provider fact passed resolver validation and was accepted.",
                    now=self._clock(),
                )
            ),
        )


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def _resolved_from_fact(
    fact: ProviderFact, *, basis: str | None, as_of: datetime | None, resolved_at: datetime
) -> ResolvedInput:
    """Build the resolved input of a provider fact that passed validation, with its provenance and lineage."""
    return ResolvedInput(
        field_name=fact.field_name.value,
        value=fact.value,
        source_kind=SourceKind.DERIVED if fact.source_facts else SourceKind.PROVIDER,
        resolved_at=resolved_at,
        basis=basis,
        units=fact.units.value,
        currency=fact.currency,
        provider_id=fact.provider_id,
        provider_field=fact.provider_field,
        observation_period_start=fact.observation_period_start,
        observation_period_end=fact.observation_period_end,
        observed_at=fact.observed_at,
        available_at=fact.available_at,
        as_of=as_of,
        retrieved_at=fact.retrieved_at,
        notes=fact.notes,
        fiscal_year=fact.fiscal_year,
        period_kind=fact.period_kind,
        accounting_scope=fact.accounting_scope,
        capital_expenditure_sign=fact.capital_expenditure_sign,
        provider_fact_id=fact.provider_fact_id,
        lineage=_provider_lineage(fact, resolved_at=resolved_at, as_of=as_of),
    )


def _reported_left_out(  # noqa: PLR0913, PLR0917
    request: FinancialFactRequest,
    facts: tuple[ProviderFact, ...],
    resolved_at: datetime,
    why: LeftOutReason,
    message: str,
) -> tuple[list[LeftOutObservation], str | None]:
    """Return the left-out record of each fact the provider reported as left out, or why its answer is rejected.

    A fact that would be left out for another reason is not recorded here.
    """
    left_out: list[LeftOutObservation] = []
    for fact in facts:
        rejected = _annual_fact_error(fact)
        validation = _validate_provider_response(request, fact, resolved_at)
        if rejected is None and validation is not None and validation[0] is CalculationStatus.PROVIDER_ERROR:
            rejected = validation[1]
        if rejected is not None:
            return [], rejected
        if validation is None:
            left_out.append(
                LeftOutObservation(
                    observation_period_end=fact.observation_period_end,
                    why=why,
                    reason=message,
                )
            )
    return left_out, None


def _resolved_message(resolved: int, ineligible: int, earlier_basis: int, conflicting: int) -> str:
    """Return the closing trace message of an annual series: what resolved and what was left out, and why."""
    clauses = []
    if ineligible or not (earlier_basis or conflicting):
        clauses.append(f"{ineligible} left out as ineligible")
    if earlier_basis:
        clauses.append(f"{earlier_basis} left out as reported only on an earlier basis")
    if conflicting:
        clauses.append(f"{conflicting} left out as having different values in filings filed together")
    return f"{resolved} fiscal-year observation(s) resolved; {'; '.join(clauses)}."


def _annual_fact_error(fact: ProviderFact) -> str | None:
    """Return why a fact is not a completed annual period, which no answer to a fiscal-year request may hold."""
    if fact.period_kind is not PeriodKind.COMPLETED_ANNUAL:
        kind = "no" if fact.period_kind is None else fact.period_kind.value
        return f"Provider fact has {kind} period kind, not a completed annual one."
    if fact.observation_period_start is None or fact.observation_period_end is None:
        return "Provider fact is missing its observation period."
    return None


def _annual_order(fact: ProviderFact) -> tuple[datetime, datetime]:
    """Order observations by period end, then by when each version became available."""
    assert fact.observation_period_end is not None  # checked before any fact is kept
    return fact.observation_period_end, fact.available_at or fact.observation_period_end


def _event(
    field_name: str,
    stage: ResolutionStage,
    outcome: ResolutionOutcome,
    message: str,
    *,
    now: datetime,
) -> ResolutionEvent:
    """Construct one resolver trace event.

    ``now`` must be the resolver's own injected ``executed_at``-fed clock
    value, never a point-in-time boundary — it timestamps a quality event,
    not a truncation decision.
    """
    if outcome in (ResolutionOutcome.REJECTED, ResolutionOutcome.INVALID, ResolutionOutcome.UNAVAILABLE):
        publish_quality(
            (
                QualityDecision(
                    f"financial.{stage.value}",
                    QualityOutcome.FAIL,
                    message,
                    QualityContext(field_name, now),
                ),
            )
        )
    return ResolutionEvent(
        field_name=field_name,
        stage=stage,
        outcome=outcome,
        message=message,
    )


def _trace_event(
    field_name: str,
    stage: ResolutionStage,
    outcome: ResolutionOutcome,
    message: str,
    *,
    now: datetime,
) -> ResolutionTrace:
    """Construct a one-event resolver trace."""
    return ResolutionTrace(events=(_event(field_name, stage, outcome, message, now=now),))


def _prepend_trace(
    result: InputResolutionResult,
    prefix: ResolutionTrace,
) -> InputResolutionResult:
    """Return a result with earlier trace events prepended in execution order."""
    if not prefix:
        return result
    return replace(result, resolution_trace=prefix.extend(result.resolution_trace))


def _derivation_outcome_trace(
    trace: ResolutionTrace,
    field_name: str,
    outcome: ResolutionOutcome,
    message: str,
    *,
    now: datetime,
) -> ResolutionTrace:
    """Append one derivation outcome event."""
    return trace.append(
        _event(
            field_name,
            ResolutionStage.DERIVATION,
            outcome,
            message,
            now=now,
        )
    )


def _derivation_error_trace(
    trace: ResolutionTrace,
    field_name: str,
    message: str,
    *,
    now: datetime,
) -> ResolutionTrace:
    """Append one derivation error event."""
    return _derivation_outcome_trace(
        trace,
        field_name,
        ResolutionOutcome.ERROR,
        message,
        now=now,
    )


def _field_unit(field_name: FinancialField) -> FinancialUnit:
    """Map a semantic field to its required unit."""
    if field_name is FinancialField.CURRENT_AAA_YIELD:
        return FinancialUnit.PERCENTAGE_POINTS
    if (
        field_name
        in (
            FinancialField.STOCKHOLDERS_EQUITY,
            FinancialField.PREFERENCE_CAPITAL,
            FinancialField.OPERATING_CASH_FLOW,
            FinancialField.CAPITAL_EXPENDITURES,
        )
        or field_name in INSTANT_SERIES_FIELDS
        or field_name in ANNUAL_PERIOD_FIELDS
    ):
        return FinancialUnit.CURRENCY
    if field_name in (
        FinancialField.COMMON_SHARES_OUTSTANDING,
        FinancialField.PREFERRED_SHARES_OUTSTANDING,
        FinancialField.ORDINARY_SHARES_OUTSTANDING,
    ):
        return FinancialUnit.SHARES
    return FinancialUnit.CURRENCY_PER_SHARE


def _rejected_instant_answer(request: InstantSeriesRequest) -> ProviderFailureRecord:
    """Record that the provider the request named answered and the project rejected the answer."""
    return ProviderFailureRecord(kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=request.provider_id)


def _instant_answer_error(
    request: InstantSeriesRequest,
    facts: tuple[ProviderFact, ...],
    absences: tuple[InstantAbsence, ...],
    now: datetime,
) -> str | None:
    """Return why a provider's answer does not coherently answer the series request, or ``None``."""
    boundary = request.as_of or now
    present = [fact.observation_period_end.date() for fact in facts if fact.observation_period_end is not None]
    for fact in facts:
        mismatch = (
            fact.subject_id != request.subject_id
            or fact.provider_id != request.provider_id
            or fact.field_name is not request.field_name
            or fact.basis != "fiscal_year_end"
            or fact.period_kind is not PeriodKind.INSTANT
        )
        if mismatch:
            return f"Provider fact for {fact.subject_id!r} does not match the series request."
        if fact.available_at is None or fact.available_at > boundary:
            return "Provider fact was not available at the boundary."
        error = financial_quality_error(
            fact,
            input_id=f"{request.subject_id}:{request.field_name.value}:{request.provider_id}",
            now=now,
            as_of=request.as_of,
        )
        if error is not None:
            return error
    answered = sorted(present + [item.period_end for item in absences])
    if answered != sorted(request.period_ends):
        return "Provider answer does not cover each requested year-end exactly once."
    return None


def _cover_count_notes(shares: ResolvedInput) -> tuple[str, ...]:
    """Return the note that a book value per share rests on a cover-page share count, with the date of the count."""
    if shares.basis != COVER_PAGE_BASIS or shares.observation_period_end is None:
        return ()
    return (
        "the annual report states no share count at its year-end; the count on its cover page is used, dated "
        f"{shares.observation_period_end.date().isoformat()}",
    )


def _rejected_answer(request: FinancialFactRequest) -> ProviderFailureRecord:
    """Record that the provider the request named answered and the project rejected the answer."""
    return ProviderFailureRecord(kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=request.provider_id)


def _is_earlier_book_value_measure(stored: ResolvedInput) -> bool:
    """Return whether a cached input was saved under an earlier book value rule, so it is another measure.

    Earlier rules did not subtract intangible assets, did not add unpaid dividends to preferred equity, and inferred
    zero preferred shares without looking at the share classes of the filing.
    """
    if _is_unchecked_preferred_zero(stored.field_name, stored.provider_field, stored.notes):
        return True
    if stored.field_name == FinancialField.PREFERRED_EQUITY.value:
        return not any(note.startswith(PREFERRED_ARREARS_NOTE) for note in stored.notes)
    return (
        stored.field_name == FinancialField.BVPS.value
        and stored.source_kind is SourceKind.DERIVED
        and stored.lineage is not None
        and (
            all(item.field_name != FinancialField.INTANGIBLE_ASSETS.value for item in stored.lineage.components)
            or any(
                _is_unchecked_preferred_zero(item.field_name, item.provider_field, item.notes)
                for item in stored.lineage.components
            )
        )
    )


def _is_unchecked_preferred_zero(field_name: str, provider_field: str | None, notes: Sequence[str]) -> bool:
    """Return whether an input is an inferred zero of preferred shares that no check of the share classes supports."""
    return (
        field_name == FinancialField.PREFERRED_SHARES_OUTSTANDING.value
        and (provider_field or "").startswith("inferred:")
        and not any(note.startswith(PREFERRED_CLASSES_NOTE) for note in notes)
    )


def _lacks_year_end_count(shares_result: InputResolutionResult, equity: ResolvedInput) -> bool:
    """Return whether there is no common share count at the year-end of ``equity``."""
    if shares_result.status is CalculationStatus.OK:
        assert shares_result.resolved_input is not None
        return shares_result.resolved_input.observation_period_end != equity.observation_period_end
    return (
        shares_result.status is CalculationStatus.INPUT_UNAVAILABLE
        and shares_result.reason_code in _ABSENT_ANSWER_CODES
    )


def _share_count_year_end(shares: ResolvedInput, equity: ResolvedInput) -> datetime | None:
    """Return the year-end a share count belongs to: its own date, or for a cover-page count the year-end before it.

    The cover page of an annual report is dated when the report is filed, which is at most ``MAX_COVER_PAGE_DAYS``
    after the year-end.
    """
    end, year_end = shares.observation_period_end, equity.observation_period_end
    if shares.basis != COVER_PAGE_BASIS or end is None or year_end is None:
        return end
    return year_end if timedelta(0) <= end - year_end <= timedelta(days=MAX_COVER_PAGE_DAYS) else end


def _bvps_component_request(request: FinancialFactRequest, field_name: FinancialField) -> FinancialFactRequest:
    """Build a fiscal-year-end component request inheriting the BVPS analysis boundary."""
    return FinancialFactRequest(
        subject_kind=request.subject_kind,
        subject_id=request.subject_id,
        field_name=field_name,
        provider_id=request.provider_id,
        basis="fiscal_year_end",
        as_of=request.as_of,
    )


_BVPS_COMPONENT_LABELS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "stockholders_equity": "Stockholders' equity",
        "common_shares_outstanding": "The common share count",
        "preferred_shares_outstanding": "The preferred share count",
        "preference_capital": "Preference capital and other equity instruments",
        "preferred_equity": "The preferred equity amount",
        "ordinary_shares_outstanding": "The ordinary share count",
        "intangible_assets": "The amount of goodwill and other intangible assets",
    }
)


def _bvps_component_failure(
    name: str,
    result: InputResolutionResult,
    trace: ResolutionTrace,
    *,
    now: datetime,
) -> InputResolutionResult:
    """Wrap a component-resolution failure with BVPS derivation context."""
    reason = f"{_BVPS_COMPONENT_LABELS[name]} could not be resolved: {result.reason}"
    if result.reason_code is ReasonCode.UNSUPPORTED_MAPPING:
        reason = "This application cannot read book value from this company's IFRS filing."
    if name == "preferred_shares_outstanding" and result.status is CalculationStatus.INPUT_UNAVAILABLE:
        reason += " Missing preferred-share data is not assumed to be zero."
    outcome = {
        CalculationStatus.PROVIDER_ERROR: ResolutionOutcome.ERROR,
        CalculationStatus.INVALID_INPUT: ResolutionOutcome.INVALID,
    }.get(result.status, ResolutionOutcome.UNAVAILABLE)
    return InputResolutionResult(
        status=result.status,
        reason=reason,
        provider_failure=result.provider_failure,
        reason_code=result.reason_code,
        resolution_trace=_derivation_outcome_trace(
            trace,
            FinancialField.BVPS.value,
            outcome,
            reason,
            now=now,
        ),
    )


def _bvps_unavailable(
    reason_code: ReasonCode,
    reason: str,
    trace: ResolutionTrace,
    *,
    now: datetime,
) -> InputResolutionResult:
    """Return BVPS as an unavailable input for the given reason."""
    return InputResolutionResult(
        status=CalculationStatus.INPUT_UNAVAILABLE,
        reason=reason,
        reason_code=reason_code,
        resolution_trace=_derivation_outcome_trace(
            trace, FinancialField.BVPS.value, ResolutionOutcome.UNAVAILABLE, reason, now=now
        ),
    )


def _bvps_preferred_equity_alignment_failure(  # noqa: PLR0911
    equity: ResolvedInput,
    amount: ResolvedInput,
    shares: ResolvedInput,
) -> tuple[ReasonCode, str] | None:
    """Return the code and message when equity, preferred equity and common shares do not fit together."""
    ends = {equity.observation_period_end, amount.observation_period_end, _share_count_year_end(shares, equity)}
    if None in ends or len(ends) != 1:
        return (ReasonCode.INCOMPATIBLE_PERIOD, "Equity and the share counts are not for one reporting-period end.")
    if equity.currency is None or equity.currency != amount.currency:
        return (ReasonCode.INCOMPATIBLE_CURRENCY, "Equity and preferred equity are not in one currency.")
    if equity.units != FinancialUnit.CURRENCY.value or amount.units != FinancialUnit.CURRENCY.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "Equity or preferred equity is not a currency amount.")
    if shares.units != FinancialUnit.SHARES.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "A share count is not expressed in shares.")
    if amount.value < 0:
        return (ReasonCode.AMBIGUOUS_FACT, "The reported preferred equity is negative.")
    if shares.value <= 0:
        return (ReasonCode.AMBIGUOUS_FACT, "The reported common share count is not greater than zero.")
    return None


def _bvps_intangibles_alignment_failure(
    equity: ResolvedInput,
    intangibles: ResolvedInput,
) -> tuple[ReasonCode, str] | None:
    """Return the code and message when the intangible assets cannot be subtracted from equity, else ``None``."""
    if intangibles.observation_period_end != equity.observation_period_end:
        return (ReasonCode.INCOMPATIBLE_PERIOD, "Equity and intangible assets are not for one reporting-period end.")
    if intangibles.currency != equity.currency:
        return (ReasonCode.INCOMPATIBLE_CURRENCY, "Equity and intangible assets are not in one currency.")
    if intangibles.units != FinancialUnit.CURRENCY.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "The intangible assets are not a currency amount.")
    if intangibles.value < 0:
        return (ReasonCode.AMBIGUOUS_FACT, "The reported intangible assets are negative.")
    return None


def _bvps_component_alignment_failure(
    equity: ResolvedInput,
    preferred: ResolvedInput,
    shares: ResolvedInput,
) -> tuple[ReasonCode, str] | None:
    """Return the code and message when BVPS derivation components are not safely compatible, else ``None``."""
    period_ends = {
        equity.observation_period_end,
        preferred.observation_period_end,
        _share_count_year_end(shares, equity),
    }
    if None in period_ends or len(period_ends) != 1:
        return (ReasonCode.INCOMPATIBLE_PERIOD, "Equity and the share counts are not for one reporting-period end.")
    if equity.currency is None:
        return (ReasonCode.INCOMPATIBLE_CURRENCY, "Stockholders' equity has no currency.")
    if equity.units != FinancialUnit.CURRENCY.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "Stockholders' equity is not a currency amount.")
    if preferred.units != FinancialUnit.SHARES.value or shares.units != FinancialUnit.SHARES.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "A share count is not expressed in shares.")

    failure = None
    if preferred.value < 0:
        failure = (ReasonCode.AMBIGUOUS_FACT, "The reported preferred share count is negative.")
    elif shares.value <= 0:
        failure = (ReasonCode.AMBIGUOUS_FACT, "The reported common share count is not greater than zero.")
    return failure


# A provider that has nothing for a component answers with one of these, as against failing to answer. Every US GAAP
# filer answers the preference capital request this way, and the derivation then continues with the preferred shares.
_ABSENT_ANSWER_CODES: Final = frozenset({ReasonCode.MISSING_FACT, ReasonCode.PROVIDER_NO_DATA})


def _bvps_capital_alignment_failure(  # noqa: PLR0911
    equity: ResolvedInput,
    capital: ResolvedInput,
    shares: ResolvedInput,
) -> tuple[ReasonCode, str] | None:
    """Return the code and message when equity, preference capital and ordinary shares do not fit together."""
    if len({component.observation_period_end for component in (equity, capital, shares)}) != 1 or None in {
        equity.observation_period_end,
        capital.observation_period_end,
        shares.observation_period_end,
    }:
        return (ReasonCode.INCOMPATIBLE_PERIOD, "Equity and the share count are not for one reporting-period end.")
    if equity.currency is None or equity.currency != capital.currency:
        return (ReasonCode.INCOMPATIBLE_CURRENCY, "Equity and preference capital are not in one currency.")
    if equity.units != FinancialUnit.CURRENCY.value or capital.units != FinancialUnit.CURRENCY.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "Equity or preference capital is not a currency amount.")
    if shares.units != FinancialUnit.SHARES.value:
        return (ReasonCode.INCOMPATIBLE_UNITS, "The ordinary share count is not expressed in shares.")
    if capital.value < 0:
        return (ReasonCode.AMBIGUOUS_FACT, "The reported preference capital is negative.")
    if shares.value <= 0:
        return (ReasonCode.AMBIGUOUS_FACT, "The reported ordinary share count is not greater than zero.")
    return None


def _boundary_error(request: FinancialFactRequest, fact: ProviderFact) -> str | None:
    """Return why a fact was not available at a historical request's boundary, ``None`` if it was or there is none."""
    if request.as_of is None:
        return None
    # Historical: available_at is required and must be <= as_of.
    if fact.available_at is None:
        return "The provider gave no date when this value became public, which an as-of analysis needs."
    if fact.available_at > request.as_of:
        available_day = fact.available_at.date()
        as_of_day = request.as_of.date()
        if available_day == as_of_day:
            return (
                f"This value became public at {fact.available_at.isoformat()}, "
                f"after the as-of time {request.as_of.isoformat()}."
            )
        return f"This value became public on {available_day.isoformat()}, after the as-of date {as_of_day.isoformat()}."
    return None


def _validate_provider_response(
    request: FinancialFactRequest,
    fact: ProviderFact,
    now: datetime,
) -> tuple[CalculationStatus, str] | None:
    """Validate that the fact coherently answers the request and is temporally eligible.

    Returns a ``(status, reason)`` tuple when validation fails, or ``None`` on success.
    """
    # Coherence: the fact must answer the request.
    coherence_checks: tuple[tuple[bool, str], ...] = (
        (
            fact.subject_kind is request.subject_kind,
            f"Provider fact subject_kind ({fact.subject_kind}) does not match request ({request.subject_kind}).",
        ),
        (
            fact.subject_id == request.subject_id,
            f"Provider fact subject_id ({fact.subject_id!r}) does not match request ({request.subject_id!r}).",
        ),
        (
            fact.field_name is request.field_name,
            f"Provider fact field_name ({fact.field_name.name}) does not match request ({request.field_name.name}).",
        ),
        (
            fact.provider_id == request.provider_id,
            f"Provider fact provider_id ({fact.provider_id!r}) does not match request ({request.provider_id!r}).",
        ),
        (
            fact.basis == request.basis
            or (
                request.field_name is FinancialField.CURRENT_PRICE
                and request.basis is None
                and fact.basis == "latest_provider_quote"
            ),
            f"Provider fact basis ({fact.basis!r}) does not match request ({request.basis!r}).",
        ),
    )
    for passed, message in coherence_checks:
        if not passed:
            return (CalculationStatus.PROVIDER_ERROR, message)

    boundary_error = _boundary_error(request, fact)
    if boundary_error is not None:
        return (CalculationStatus.INPUT_UNAVAILABLE, boundary_error)
    error = financial_quality_error(
        fact,
        input_id=f"{request.subject_id}:{request.field_name.value}:{request.provider_id}",
        now=now,
        as_of=request.as_of,
    )
    return (CalculationStatus.INPUT_UNAVAILABLE, error) if error is not None else None


def _left_out_code(left_out: list[LeftOutObservation]) -> ReasonCode:
    """Return the code of the newest left-out year, which is the last of the list.

    Returns ``insufficient_history`` when no year was left out.
    """
    if not left_out:
        return ReasonCode.INSUFFICIENT_HISTORY
    return ReasonCode.EARLIER_BASIS if left_out[-1].why is LeftOutReason.EARLIER_BASIS else ReasonCode.AMBIGUOUS_FACT


def _left_out_message(left_out: list[LeftOutObservation]) -> str:
    """Return the message that names each left-out year with its reason, or nothing when none was left out."""
    named = [
        f"FY{item.observation_period_end.year} (ended {item.observation_period_end.date().isoformat()}): {item.reason}"
        for item in left_out
        if item.observation_period_end is not None
    ]
    return f" Years left out: {' '.join(named)}" if named else ""


def _consecutive_years_reason(facts: list[ProviderFact]) -> str | None:
    """Return why the periods are not consecutive fiscal years, or ``None`` when they are.

    A period that does not start the day after the previous one ends leaves a year between them; the year that is
    missing is named by the day before the later period starts.
    """
    ordered = sorted(facts, key=_period_end)
    for previous, following in zip(ordered, ordered[1:], strict=False):
        assert following.observation_period_start is not None
        previous_end = _period_end(previous).date()
        following_start = following.observation_period_start.date()
        if following_start != previous_end + timedelta(days=1):
            missing = following_start - timedelta(days=1)
            return (
                "The fiscal years of diluted EPS are not consecutive: none ends "
                f"{missing.isoformat()}, between the years ended {previous_end.isoformat()} and "
                f"{_period_end(following).date().isoformat()}."
            )
    return None


def _period_end(fact: ProviderFact) -> datetime:
    """Return the end of a fact's period, which every validated annual candidate has."""
    assert fact.observation_period_end is not None
    return fact.observation_period_end


def _earnings_compatibility_failure(facts: list[ProviderFact]) -> tuple[ReasonCode, str] | None:
    """Return the code and message of why annual EPS observations cannot safely form one series, or ``None``."""
    first = facts[0]
    expected = (
        first.provider_id,
        first.provider_field,
        _eps_share_basis(first.provider_field),
        first.units,
        first.currency,
        first.basis,
        _note_value(first.notes, "share_class"),
        _note_value(first.notes, "split_treatment"),
    )
    for fact in facts[1:]:
        actual = (
            fact.provider_id,
            fact.provider_field,
            _eps_share_basis(fact.provider_field),
            fact.units,
            fact.currency,
            fact.basis,
            _note_value(fact.notes, "share_class"),
            _note_value(fact.notes, "split_treatment"),
        )
        if actual != expected:
            if fact.currency != first.currency:
                return (ReasonCode.INCOMPATIBLE_CURRENCY, "The years of EPS are reported in different currencies.")
            if fact.units != first.units:
                return (ReasonCode.INCOMPATIBLE_UNITS, "The years of EPS are reported in different units.")
            return (
                ReasonCode.INCOMPATIBLE_SCOPE,
                "The years of EPS differ in concept, diluted or basic basis, share class, fiscal basis or "
                "split treatment.",
            )
    fiscal_years = [fact.fiscal_year for fact in facts]
    if all(year is not None for year in fiscal_years) and len(set(fiscal_years)) != len(fiscal_years):
        return (ReasonCode.AMBIGUOUS_FACT, "Two EPS values are for the same fiscal year.")
    return None


def _eps_share_basis(provider_field: str) -> str:
    """Classify an upstream EPS concept as diluted, basic, or unspecified."""
    normalized = provider_field.lower()
    if "diluted" in normalized:
        return "diluted"
    if "basic" in normalized:
        return "basic"
    return "unspecified"


def _note_value(notes: tuple[str, ...], key: str) -> str | None:
    """Read optional structured compatibility evidence from provenance notes."""
    prefix = f"{key}="
    values = {note.removeprefix(prefix).strip().lower() for note in notes if note.startswith(prefix)}
    if len(values) == 1:
        return next(iter(values))
    if not values:
        return None
    return "ambiguous"
