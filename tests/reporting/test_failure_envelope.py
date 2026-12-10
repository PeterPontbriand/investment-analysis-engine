"""The failure envelope's code vocabulary (T18) and its closed, report-only shape (T19)."""

import ast
import importlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest
from pydantic import BaseModel, ValidationError

import investment_analysis_engine.cli  # noqa: F401 - loads every module that defines an exception with a reason_code
from investment_analysis_engine.core.failure_classification import classify_failure
from investment_analysis_engine.core.failure_codes import PROVIDER_CODE_BY_KIND, FailureReasonCode, status_for
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError, InvalidParameterError
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.core.provider_failure_element import ProviderFailure, ProviderFailureInput
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.market_data import (
    HistoricalMarketData,
    MarketDataContext,
    NoEligibleObservationsError,
)
from investment_analysis_engine.data.quality import (
    HistoricalDataQualityError,
    QualityContext,
    evaluate_historical_quality,
)
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.reporting.documents.database import DatabaseMaintenanceReport
from investment_analysis_engine.reporting.documents.failure import FailureDatabase, FailureDiagnostic, FailureEnvelope
from investment_analysis_engine.reporting.failure_envelope import failure_envelope
from investment_analysis_engine.reporting.presentation import failure_document_json
from investment_analysis_engine.reporting.replay_inputs import UnsupportedProjectionError
from investment_analysis_engine.workspace.codecs import InvalidStoredRunError, UnsupportedRunVersionError
from investment_analysis_engine.workspace.refresh import EmptyRefreshTargetError
from investment_analysis_engine.workspace.repositories.watchlists import (
    WatchlistConflictError,
    WatchlistEntryNotFoundError,
)
from investment_analysis_engine.workspace.watchlists import StoredSelectionError, WatchlistNotFoundError
from tests._failure_code_table import PINNED_CLASSIFICATIONS, PinnedClassification

pytestmark = pytest.mark.usefixtures("isolated_cli_settings", "stub_yahoo_identity_metadata")


_SOURCE_ROOT = PACKAGE_ROOT


def _declares_reason_code(node: ast.ClassDef) -> bool:
    """Whether a class body binds ``reason_code`` as a class attribute or defines it as a property or method."""
    for item in node.body:
        if isinstance(item, ast.FunctionDef) and item.name == "reason_code":
            return True
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "reason_code":
            return True
        if isinstance(item, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "reason_code" for t in item.targets
        ):
            return True
    return False


