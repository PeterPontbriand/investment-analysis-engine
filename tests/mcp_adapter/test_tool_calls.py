"""Tool calls through the adapter's MCP server against a fake engine: failures, confirmation and the data-use mode."""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal

import httpx2
import pytest
from investment_analysis_mcp.adapter_failures import AdapterFailureCode
from investment_analysis_mcp.confirmation import call_fingerprint
from investment_analysis_mcp.connection import Connection
from investment_analysis_mcp.data_use import DataUse
from investment_analysis_mcp.engine_client import EngineClient
from investment_analysis_mcp.records import RecordsAccess
from investment_analysis_mcp.server import build_server
from investment_analysis_mcp.tool_selection import TOOL_RULES, Scope
from investment_analysis_mcp.tools import MAX_DOCUMENT_CHARACTERS
from mcp import Client, types

Mode = Literal["legacy", "auto"]
"""``legacy`` speaks protocol 2025-11-25, where the adapter asks while the call waits; ``auto`` speaks 2026-07-28."""

PROTOCOL_MODES: tuple[Mode, ...] = ("legacy", "auto")

PERSONAL_DOCUMENT = {
    "schema_version": 1,
    "inputs": {"eps": 4.0, "bvps": 20.0, "current_price": 31.5},
    "result": {"graham_number": 42.4, "margin_of_safety_percent": 34.6},
    "license_classes": {
        "document": ["open", "personal_use_only"],
        "parts": {
            "inputs.eps": ["open"],
            "inputs.current_price": ["personal_use_only"],
            "result.margin_of_safety_percent": ["personal_use_only"],
        },
    },
}
"""A document with two personal-use values. The numbers are synthetic, not provider data."""


class FakeEngine:
    """Answers every request with one document and keeps the requests it saw."""

    def __init__(self, status: int, document: object) -> None:
        """Answer ``status`` with ``document``."""
        self.status = status
        self.document = document
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return httpx2.Response(self.status, json=self.document)


@pytest.fixture
async def make_connection() -> AsyncIterator[Callable[..., Connection]]:
    """Return a factory of connections to a fake engine, and close each client after the test."""
    clients: list[EngineClient] = []

    def make(
        engine: FakeEngine,
        scopes: frozenset[Scope],
        data_use: DataUse = DataUse.WITHHOLD,
        records: RecordsAccess = RecordsAccess.SHARE,
    ) -> Connection:
        client = EngineClient("http://127.0.0.1:9", "token", transport=httpx2.MockTransport(engine))
        clients.append(client)
        return Connection(client=client, scopes=scopes, problem=None, data_use=data_use, records=records)

    yield make
    for client in clients:
        await client.aclose()


def _texts(result: types.CallToolResult) -> list[str]:
    """Return the texts a tool result holds."""
    texts = []
    for content in result.content:
        assert isinstance(content, types.TextContent)
        texts.append(content.text)
    return texts


def _answering(action: Literal["accept", "decline", "cancel"], content: dict[str, Any] | None) -> Any:  # noqa: ANN401
    """Return an elicitation callback that gives one answer, and counts the forms it was shown."""

    async def answer(_context: object, params: types.ElicitRequestParams) -> types.ElicitResult:
        answer.shown.append(params.message)  # type: ignore[attr-defined]
        return types.ElicitResult(action=action, content=content)

    answer.shown = []  # type: ignore[attr-defined]
    return answer


async def _call(
    connection: Connection,
    name: str,
    arguments: dict[str, Any],
    *,
    mode: Mode = "legacy",
    callback: Any = None,  # noqa: ANN401 - an elicitation callback or none
) -> types.CallToolResult:
    """Call one tool through the adapter's server, as a host does."""
    async with Client(build_server(connection), mode=mode, elicitation_callback=callback) as client:
        return await client.call_tool(name, arguments)


async def _tool_names(connection: Connection, *, callback: Any = None) -> set[str]:  # noqa: ANN401
    async with Client(build_server(connection), mode="legacy", elicitation_callback=callback) as client:
        return {tool.name for tool in (await client.list_tools()).tools}


async def test_engine_failure_reaches_the_host_as_a_tool_error(make_connection: Callable[..., Connection]) -> None:
    failure = {"schema_version": 17, "status": "error", "reason_code": "run_not_found", "reason": "No run."}
    connection = make_connection(FakeEngine(404, failure), frozenset({Scope.READ}))
    result = await _call(connection, "get_run", {"analysis_run_id": "x"})
    assert result.is_error is True
    assert json.loads(_texts(result)[0])["reason_code"] == "run_not_found"


async def test_a_long_document_is_refused(make_connection: Callable[..., Connection]) -> None:
    long_document = {"text": "x" * (MAX_DOCUMENT_CHARACTERS + 1)}
    connection = make_connection(FakeEngine(200, long_document), frozenset({Scope.READ}))
    result = await _call(connection, "get_run", {"analysis_run_id": "x"})
    assert result.is_error is True
    document = json.loads(_texts(result)[0])
    assert document["reason_code"] == AdapterFailureCode.DOCUMENT_TOO_LONG
    assert "get_run_overview" in document["reason"]


