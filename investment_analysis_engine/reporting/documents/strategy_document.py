"""The header and tail every strategy ``--json`` document shares, declared once.

A strategy document is three parts: this module's header, the strategy's own body, and this module's tail. Each
strategy's ``envelope.py`` combines them as ``class Document(StrategyDocumentTail, Body, StrategyDocumentHeader[...])``.
Pydantic collects fields from the base-most class first, so listing the tail first and the header last in the bases
gives the order header, body, tail in the model, in the written JSON and in the generated schema. A new shared key
is added here, once, and every strategy document takes it; the conformance test fails for a document that does not.

The header's key order is part of the contract:

``schema_version``
    The document's own version.
``analysis``, ``method``
    Which strategy and method wrote it. They are generic, so each document's schema pins its own identifiers.
``ticker``
    The instrument.
``status``
    Whether the calculation ran, as :class:`~investment_analysis_engine.core.analysis_status.CalculationStatus`; never a
    verdict.
``provider_failure``
    Why the status is a provider failure: the single code and the failed inputs, each with its provider and kind;
    null when the outcome is not a provider failure whose kind the adapter recorded. Beside ``provider_error`` its code
    is any but ``provider_no_data``; beside ``input_unavailable`` it is ``provider_no_data`` only, for a provider that
    answered and has nothing; beside every other status it is null. The element is the one the
    failure envelope carries, :class:`~investment_analysis_engine.core.provider_failure_element.ProviderFailure`.
``provider_check``
    What one test request found for each provider that element names, as
    :class:`~investment_analysis_engine.core.provider_check_element.ProviderCheckItem` entries; null on success, on
    every replay of a stored run and whenever ``provider_failure`` is null. It is non-null only beside a non-null
    ``provider_failure``, and then names exactly the providers that element names. The verdict is never stored.
``requested_as_of``
    The point in time the user asked for, as it was asked: a date (``YYYY-MM-DD``) when a date was given, else an
    instant with its UTC offset; null means now.
``effective_as_of``
    The boundary the analysis was evaluated at, spelled like ``requested_as_of``: that value when given, else the
    execution time.
``anchor_filing``
    The anchor annual filing the run was taken at, with the date its next annual report was due and whether it is
    stale at the boundary, as :class:`~investment_analysis_engine.reporting.documents.shared_parts.AnchorFilingPart`;
    null for a strategy that does not report it and on replay of a run stored before it was added.
``security_identity``, ``instrument_kind``
    The identity and instrument-kind evidence the run retained.

The tail is ``warnings``, ``limitations`` and ``diagnostics``, in that order, followed by ``license_classes``: the
license classes of the provider data in each part, derived when the document is written
(:mod:`~investment_analysis_engine.reporting.documents.license_marks`). Each strategy document declares, in
``LICENSE_DECLARATIONS``, which of its own parts hold no provider data and which are computed from which sources; the
conformance test fails for a body key it does not classify. A document read back drops ``license_classes`` and
derives it again.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, ClassVar, Final, Self

from pydantic import BaseModel, Field, computed_field, model_validator

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_failure_fits_status
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem, require_check_matches_failure
from investment_analysis_engine.core.provider_failure_element import ProviderFailure
from investment_analysis_engine.data.license_classes import LicenseClass
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import (
    LicenseClassesPart,
    LicenseDeclarations,
    mark_document,
    mark_headline,
)
from investment_analysis_engine.reporting.documents.shared_fields import (
    ANALYSIS_ID_TEXT,
    METHOD_ID_TEXT,
    SCHEMA_VERSION_TEXT,
    TICKER_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import (
    AnchorFilingPart,
    DiagnosticEntry,
    DocumentPart,
    InstrumentKindPart,
    SecurityIdentityPart,
)
from investment_analysis_engine.reporting.documents.timestamp import DocumentAsOf

HEADER_KEYS: tuple[str, ...] = (
    "schema_version",
    "analysis",
    "method",
    "ticker",
    "status",
    "provider_failure",
    "provider_check",
    "requested_as_of",
    "effective_as_of",
    "anchor_filing",
    "security_identity",
    "instrument_kind",
)
"""The header's keys in document order; the conformance test checks the model against them."""

TAIL_KEYS: tuple[str, ...] = ("warnings", "limitations", "diagnostics")
"""The tail's keys in document order."""

LICENSE_CLASSES_KEY: Final = "license_classes"
"""The key of the license marks, written after the tail."""

SHARED_NO_PROVIDER_DATA: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "analysis",
        "method",
        "ticker",
        "status",
        "provider_failure",
        "provider_check",
        "requested_as_of",
        "effective_as_of",
        "warnings",
        "limitations",
        "diagnostics",
    }
)
"""The shared keys that hold no provider data: identifiers, codes, the boundary, failures and fixed notes."""

SHARED_DERIVED: Final[Mapping[str, tuple[str, ...]]] = {
    "anchor_filing": (SEC_PROVIDER_ID,),
    "security_identity": (),
    "instrument_kind": (),
}
"""The shared parts that hold provider data: the anchor filing comes from SEC EDGAR, and the identity and the kind
name their own providers."""