def _declaring_exception_types() -> set[type[BaseException]]:
    """Every exception class in the package that declares ``reason_code``, found by reading the source.

    The search parses each file and imports only a module that defines a declaring class, so the result does not
    depend on which modules other tests loaded and no command-line entry point runs.
    """
    found: set[type[BaseException]] = set()
    for path in sorted(_SOURCE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names = [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and _declares_reason_code(node)]
        if not names:
            continue
        parts = path.relative_to(_SOURCE_ROOT.parent).with_suffix("").parts
        module = importlib.import_module(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
        for name in names:
            candidate = getattr(module, name, None)
            if isinstance(candidate, type) and issubclass(candidate, BaseException):
                found.add(candidate)
    return found


def _historical_quality_error() -> HistoricalDataQualityError:
    frame = pd.DataFrame({"Close": [1.0, float("nan")]}, index=pd.date_range("2026-09-09", periods=2))
    decisions = evaluate_historical_quality(
        HistoricalMarketData(frame, MarketDataContext()),
        context=QualityContext("ACME", datetime(2026, 9, 11, tzinfo=UTC)),
    )
    return HistoricalDataQualityError(decisions, frame)


def _sample(exception_type: type[BaseException]) -> BaseException:
    """Return an instance of ``exception_type`` for the classifier."""
    if exception_type is HistoricalDataQualityError:
        return _historical_quality_error()
    if exception_type is InvalidParameterError:
        return InvalidParameterError("sample", parameters=("--sample",))
    return exception_type("sample")


def test_every_readiness_reason_is_a_failure_reason_code() -> None:
    """T18: the database codes of both shapes are one vocabulary."""
    assert {item.value for item in DatabaseReason} <= {item.value for item in FailureReasonCode}
    for reason in DatabaseReason:
        classified = classify_failure(DatabaseError(reason, Path("x.sqlite3")))
        assert classified.reason_code.value == reason.value
        assert classified.status == "error"


def test_every_exception_reason_code_attribute_is_a_failure_reason_code() -> None:
    """T18: a code an exception carries is classified to itself, so a new one cannot be forgotten."""
    carrying = {
        exception_type
        for exception_type in _declaring_exception_types()
        if isinstance(exception_type.__dict__.get("reason_code"), str)
    }
    assert {InvalidStoredRunError, UnsupportedRunVersionError} <= carrying
    for exception_type in carrying:
        code = FailureReasonCode(exception_type.reason_code)  # type: ignore[attr-defined]
        assert classify_failure(_sample(exception_type)).reason_code is code


def test_every_code_the_classifier_can_return_is_a_member_and_every_member_can_be_returned() -> None:
    """T18: the rules, the readiness codes and the default cover the enumeration."""
    returned = {FailureReasonCode(row.reason_code) for row in PINNED_CLASSIFICATIONS}
    returned.add(classify_failure(RuntimeError("unrecognized")).reason_code)
    # The API's request checks and ``ian serve``'s launch write these directly; no exception declares them.
    returned |= {
        FailureReasonCode.NOT_AUTHENTICATED,
        FailureReasonCode.HOST_NOT_ALLOWED,
        FailureReasonCode.ORIGIN_NOT_ALLOWED,
        FailureReasonCode.ENDPOINT_NOT_FOUND,
        FailureReasonCode.PORT_UNAVAILABLE,
    }
    assert returned == set(FailureReasonCode)
    assert classify_failure(RuntimeError("unrecognized")).reason_code is FailureReasonCode.EXECUTION_ERROR


@pytest.mark.parametrize("row", PINNED_CLASSIFICATIONS, ids=[row.label for row in PINNED_CLASSIFICATIONS])
def test_each_pinned_exception_classifies_to_its_pinned_code(row: PinnedClassification) -> None:
    classified = classify_failure(row.build())
    assert classified.reason_code.value == row.reason_code
    assert classified.status == row.status
    assert status_for(classified.reason_code) == row.status


def test_every_exception_that_declares_a_code_is_in_the_pinned_table() -> None:
    """A class that states its own code must be pinned, so a new or changed code cannot pass unnoticed."""
    declaring = _declaring_exception_types()
    pinned = {row.exception_type for row in PINNED_CLASSIFICATIONS}
    assert declaring, "no exception declares a code"
    assert declaring <= pinned, sorted(item.__name__ for item in declaring - pinned)


@pytest.mark.parametrize(
    ("error", "code", "status"),
    [
        (DataFetchError("x"), "provider_error", "input_unavailable"),
        (FinancialProviderError("x"), "provider_error", "input_unavailable"),
        (NoEligibleObservationsError("x"), "no_eligible_observations", "input_unavailable"),
        (AnalysisConfigurationError("x"), "configuration_error", "error"),
        (InvalidParameterError("x", parameters=("--x",)), "invalid_parameter", "error"),
        (WatchlistNotFoundError("x"), "watchlist_not_found", "error"),
        (WatchlistEntryNotFoundError("x"), "watchlist_entry_not_found", "error"),
        (EmptyRefreshTargetError("x"), "watchlist_empty", "error"),
        (WatchlistConflictError("x"), "watchlist_name_conflict", "error"),
        (StoredSelectionError("x"), "stored_selection_unreadable", "error"),
        (UnsupportedProjectionError("x"), "unsupported_projection", "error"),
        (ValueError("x"), "invalid_input", "error"),
        (RuntimeError("x"), "execution_error", "error"),
    ],
)
def test_classifier_returns_the_documented_code_and_status(error: Exception, code: str, status: str) -> None:
    classified = classify_failure(error)
    assert (classified.reason_code.value, classified.status) == (code, status)


def test_historical_quality_failure_is_input_unavailable_and_keeps_its_rule_diagnostics() -> None:
    error = _historical_quality_error()
    assert classify_failure(error).status == "input_unavailable"
    envelope = failure_envelope(FailureReasonCode.HISTORICAL_QUALITY, str(error), cause=error)
    assert [item.rule for item in envelope.diagnostics] == ["historical.numeric"]
    assert envelope.database is None


def test_database_facts_come_from_the_readiness_error_and_nothing_else() -> None:
    error = DatabaseError(DatabaseReason.UPGRADE_REQUIRED, Path("data") / "x.sqlite3", "0001_head")
    envelope = failure_envelope(FailureReasonCode.DATABASE_UPGRADE_REQUIRED, str(error), cause=error)
    assert envelope.database == FailureDatabase(
        database_path=str(Path("data") / "x.sqlite3"), expected_revision="0001_head"
    )
    in_memory = failure_envelope(
        FailureReasonCode.DATABASE_BUSY, "busy", cause=DatabaseError(DatabaseReason.BUSY, None)
    )
    assert in_memory.database == FailureDatabase(database_path=None, expected_revision=None)
    assert failure_envelope(FailureReasonCode.EXECUTION_ERROR, "x", cause=RuntimeError("x")).database is None


def test_the_document_has_the_documented_keys_and_stable_formatting() -> None:
    envelope = failure_envelope(
        FailureReasonCode.PROVIDER_ERROR,
        "No usable history.",
        analysis="momentum",
        method="sma_crossover",
        ticker="ACME",
    )
    text = failure_document_json(envelope)
    assert json.loads(text) == {
        "schema_version": 17,
        "status": "input_unavailable",
        "reason_code": "provider_error",
        "reason": "No usable history.",
        "analysis": "momentum",
        "method": "sma_crossover",
        "ticker": "ACME",
        "parameters": None,
        "errors": None,
        "unreadable": None,
        "result": None,
        "diagnostics": [],
        "database": None,
        "provider_failure": None,
        "provider_check": None,
        "request_id": None,
    }
    assert text.startswith('{\n  "analysis": "momentum",\n')


def _model_field_names(model: type[BaseModel]) -> set[str]:
    return set(model.model_fields)


def test_envelope_fields_are_exactly_the_documented_set() -> None:
    """T19: a field is added only by changing this reviewed set."""
    assert _model_field_names(FailureEnvelope) == {
        "schema_version",
        "status",
        "reason_code",
        "reason",
        "analysis",
        "method",
        "ticker",
        "parameters",
        "errors",
        "unreadable",
        "result",
        "diagnostics",
        "database",
        "provider_failure",
        "provider_check",
        "request_id",
    }
    assert _model_field_names(FailureDatabase) == {"database_path", "expected_revision"}
    assert _model_field_names(FailureDiagnostic) == {"rule", "reason"}


def test_envelope_has_no_remediation_shaped_field() -> None:
    """T19: the envelope reports a condition and never offers an action."""
    remedies = {"remediation", "remedy", "fix", "command", "action", "next_step", "suggestion", "upgrade", "resolution"}
    for model in (FailureEnvelope, FailureDatabase, FailureDiagnostic):
        assert not remedies & _model_field_names(model)
    with pytest.raises(ValidationError):
        FailureEnvelope.model_validate(
            {"status": "error", "reason_code": "execution_error", "reason": "x", "remediation": "run db upgrade"}
        )


def test_envelope_rejects_a_status_that_does_not_follow_from_the_code() -> None:
    with pytest.raises(ValidationError, match="does not match"):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.PROVIDER_ERROR, reason="x")


def test_database_facts_accompany_only_database_codes() -> None:
    facts = FailureDatabase(database_path="x", expected_revision="y")
    with pytest.raises(ValidationError, match="database"):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.EXECUTION_ERROR, reason="x", database=facts)