async def test_inputs_are_checked_by_name_before_any_request(make_connection: Callable[..., Connection]) -> None:
    engine = FakeEngine(200, {})
    connection = make_connection(engine, frozenset({Scope.READ}))
    missing = await _call(connection, "get_run", {})
    unknown = await _call(connection, "get_run", {"analysis_run_id": "x", "extra": 1})
    for result in (missing, unknown):
        assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.INVALID_TOOL_INPUT
    assert engine.requests == []


async def test_a_tool_not_offered_is_refused(make_connection: Callable[..., Connection]) -> None:
    connection = make_connection(FakeEngine(200, {}), frozenset({Scope.READ}))
    result = await _call(connection, "erase_database", {})
    assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.UNKNOWN_TOOL


async def test_a_host_without_forms_gets_no_tool_that_always_changes_records(
    make_connection: Callable[..., Connection],
) -> None:
    connection = make_connection(FakeEngine(200, {}), frozenset(Scope))
    without = await _tool_names(connection)
    with_forms = await _tool_names(connection, callback=_answering("accept", {"confirm": True}))
    assert "create_watchlist" not in without
    assert "analyze" in without
    assert "create_watchlist" in with_forms
    result = await _call(connection, "create_watchlist", {"name": "Tech"})
    assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.UNKNOWN_TOOL


async def test_a_saving_analysis_without_forms_is_refused(make_connection: Callable[..., Connection]) -> None:
    engine = FakeEngine(200, {})
    connection = make_connection(engine, frozenset({Scope.ANALYZE}))
    result = await _call(connection, "analyze", {"ticker": "MSFT", "method_id": "piotroski", "save": True})
    assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.CONFIRMATION_UNAVAILABLE
    assert engine.requests == []


@pytest.mark.parametrize("mode", PROTOCOL_MODES)
async def test_an_accepted_confirmation_makes_the_change(
    mode: Mode, make_connection: Callable[..., Connection]
) -> None:
    engine = FakeEngine(201, {"schema_version": 1, "watchlist_id": "w1", "name": "Tech"})
    connection = make_connection(engine, frozenset({Scope.EDIT}))
    callback = _answering("accept", {"confirm": True})
    result = await _call(connection, "create_watchlist", {"name": "Tech"}, mode=mode, callback=callback)
    assert result.is_error is False
    assert json.loads(_texts(result)[0])["watchlist_id"] == "w1"
    assert len(engine.requests) == 1
    assert len(callback.shown) == 1
    assert "create_watchlist" in callback.shown[0]


@pytest.mark.parametrize("mode", PROTOCOL_MODES)
@pytest.mark.parametrize(
    ("action", "content"),
    [("decline", None), ("cancel", None), ("accept", {"confirm": False}), ("accept", {})],
)
async def test_any_other_answer_refuses_the_change(
    mode: Mode,
    action: Literal["accept", "decline", "cancel"],
    content: dict[str, Any] | None,
    make_connection: Callable[..., Connection],
) -> None:
    engine = FakeEngine(201, {})
    connection = make_connection(engine, frozenset({Scope.ANALYZE}))
    arguments = {"ticker": "MSFT", "method_id": "piotroski", "save": True}
    result = await _call(connection, "analyze", arguments, mode=mode, callback=_answering(action, content))
    assert result.is_error is True
    assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.CONFIRMATION_DECLINED
    assert engine.requests == []


async def test_an_answer_given_for_another_call_is_refused(make_connection: Callable[..., Connection]) -> None:
    engine = FakeEngine(201, {})
    connection = make_connection(engine, frozenset({Scope.EDIT}))
    server = build_server(connection)
    answer = types.ElicitResult(action="accept", content={"confirm": True})
    params = types.CallToolRequestParams(
        name="create_watchlist",
        arguments={"name": "Tech"},
        input_responses={"confirm": answer},
        request_state=call_fingerprint("delete_watchlist", {"watchlist_id": "w1"}),
    )
    async with Client(server, mode="auto", elicitation_callback=_answering("accept", {"confirm": True})) as client:
        raw = await client.session.send_request(types.CallToolRequest(params=params), types.CallToolResult)
    assert json.loads(_texts(raw)[0])["reason_code"] == AdapterFailureCode.CONFIRMATION_DECLINED
    assert engine.requests == []


async def test_withhold_replaces_personal_use_values_and_says_which(
    make_connection: Callable[..., Connection],
) -> None:
    connection = make_connection(FakeEngine(200, PERSONAL_DOCUMENT), frozenset({Scope.READ}))
    result = await _call(connection, "get_run", {"analysis_run_id": "x"})
    document_text, note = _texts(result)
    document = json.loads(document_text)
    assert document["inputs"] == {"eps": 4.0, "bvps": 20.0, "current_price": None}
    assert document["result"] == {"graham_number": 42.4, "margin_of_safety_percent": None}
    assert "$.inputs.current_price" in note
    assert "$.result.margin_of_safety_percent" in note
    assert "ian-mcp data-use share" in note


