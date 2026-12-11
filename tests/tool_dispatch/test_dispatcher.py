"""The tool dispatcher runs registered handlers and classifies each failed call with a stable failure code."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import pytest
from pydantic import BaseModel, ValidationError

from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.provider_failure_element import ProviderFailure, ProviderFailureInput
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext
from investment_analysis_engine.data.quality import (
    HistoricalDataQualityError,
    QualityContext,
    evaluate_historical_quality,
)
from investment_analysis_engine.tool_dispatch.dispatcher import AsyncToolDispatcher
from investment_analysis_engine.tool_dispatch.types import ToolCallRequest, ToolCallResult
from investment_analysis_engine.reporting.failure_envelope import failure_envelope


class _Arguments(BaseModel):
    count: int


def _quality_error() -> BaseException:
    frame = pd.DataFrame({"Close": [1.0, float("nan")]}, index=pd.date_range("2026-09-09", periods=2))
    decisions = evaluate_historical_quality(
        HistoricalMarketData(frame, MarketDataContext()),
        context=QualityContext("ACME", datetime(2026, 9, 11, tzinfo=UTC)),
    )
    return HistoricalDataQualityError(decisions, frame)


def _bad_arguments() -> BaseException:
    try:
        _Arguments.model_validate({"count": "many"})
    except ValidationError as exc:
        return exc
    raise AssertionError("the arguments were valid")


def _element(code: FailureReasonCode, kind: ProviderFailureKind) -> ProviderFailure:
    return ProviderFailure(
        reason_code=code, inputs=(ProviderFailureInput(input=None, provider_id="synthetic", kind=kind),)
    )


_UNREACHABLE = _element(FailureReasonCode.PROVIDER_UNREACHABLE, ProviderFailureKind.UNREACHABLE)

# label, exception, expected code, expected provider_failure
_CASES: list[tuple[str, Callable[[], BaseException], FailureReasonCode, ProviderFailure | None]] = [
    ("quality", _quality_error, FailureReasonCode.HISTORICAL_QUALITY, None),
    (
        "provider_with_kind",
        lambda: DataFetchError("down", kind=ProviderFailureKind.UNREACHABLE, provider_id="synthetic"),
        FailureReasonCode.PROVIDER_UNREACHABLE,
        _UNREACHABLE,
    ),
    (
        "financial_provider_with_kind",
        lambda: FinancialProviderError("down", kind=ProviderFailureKind.UNREACHABLE, provider_id="synthetic"),
        FailureReasonCode.PROVIDER_UNREACHABLE,
        _UNREACHABLE,
    ),
    ("provider_without_kind", lambda: DataFetchError("down"), FailureReasonCode.PROVIDER_ERROR, None),
    ("invalid_arguments", _bad_arguments, FailureReasonCode.INVALID_INPUT, None),
    ("unexpected", lambda: RuntimeError("defect"), FailureReasonCode.EXECUTION_ERROR, None),
    ("unregistered", lambda: LookupError("unused"), FailureReasonCode.INVALID_INPUT, None),
]


def _dispatcher_raising(make: Callable[[], BaseException]) -> AsyncToolDispatcher:
    dispatcher = AsyncToolDispatcher()

    def fail() -> None:
        raise make()

    dispatcher.register_tool("tool", fail)
    return dispatcher


@pytest.mark.asyncio
@pytest.mark.parametrize(("label", "make", "code", "element"), _CASES, ids=[case[0] for case in _CASES])
async def test_dispatcher_classifies_each_failed_call(
    label: str,
    make: Callable[[], BaseException],
    code: FailureReasonCode,
    element: ProviderFailure | None,
) -> None:
    unregistered = label == "unregistered"
    dispatcher = AsyncToolDispatcher() if unregistered else _dispatcher_raising(make)
    name = "missing" if unregistered else "tool"

    result = await dispatcher.dispatch(ToolCallRequest(tool_name=name, arguments={}))

    assert result.success is False
    assert result.reason_code is code
    assert result.provider_failure == element


@pytest.mark.asyncio
async def test_a_successful_call_carries_neither_field() -> None:
    dispatcher = AsyncToolDispatcher()
    dispatcher.register_tool("tool", lambda: 7)

    result = await dispatcher.dispatch(ToolCallRequest(tool_name="tool", arguments={}))

    assert result.success is True
    assert result.result == 7
    assert result.reason_code is None
    assert result.provider_failure is None


@pytest.mark.asyncio
async def test_dispatcher_sync_and_async_handlers() -> None:
    dispatcher = AsyncToolDispatcher()

    def sync_add(a: int, b: int) -> int:
        return a + b

    async def async_multiply(a: int, b: int) -> int:
        return a * b

    dispatcher.register_tool("add", sync_add)
    dispatcher.register_tool("multiply", async_multiply)

    res_add = await dispatcher.dispatch(ToolCallRequest(tool_name="add", arguments={"a": 2, "b": 3}))
    assert res_add.success is True
    assert res_add.result == 5

    res_mult = await dispatcher.dispatch(ToolCallRequest(tool_name="multiply", arguments={"a": 3, "b": 4}))
    assert res_mult.success is True
    assert res_mult.result == 12


@pytest.mark.asyncio
async def test_dispatcher_unregistered_and_exception_handling() -> None:
    dispatcher = AsyncToolDispatcher()

    def failing_tool() -> None:
        raise ValueError("Calculation failed")

    dispatcher.register_tool("fail", failing_tool)

    res_unreg = await dispatcher.dispatch(ToolCallRequest(tool_name="unknown", arguments={}))
    assert res_unreg.success is False
    assert "Unregistered tool" in (res_unreg.error_message or "")

    res_fail = await dispatcher.dispatch(ToolCallRequest(tool_name="fail", arguments={}))
    assert res_fail.success is False
    assert "Calculation failed" in (res_fail.error_message or "")


@pytest.mark.asyncio
async def test_dispatcher_duplicate_registration_raises() -> None:
    dispatcher = AsyncToolDispatcher()
    dispatcher.register_tool("test", lambda: None)
    with pytest.raises(ValueError, match="already registered"):
        dispatcher.register_tool("test", lambda: None)


def _result(**fields: Any) -> ToolCallResult:
    return ToolCallResult(call_id="c", tool_name="t", result=None, **fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"success": True, "reason_code": FailureReasonCode.EXECUTION_ERROR},
        {"success": True, "provider_failure": _UNREACHABLE},
        {"success": False},
        {"success": False, "provider_failure": _UNREACHABLE},
        {"success": False, "reason_code": FailureReasonCode.PROVIDER_ERROR, "provider_failure": _UNREACHABLE},
    ],
    ids=["success_with_code", "success_with_element", "failure_without_code", "element_without_code", "code_mismatch"],
)
def test_the_result_rejects_each_inconsistent_combination(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _result(**fields)


def test_the_result_accepts_each_consistent_combination() -> None:
    assert _result(success=True).reason_code is None
    assert _result(success=False, reason_code=FailureReasonCode.EXECUTION_ERROR).provider_failure is None
    both = _result(success=False, reason_code=FailureReasonCode.PROVIDER_UNREACHABLE, provider_failure=_UNREACHABLE)
    assert both.provider_failure == _UNREACHABLE


@pytest.mark.asyncio
@pytest.mark.parametrize("exception_type", [DataFetchError, FinancialProviderError])
async def test_dispatcher_and_failure_envelope_produce_the_same_element(
    exception_type: type[DataFetchError] | type[FinancialProviderError],
) -> None:
    cause = exception_type("down", kind=ProviderFailureKind.NO_DATA, provider_id="synthetic")
    result = await _dispatcher_raising(lambda: cause).dispatch(ToolCallRequest(tool_name="tool", arguments={}))

    assert result.reason_code is FailureReasonCode.PROVIDER_NO_DATA
    assert result.provider_failure is not None
    envelope = failure_envelope(result.reason_code, "down", cause=cause)
    assert envelope.provider_failure == result.provider_failure