def test_maintenance_report_shares_the_envelopes_names_and_code_vocabulary() -> None:
    """The report's stable code and message are named as the envelope's are."""
    shared = {"reason_code", "reason"}
    assert shared <= _model_field_names(DatabaseMaintenanceReport) & _model_field_names(FailureEnvelope)
    assert _model_field_names(DatabaseMaintenanceReport) == {
        "command",
        "status",
        "database_path",
        "state",
        "current_revision",
        "expected_revision",
        "reason_code",
        "reason",
        "schema_version",
    }
    assert DatabaseMaintenanceReport.model_fields["schema_version"].default == 3


def test_no_command_remediates_for_the_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    """A readiness failure is reported, and no upgrade is attempted on the caller's behalf."""
    from typer.testing import CliRunner  # noqa: PLC0415 - kept beside the one test that drives the application

    def refuse(*_args: object, **_kwargs: object) -> None:
        pytest.fail("db upgrade must never run for a caller")

    monkeypatch.setattr("investment_analysis_engine.data.repositories.readiness.upgrade_database", refuse)
    monkeypatch.setattr("investment_analysis_engine.application.database_care.upgrade_database", refuse)
    error = DatabaseError(DatabaseReason.UPGRADE_REQUIRED, Path("x.sqlite3"), "0001_head")
    monkeypatch.setattr(
        "investment_analysis_engine.application.providers.ensure_database_ready",
        lambda _database: (_ for _ in ()).throw(error),
    )
    result = CliRunner().invoke(investment_analysis_engine.cli.app, ["graham-number", "ACME", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "database_upgrade_required"


def test_invalid_parameter_and_invalid_input_stay_distinct() -> None:
    """``invalid_parameter`` is an option the command rejected itself; ``invalid_input`` is bad data.

    ``InvalidParameterError`` is a ``ValueError``, so only the code it declares keeps it from being reported
    as ``invalid_input``. Pinning both directions keeps a caller able to tell a mistake in its own request (fix the
    option) from invalid data (retry later or report it).
    """
    assert issubclass(InvalidParameterError, ValueError)
    assert (
        classify_failure(InvalidParameterError("x", parameters=("--x",))).reason_code
        is FailureReasonCode.INVALID_PARAMETER
    )
    assert classify_failure(ValueError("x")).reason_code is FailureReasonCode.INVALID_INPUT


# --- provider failure kinds (PH.2a) -----------------------------------------------------------------------------

_EXCEPTION_TYPES = [DataFetchError, FinancialProviderError]
_KIND_CODES = [
    (ProviderFailureKind.UNREACHABLE, FailureReasonCode.PROVIDER_UNREACHABLE),
    (ProviderFailureKind.RATE_LIMITED, FailureReasonCode.PROVIDER_RATE_LIMITED),
    (ProviderFailureKind.UNEXPECTED_RESPONSE, FailureReasonCode.PROVIDER_UNEXPECTED_RESPONSE),
    (ProviderFailureKind.NO_DATA, FailureReasonCode.PROVIDER_NO_DATA),
]


def test_the_kind_to_code_mapping_covers_every_kind_and_the_codes_are_input_unavailable() -> None:
    assert set(PROVIDER_CODE_BY_KIND) == set(ProviderFailureKind)
    assert len(set(PROVIDER_CODE_BY_KIND.values())) == len(ProviderFailureKind)
    for code in PROVIDER_CODE_BY_KIND.values():
        assert status_for(code) == "input_unavailable"
    assert [code.value for code in PROVIDER_CODE_BY_KIND.values()] == [
        "provider_unreachable",
        "provider_rate_limited",
        "provider_unexpected_response",
        "provider_no_data",
    ]


@pytest.mark.parametrize("exception_type", _EXCEPTION_TYPES)
@pytest.mark.parametrize(("kind", "code"), _KIND_CODES)
def test_both_provider_exception_types_classify_identically_by_kind(
    exception_type: type[DataFetchError] | type[FinancialProviderError],
    kind: ProviderFailureKind,
    code: FailureReasonCode,
) -> None:
    classified = classify_failure(exception_type("x", kind=kind, provider_id="yfinance"))
    assert (classified.reason_code, classified.status) == (code, "input_unavailable")


@pytest.mark.parametrize("exception_type", _EXCEPTION_TYPES)
def test_a_provider_failure_with_no_kind_is_a_provider_error(
    exception_type: type[DataFetchError] | type[FinancialProviderError],
) -> None:
    classified = classify_failure(exception_type("x"))
    assert (classified.reason_code, classified.status) == (FailureReasonCode.PROVIDER_ERROR, "input_unavailable")


@pytest.mark.parametrize("exception_type", _EXCEPTION_TYPES)
@pytest.mark.parametrize(("kind", "code"), _KIND_CODES)
def test_a_raised_failure_reaches_the_envelope_with_one_null_input(
    exception_type: type[DataFetchError] | type[FinancialProviderError],
    kind: ProviderFailureKind,
    code: FailureReasonCode,
) -> None:
    error = exception_type("x", kind=kind, provider_id="sec_edgar")
    envelope = failure_envelope(classify_failure(error).reason_code, "message", cause=error)
    assert envelope.reason_code is code
    assert envelope.provider_failure == ProviderFailure(
        reason_code=code, inputs=(ProviderFailureInput(input=None, provider_id="sec_edgar", kind=kind),)
    )
    assert envelope.provider_failure.reason_code is envelope.reason_code
    assert json.loads(failure_document_json(envelope))["provider_failure"] == {
        "reason_code": code.value,
        "inputs": [{"input": None, "provider_id": "sec_edgar", "kind": kind.value}],
    }


def test_a_failure_with_no_kind_or_another_code_carries_no_provider_failure_element() -> None:
    kindless = DataFetchError("x")
    assert failure_envelope(FailureReasonCode.PROVIDER_ERROR, "s", cause=kindless).provider_failure is None
    typed = DataFetchError("x", kind=ProviderFailureKind.NO_DATA, provider_id="yfinance")
    assert failure_envelope(FailureReasonCode.EXECUTION_ERROR, "s", cause=typed).provider_failure is None
    assert failure_envelope(FailureReasonCode.INVALID_INPUT, "s").provider_failure is None


def test_the_envelope_needs_the_element_for_a_provider_code_and_refuses_it_for_any_other() -> None:
    with pytest.raises(ValidationError, match="requires provider_failure"):
        failure_envelope(FailureReasonCode.PROVIDER_NO_DATA, "s")
    element = ProviderFailure(
        reason_code=FailureReasonCode.PROVIDER_NO_DATA,
        inputs=(ProviderFailureInput(input=None, provider_id="yfinance", kind=ProviderFailureKind.NO_DATA),),
    )
    with pytest.raises(ValidationError, match="must equal reason_code"):
        FailureEnvelope(
            status="input_unavailable",
            reason_code=FailureReasonCode.PROVIDER_UNREACHABLE,
            reason="s",
            provider_failure=element,
        )
    with pytest.raises(ValidationError, match="only for a provider failure"):
        FailureEnvelope(
            status="input_unavailable",
            reason_code=FailureReasonCode.PROVIDER_ERROR,
            reason="s",
            provider_failure=element,
        )


def test_the_element_accepts_only_provider_codes_and_at_least_one_input() -> None:
    entry = ProviderFailureInput(input="eps", provider_id="sec_edgar", kind=ProviderFailureKind.UNREACHABLE)
    with pytest.raises(ValidationError, match="not a provider failure code"):
        ProviderFailure(reason_code=FailureReasonCode.PROVIDER_ERROR, inputs=(entry,))
    with pytest.raises(ValidationError):
        ProviderFailure(reason_code=FailureReasonCode.PROVIDER_UNREACHABLE, inputs=())


def test_the_failure_envelope_is_version_11_and_its_json_carries_the_element_keys() -> None:
    envelope = failure_envelope(FailureReasonCode.INVALID_INPUT, "s")
    document = json.loads(failure_document_json(envelope))
    assert document["schema_version"] == 17
    assert document["parameters"] is None
    assert document["provider_failure"] is None
    assert document["provider_check"] is None


# --- parameters (SWC.4d) ------------------------------------------------------------------------------------------


def test_an_invalid_parameter_exception_needs_the_names_of_the_parameters() -> None:
    with pytest.raises(TypeError):
        InvalidParameterError("x")  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="non-empty name"):
        InvalidParameterError("x", parameters=())
    with pytest.raises(ValueError, match="non-empty name"):
        InvalidParameterError("x", parameters=("",))
    assert InvalidParameterError("x", parameters=["--a", "--b"]).parameters == ("--a", "--b")


def test_the_envelope_carries_parameters_exactly_for_an_invalid_parameter_failure() -> None:
    error = InvalidParameterError("--a is wrong.", parameters=("--a",))
    envelope = failure_envelope(FailureReasonCode.INVALID_PARAMETER, str(error), cause=error)
    assert envelope.parameters == ("--a",)
    assert json.loads(failure_document_json(envelope))["parameters"] == ["--a"]
    other = failure_envelope(FailureReasonCode.INVALID_INPUT, "x", cause=error)
    assert other.parameters is None


def test_the_model_refuses_parameters_unless_the_code_is_invalid_parameter() -> None:
    with pytest.raises(ValidationError):
        failure_envelope(FailureReasonCode.INVALID_PARAMETER, "x")
    with pytest.raises(ValidationError):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.INVALID_INPUT, reason="x", parameters=("--a",))
    with pytest.raises(ValidationError):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.INVALID_PARAMETER, reason="x", parameters=())
    with pytest.raises(ValidationError):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.INVALID_PARAMETER, reason="x", parameters=("",))
    with pytest.raises(ValidationError):
        FailureEnvelope(status="error", reason_code=FailureReasonCode.INVALID_PARAMETER, reason="x")