async def test_share_passes_the_document_unchanged(make_connection: Callable[..., Connection]) -> None:
    connection = make_connection(FakeEngine(200, PERSONAL_DOCUMENT), frozenset({Scope.READ}), DataUse.SHARE)
    result = await _call(connection, "get_run", {"analysis_run_id": "x"})
    (document_text,) = _texts(result)
    assert json.loads(document_text) == PERSONAL_DOCUMENT


async def test_a_document_that_is_personal_use_data_as_a_whole_is_withheld(
    make_connection: Callable[..., Connection],
) -> None:
    text = {
        "schema_version": 2,
        "mode": "text",
        "text": "Price 31.50",
        "license_classes": {"document": ["personal_use_only"], "parts": {}},
    }
    connection = make_connection(FakeEngine(200, text), frozenset({Scope.READ}))
    result = await _call(connection, "get_run_text", {"analysis_run_id": "x", "mode": "concise"})
    assert result.is_error is True
    document = json.loads(_texts(result)[0])
    assert document["reason_code"] == AdapterFailureCode.PERSONAL_USE_DATA_WITHHELD
    assert "ian-mcp data-use share" in document["reason"]


def _price_item(ticker: str, price: float | None, reason_code: str | None) -> dict[str, Any]:
    """Return one item of a price document as the engine marks it; ``price`` is a made-up number."""
    marked = {"price": ["personal_use_only"], "quote_currency": ["personal_use_only"]} if price is not None else {}
    return {
        "ticker": ticker,
        "outcome": "ok" if price is not None else "unavailable",
        "price": price,
        "quote_currency": "GBp" if price is not None else None,
        "price_date": None,
        "observed_at": None,
        "retrieved_at": "2026-12-22T15:00:00+00:00" if price is not None else None,
        "retrieval_age_seconds": 3.0 if price is not None else None,
        "source": "provider" if price is not None else None,
        "quote_freshness": "recent_retrieval" if price is not None else None,
        "provider_id": "yfinance",
        "listing_venue": None,
        "reason_code": reason_code,
        "reason": None if reason_code is None else "The data source has no price for this ticker.",
        "license_classes": {"document": ["personal_use_only"] if price is not None else [], "parts": marked},
    }


SYNTHETIC_PRICES: dict[str, Any] = {
    "schema_version": 2,
    "price_kind": "current",
    "as_of": None,
    "evaluated_at": "2026-12-22T15:00:03+00:00",
    "max_retrieval_age_seconds": 300.0,
    "items": [_price_item("EXMPL.L", 123.45, None), _price_item("NOPE", None, "provider_no_data")],
}
"""A price document with one synthetic price and one unavailable item."""


async def test_withhold_removes_each_price_and_keeps_what_says_what_the_item_is(
    make_connection: Callable[..., Connection],
) -> None:
    connection = make_connection(FakeEngine(200, SYNTHETIC_PRICES), frozenset({Scope.READ}))
    result = await _call(connection, "get_prices", {"tickers": "EXMPL.L,NOPE"})
    document_text, note = _texts(result)
    first, second = json.loads(document_text)["items"]
    assert (first["price"], first["quote_currency"]) == (None, None)
    assert (first["ticker"], first["outcome"], first["reason_code"], first["provider_id"]) == (
        "EXMPL.L",
        "ok",
        None,
        "yfinance",
    )
    assert second == SYNTHETIC_PRICES["items"][1]
    assert "$.items[0].price" in note
    assert "personal use only" in note
    assert "ian-mcp data-use share" in note


async def test_share_passes_the_prices_unchanged(make_connection: Callable[..., Connection]) -> None:
    connection = make_connection(FakeEngine(200, SYNTHETIC_PRICES), frozenset({Scope.READ}), DataUse.SHARE)
    result = await _call(connection, "get_prices", {"tickers": "EXMPL.L,NOPE"})
    (document_text,) = _texts(result)
    assert json.loads(document_text) == SYNTHETIC_PRICES


async def test_hidden_records_are_neither_offered_nor_called(make_connection: Callable[..., Connection]) -> None:
    engine = FakeEngine(200, {})
    connection = make_connection(engine, frozenset(Scope), records=RecordsAccess.HIDE)
    names = await _tool_names(connection, callback=_answering("accept", {"confirm": True}))
    assert "analyze" in names
    assert not {name for name in names if TOOL_RULES[name].records}
    for name in ("list_runs", "get_portfolio_analysis", "list_watchlists", "create_watchlist"):
        result = await _call(connection, name, {})
        assert result.is_error is True
        assert json.loads(_texts(result)[0])["reason_code"] == AdapterFailureCode.RECORDS_HIDDEN
    assert engine.requests == []


async def test_a_long_document_names_no_hidden_tool(make_connection: Callable[..., Connection]) -> None:
    long_document = {"text": "x" * (MAX_DOCUMENT_CHARACTERS + 1)}
    connection = make_connection(FakeEngine(200, long_document), frozenset({Scope.READ}), records=RecordsAccess.HIDE)
    result = await _call(connection, "get_help_index", {})
    document = json.loads(_texts(result)[0])
    assert document["reason_code"] == AdapterFailureCode.DOCUMENT_TOO_LONG
    assert "get_run" not in document["reason"]
