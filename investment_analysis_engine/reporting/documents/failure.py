"""The failure envelope: one typed document for every ``--json`` command failure and every API error response.

This module imports ``investment_analysis_engine.core`` and the shared document parts, so the command line, the
strategy documents and the schema generator can all depend on it without a cycle. The code vocabulary and the
``provider_failure`` element live in ``investment_analysis_engine.core``. ``DatabaseMaintenanceReport`` is a sibling
shape that shares the code vocabulary but is not a failure document.

The envelope reports a condition; it never offers a remedy. It has no field that names a command or
an action, and ``database`` carries facts about the target, not instructions.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from investment_analysis_engine.core.failure_codes import (
    PROVIDER_FAILURE_CODES,
    FailureReasonCode,
    FailureStatus,
    status_for,
)
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem, require_check_matches_failure
from investment_analysis_engine.core.provider_failure_element import ProviderFailure
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.shared_parts import UnreadableEntryDocument


class FailureDiagnostic(BaseModel):
    """One failed historical-quality rule and its sanitized reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: str = Field(description="The name of the check that failed.")
    reason: str = Field(description="Why the check failed, in words for an investor.")


class FailureRuleError(BaseModel):
    """One rejected argument: the rule that rejected it, the parameters it names, the values and the message."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: str = Field(description="The stable identifier of the rule, such as momentum.window_order.")
    parameters: tuple[str, ...] = Field(description="The parameters the rule names, spelled as the caller does.")
    arguments: dict[str, JsonValue] = Field(
        description=(
            "The values the message shows, by name. A non-finite number is its text (inf, -inf, nan), a date or "
            "timestamp is ISO 8601 text, and anything JSON cannot carry is its text."
        )
    )
    message: str = Field(description="The rule's message for a person; it carries no guarantee.")
    template: str = Field(
        description=(
            "The message with each parameter written as a placeholder spelled as in parameters, such as "
            "{--short-window}, and each value as a placeholder named as in arguments, such as {short_window_value}; "
            "replacing every "
            "placeholder with its text gives message. Parameters and arguments share one placeholder namespace, so a "
            "name is never both, and a template never contains a literal brace. A client replaces a parameter's "
            "placeholder with its own label for that parameter."
        )
    )


class FailureDatabase(BaseModel):
    """Facts about the database a ``database_*`` failure concerns, taken from the readiness error."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    database_path: str | None = Field(description="The configured target; null for an in-memory database.")
    expected_revision: str | None = Field(description="The bundled schema revision, when it could be determined.")


class FailureEnvelope(BaseModel):
    """The one JSON document a failure produces, for a command and for an API response.

    A command with ``--json`` writes it to standard output when it fails, and it is the body of every non-2xx API
    response.

    ``schema_version`` is this document's own lineage: it identifies a shape only within this schema
    and is independent of the ``schema_version`` of every success document. A consumer dispatches on
    ``status`` and ``result`` first, then on ``analysis``. ``reason_code`` is stable; ``reason`` and
    ``diagnostics[].reason`` are messages for people and carry no guarantee.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[18] = Field(default=18, description=SCHEMA_VERSION_TEXT)
    status: FailureStatus = Field(description="The kind of failure.")
    reason_code: FailureReasonCode
    reason: str = Field(description="Why the request failed, in words for an investor.")
    analysis: str | None = Field(
        default=None,
        description="The analysis of a direct command; null for any other command and for an API response.",
    )
    method: str | None = Field(
        default=None, description="The method of a direct command; null for any other command and for an API response."
    )
    ticker: str | None = Field(
        default=None,
        description="The requested ticker of a direct command; null for any other command and for an API response.",
    )
    parameters: tuple[str, ...] | None = Field(
        default=None,
        description=(
            "Set exactly when reason_code is invalid_parameter: the offending options (declared primary long "
            "spelling), command arguments (upper-case name) and API query or path parameters (their name); "
            "null otherwise."
        ),
    )
    errors: tuple[FailureRuleError, ...] | None = Field(
        default=None,
        description=(
            "Set exactly when reason_code is invalid_parameter and a rule rejected the argument: every rejection in "
            "field order, the first being the one reason and parameters describe; null otherwise."
        ),
    )
    unreadable: UnreadableEntryDocument | None = Field(
        default=None,
        description=(
            "Set exactly when reason_code is stored_selection_unreadable and the failure names the entry it concerns: "
            "that entry's ID, position, ticker and stored method, and why this version cannot read it; null otherwise."
        ),
    )
    result: None = Field(default=None, description="Always null, so success and failure share top-level keys.")
    diagnostics: tuple[FailureDiagnostic, ...] = Field(
        default=(), description="The checks that failed, in order; empty when none apply."
    )
    database: FailureDatabase | None = Field(
        default=None, description="Set only for a database_* code; null otherwise."
    )
    provider_failure: ProviderFailure | None = Field(
        default=None,
        description="Set exactly when reason_code is one of the four provider failure codes; null otherwise.",
    )
    provider_check: tuple[ProviderCheckItem, ...] | None = Field(
        default=None,
        description=(
            "What one test request found for each provider provider_failure names; null when no check ran or "
            "provider_failure is null."
        ),
    )

    request_id: str | None = Field(
        default=None,
        description=(
            "The ID the engine gave the API request that failed, which the engine's log and the response header "
            "IAN-Request-Id carry too; null for a command and for a failure inside a refresh job's event."
        ),
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Require the status to follow from the code and ``database`` to accompany only database codes."""
        if self.status != status_for(self.reason_code):
            raise ValueError(f"status {self.status!r} does not match reason_code {self.reason_code.value!r}.")
        if (self.parameters is not None) != (self.reason_code is FailureReasonCode.INVALID_PARAMETER):
            raise ValueError("parameters is set exactly when reason_code is invalid_parameter.")
        if self.parameters is not None and (not self.parameters or not all(self.parameters)):
            raise ValueError("parameters must name at least one parameter, each non-empty.")
        if self.errors is not None and (not self.errors or self.reason_code is not FailureReasonCode.INVALID_PARAMETER):
            raise ValueError("errors is set only for invalid_parameter, and then holds at least one error.")
        if self.unreadable is not None and self.reason_code is not FailureReasonCode.STORED_SELECTION_UNREADABLE:
            raise ValueError("unreadable is set only for stored_selection_unreadable.")
        if self.database is not None and not self.reason_code.value.startswith("database_"):
            raise ValueError("database is set only for a database_* reason_code.")
        if self.reason_code in PROVIDER_FAILURE_CODES:
            if self.provider_failure is None:
                raise ValueError(f"reason_code {self.reason_code.value!r} requires provider_failure.")
            if self.provider_failure.reason_code != self.reason_code:
                raise ValueError("provider_failure.reason_code must equal reason_code.")
        elif self.provider_failure is not None:
            raise ValueError("provider_failure is set only for a provider failure reason_code.")
        require_check_matches_failure(self.provider_failure, self.provider_check)
        return self

    def with_provider_check(self, provider_check: tuple[ProviderCheckItem, ...] | None) -> Self:
        """Return this envelope carrying ``provider_check``, validated against its ``provider_failure``."""
        values = {name: getattr(self, name) for name in type(self).model_fields}
        return type(self).model_validate({**values, "provider_check": provider_check})


__all__ = [
    "FailureDatabase",
    "FailureDiagnostic",
    "FailureEnvelope",
    "FailureRuleError",
]