class StrategyDocumentHeader[AnalysisIdT: str, MethodIdT: str](DocumentPart):
    """The keys every strategy document begins with."""

    schema_version: int = Field(description=SCHEMA_VERSION_TEXT)
    analysis: AnalysisIdT = Field(description=ANALYSIS_ID_TEXT)
    method: MethodIdT = Field(description=METHOD_ID_TEXT)
    ticker: str = Field(description=TICKER_TEXT)
    status: CalculationStatus
    provider_failure: ProviderFailure | None
    provider_check: tuple[ProviderCheckItem, ...] | None = Field(
        description=(
            "The result of the data source check the run made, one item for each source checked; "
            "null when no check was made."
        )
    )
    requested_as_of: DocumentAsOf | None = Field(
        description=("The point-in-time boundary the caller asked for; null when the run used the current time.")
    )
    effective_as_of: DocumentAsOf
    anchor_filing: AnchorFilingPart | None
    security_identity: SecurityIdentityPart
    instrument_kind: InstrumentKindPart | None

    @model_validator(mode="after")
    def _check_follows_failure(self) -> Self:
        """Require ``provider_check`` to be null or to name exactly the providers ``provider_failure`` names."""
        require_check_matches_failure(self.provider_failure, self.provider_check)
        return self

    @model_validator(mode="after")
    def _failure_fits_status(self) -> Self:
        """Require ``provider_failure`` to fit ``status``: ``provider_no_data`` only beside ``input_unavailable``."""
        if not provider_failure_fits_status(self.status, self.provider_failure):
            raise ValueError(
                "provider_failure fits only provider_error with any code but provider_no_data, or input_unavailable "
                "with provider_no_data."
            )
        return self


class StrategyDocumentTail(DocumentPart):
    """The keys every strategy document ends with, and the license marks derived from the whole document.

    A strategy document sets ``LICENSE_DECLARATIONS`` for the keys of its own body; the shared keys are declared here.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations()

    warnings: tuple[str, ...] = Field(description="Warnings about the run, in words for an investor.")
    limitations: tuple[str, ...] = Field(
        description="Limits of the method that apply to this result, in words for an investor."
    )
    diagnostics: tuple[DiagnosticEntry, ...] = Field(
        description="One entry for each step of finding the inputs, in the order the steps ran."
    )

    @model_validator(mode="before")
    @classmethod
    def _drop_written_marks(cls, data: Any) -> Any:  # noqa: ANN401 - pydantic passes the raw input of any shape
        """Drop the marks of a document read back: they are derived from the document, never read."""
        if isinstance(data, Mapping) and LICENSE_CLASSES_KEY in data:
            return {key: value for key, value in data.items() if key != LICENSE_CLASSES_KEY}
        return data

    @computed_field(  # type: ignore[prop-decorator]
        description=(
            "The license classes of the provider data in the document and in each part, derived from the providers "
            "the document names and from what its strategy declares each part is computed from."
        )
    )
    @property
    def license_classes(self) -> LicenseClassesPart:
        """Return the license marks of this document."""
        declarations = full_declarations(type(self))
        keys = [key for key in type(self).model_fields if key not in declarations.no_provider_data]
        return mark_document(self, keys, declarations)

    def headline_license_classes(self) -> dict[str, tuple[LicenseClass, ...]]:
        """Return the license classes of each headline cell the strategy declares, keyed by the cell's key."""
        return mark_headline(self, full_declarations(type(self)))


def full_declarations(document_type: type[StrategyDocumentTail]) -> LicenseDeclarations:
    """Return a strategy document's declarations joined with the shared keys'."""
    own = document_type.LICENSE_DECLARATIONS
    return LicenseDeclarations(
        derived={**SHARED_DERIVED, **own.derived},
        no_provider_data=SHARED_NO_PROVIDER_DATA | own.no_provider_data,
        headline=own.headline,
    )


def document_license_classes(document: BaseModel) -> tuple[LicenseClass, ...]:
    """Return every license class of the provider data in a strategy document.

    Raises:
        TypeError: If ``document`` carries no license marks, so the classes of its data are unknown.
    """
    marks = getattr(document, LICENSE_CLASSES_KEY, None)
    if not isinstance(marks, LicenseClassesPart):
        raise TypeError(f"{type(document).__name__} carries no license marks.")
    return marks.document


def strategy_document_json(document: BaseModel) -> str:
    """Return ``document`` as the text a strategy ``--json`` command writes.

    Keys are written in the model's field order, at every depth, so a document begins with the shared header and ends
    with the shared tail. The failure and database documents keep sorted keys through
    :func:`~investment_analysis_engine.reporting.presentation.indented_json`; the workspace documents are written by
    the workspace commands as one line of JSON in field order.
    """
    return json.dumps(document.model_dump(mode="json"), indent=2, ensure_ascii=False, allow_nan=False)


__all__ = [
    "HEADER_KEYS",
    "LICENSE_CLASSES_KEY",
    "SHARED_DERIVED",
    "SHARED_NO_PROVIDER_DATA",
    "TAIL_KEYS",
    "StrategyDocumentHeader",
    "StrategyDocumentTail",
    "document_license_classes",
    "full_declarations",
    "strategy_document_json",
]
