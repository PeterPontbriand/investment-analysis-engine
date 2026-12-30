"""The request bodies of the action endpoints, and how a body is read.

A body is one JSON object. Each endpoint declares its fields in a strict model that forbids any other, and a field is
named in a rejection by its path, such as ``tickers``, ``selection.short_window`` or ``tickers[1]``. A rejection here is
a plain ``InvalidParameterError``: it comes from the shape of the request, not from a rule of an application action.
"""

import json
import math
from collections.abc import Mapping
from typing import Annotated, NoReturn

from pydantic import BaseModel, ConfigDict, Field, JsonValue, Strict, ValidationError
from starlette.requests import Request

from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.workspace.refresh import DEFAULT_WORKERS, MAX_WORKERS, MIN_WORKERS
from investment_analysis_engine.workspace_documents.sample_workspace import WorkspaceKindName

BODY_PARAMETER = "body"
"""The parameter a body that is missing, not JSON or not an object is reported under."""

JSON_MEDIA_TYPE = "application/json"
"""The one media type a body may have."""

MAX_REQUEST_BODY_BYTES = 1_048_576
"""The most bytes a request body may have; a larger one is rejected without being read whole."""


class RequestBody(BaseModel):
    """A request body: strict, immutable, and no field beyond those declared."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class WatchlistNameRequest(RequestBody):
    """The body that creates a watchlist or renames one."""

    name: str = Field(description="The watchlist's display name.")


class ScheduleRequest(RequestBody):
    """The body that sets a watchlist's schedule, or replaces it."""

    days: list[str] = Field(
        description=(
            "The days of the week on which the engine refreshes the watchlist: one or more of mon, tue, wed, thu, "
            "fri, sat and sun. A day named twice counts once, so a watchlist is refreshed at most once a day."
        )
    )
    local_time: str = Field(description="The time of day of the refresh, written HH:MM on a 24-hour clock.")
    time_zone: str = Field(
        description="The name of the time zone that local_time is read in, such as America/Toronto or UTC."
    )


class WorkspaceRequest(RequestBody):
    """The body that creates a workspace."""

    name: str = Field(
        description=(
            "The new workspace's name: 1 to 64 letters, digits, dots, hyphens or underscores, starting with a letter "
            "or a digit. A name the user already has is refused."
        )
    )
    kind: WorkspaceKindName = Field(
        description=(
            "The kind of workspace. sample makes a fresh copy of the sample the engine ships; user is refused in this "
            "version."
        )
    )


class RestoreRequest(RequestBody):
    """The body that restores a backup of the user's database."""

    backup_id: str = Field(description="The identifier of the backup to restore, as GET /v1/database/backups lists it.")


class EraseRequest(RequestBody):
    """The optional body of the request that erases the user's data."""

    delete_backups: bool = Field(
        default=False,
        description=(
            "Also delete every backup of the data. Left out or false, the backups are kept, so the data can be "
            "restored from one afterwards. Backups hold everything the data held."
        ),
    )


class StopRequest(RequestBody):
    """The optional body of the request that stops the engine service."""

    when_idle: bool = Field(
        default=False,
        description=(
            "Stop only when no refresh runs or waits. Then the request is refused with operation_in_progress while "
            "a refresh runs or waits, and the check and the stop are one step, so no refresh starts in between. Left "
            "out or false, the service stops at once and a refresh that runs gets five seconds to finish."
        ),
    )


class CreateGroupRequest(RequestBody):
    """The optional body of the request that creates this Engine's group."""

    name: str | None = Field(
        default=None,
        description="The name of this Engine in the group. Left out, the name of the computer is used.",
    )


class JoinGroupRequest(RequestBody):
    """The body that starts joining the group of another Engine."""

    address: str = Field(description="The address the other Engine listens on, as its Add a computer screen shows it.")
    port: int | None = Field(
        default=None, description="The port the other Engine listens on. Left out, the default port is used."
    )
    name: str | None = Field(
        default=None,
        description="The name of this Engine in the group. Left out, the name of the computer is used.",
    )


class ConfirmJoinRequest(RequestBody):
    """The body that says whether both computers show the same number."""

    accept: bool = Field(description="True when the number is the same on both computers, false to cancel.")


class PairingDecisionRequest(RequestBody):
    """The host person's answer about the computer waiting to join."""

    request_id: str = Field(description="The request, as the group document names it.")
    accept: bool = Field(description="True when the number is the same on both computers, false to refuse.")


class GroupListeningRequest(RequestBody):
    """The body that sets the private address this Engine listens on, or turns listening off."""

    address: str | None = Field(
        description=(
            "A private IPv4 address of this computer (10.x.x.x, 172.16.x.x to 172.31.x.x, 192.168.x.x or "
            "169.254.x.x), or null to stop listening on the network. The running service uses it at its next start."
        )
    )
    port: int | None = Field(
        default=None, description="The port to listen on. Left out, the port stays as it is (49327 at first)."
    )


class PairingHelloRequest(RequestBody):
    """The first step of a pairing, sent by the Engine that joins."""

    commitment: str = Field(
        description=(
            "SHA-256 over the label ian-pairing-commit, the joining Engine's random value, the SHA-256 of the "
            "credential it made and its name, as 64 hexadecimal characters."
        )
    )


class PairingRevealRequest(RequestBody):
    """The second step of a pairing: what the joining Engine committed to."""

    request_id: str = Field(description="The request the first step named.")
    nonce_joiner: str = Field(description="The random 16-byte value, as 32 hexadecimal characters.")
    credential_hash: str = Field(
        description="The SHA-256 of the credential the joining Engine made, as 64 hexadecimal characters."
    )
    name: str = Field(description="The name of the joining Engine in the group.")


class PairingResultRequest(RequestBody):
    """The third step of a pairing, sent only after the person at the joining Engine confirmed the number."""

    request_id: str = Field(description="The request the first step named.")
    credential: str = Field(description="The credential whose hash the second step named.")


class UserRequest(RequestBody):
    """The body that sets the user's name and email, which are the SEC identity of the user's databases."""

    name: str = Field(
        description=(
            "The user's name. It is trimmed, must not be empty, may have up to 100 characters and no line breaks or "
            "other control characters."
        )
    )
    email: str = Field(
        description=(
            "The user's email address, such as name@example.com. It is trimmed, may have up to 100 characters, and "
            "must have one @, a dot in the part after it, and no spaces."
        )
    )


class ClientRegistrationRequest(RequestBody):
    """The body that registers a client of the engine service."""

    name: str = Field(
        description=(
            "The application's name, as the person sees it in the list of clients; up to 100 characters, no control "
            "characters. Names need not be unique, but schedule, api and command_line are reserved."
        )
    )
    scopes: list[Annotated[Scope, Strict(False)]] = Field(
        description="The scopes the client asks for; at least one, each held by the caller. Repeats count once."
    )
    origin: str | None = Field(
        default=None,
        description=(
            "The origin of the client's pages, exactly scheme://host or scheme://host:port, for a client that is a "
            "web page. It joins the origins the service allows, and leaves them with the last client that has it."
        ),
    )


class ClientScopesRequest(RequestBody):
    """The body that replaces the scopes of a client."""

    scopes: list[Annotated[Scope, Strict(False)]] = Field(
        description="The client's new scopes; at least one, each held by the caller. Repeats count once."
    )


class AddEntriesRequest(RequestBody):
    """The body that adds one entry per ticker for one strategy's selection."""

    method_id: str = Field(description="The strategy's method identifier, as GET /v1/strategies lists it.")
    tickers: list[str] = Field(description="The tickers to add the selection for, one entry each.")
    selection: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "The selection's fields, as GET /v1/strategies/{method_id}/selection describes them. A field left out "
            "takes its configured value; as_of is a date or a timestamp with a timezone offset, as text."
        ),
    )


class RemoveTickersRequest(RequestBody):
    """The body that removes every entry for the given tickers."""

    tickers: list[str] = Field(description="The tickers whose entries are removed, across every strategy.")


class RemoveMethodRequest(RequestBody):
    """The body that removes every entry of one strategy."""

    method_id: str = Field(description="The strategy's method identifier, as GET /v1/strategies lists it.")


class AnalysisRequest(RequestBody):
    """The body that analyzes one ticker under one selection."""

    ticker: str = Field(description="The ticker to analyze.")
    method_id: str = Field(description="The strategy's method identifier, as GET /v1/strategies lists it.")
    selection: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "The selection's fields, as GET /v1/strategies/{method_id}/selection describes them. A field left out "
            "takes its configured value; as_of is a date or a timestamp with a timezone offset, as text."
        ),
    )
    save: bool = Field(default=False, description="Whether to keep the result as an Analysis Run.")
    provider_check: bool | None = Field(
        default=None,
        description=(
            "Whether to send one test request to a provider after it fails. When absent or null, the choice made "
            "when the server was launched (IAN_PROVIDER_CHECK) applies, as it does on the command line."
        ),
    )


class RefreshEntryRequest(RequestBody):
    """One entry of a refresh over a list of entries: a ticker and one strategy's selection."""

    ticker: str = Field(description="The ticker to analyze.")
    method_id: str = Field(description="The strategy's method identifier, as GET /v1/strategies lists it.")
    selection: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "The selection's fields, as GET /v1/strategies/{method_id}/selection describes them. A field left out "
            "takes its configured value; as_of is a date or a timestamp with a timezone offset, as text. An error "
            "in a field is named entries[<index>].selection.<field>, with the 0-based index."
        ),
    )


class RefreshRequest(RequestBody):
    """The body that starts a refresh job: a watchlist or a list of entries, exactly one."""

    watchlist_id: str | None = Field(
        default=None, description="The watchlist to refresh, by ID. Give this or entries, not both."
    )
    entries: list[RefreshEntryRequest] | None = Field(
        default=None,
        description=(
            "The entries to refresh, which belong to no watchlist. Give this or watchlist_id, not both. The same "
            "ticker under the same strategy with the same as-of date and options may not appear twice."
        ),
    )
    workers: int = Field(
        default=DEFAULT_WORKERS,
        description=f"How many jobs run at once, {MIN_WORKERS} to {MAX_WORKERS}; {DEFAULT_WORKERS} when absent.",
    )
    save: bool = Field(default=True, description="Whether to keep each result as an Analysis Run; true when absent.")
    provider_check: bool | None = Field(
        default=None,
        description=(
            "Whether to send one test request to a provider a failed job implicates after the batch. When absent or "
            "null, the choice made when the server was launched (IAN_PROVIDER_CHECK) applies, as it does on the "
            "command line."
        ),
    )


class PortfolioAnalysisRequest(RequestBody):
    """The body that starts a portfolio analysis job: a portfolio and one portfolio strategy's selection."""

    method_id: str = Field(
        description="The portfolio strategy's method identifier, as GET /v1/portfolio-strategies lists it."
    )
    selection: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "The selection's fields, as GET /v1/portfolio-strategies/{method_id}/selection describes them. A field "
            "left out takes its configured value; as_of is a date or a timestamp with a timezone offset, as text."
        ),
    )
    portfolio: Annotated[PortfolioInput, Field(strict=False)] = Field(
        description=(
            "The portfolio: its return currency, its lines (each with a reference, a currency and a value written as "
            "decimal text) and its cash, one amount for each currency. An error in a field is named "
            "portfolio.<field>, with the 0-based index of a line."
        )
    )
    save: bool = Field(
        default=False, description="Whether to keep the completed analysis as a saved portfolio analysis."
    )


def _path(location: tuple[int | str, ...]) -> str:
    """Return a pydantic error location as the path a client wrote: ``selection.short_window``, ``tickers[1]``."""
    path = ""
    for part in location:
        path += f"[{part}]" if isinstance(part, int) else (f".{part}" if path else str(part))
    return path


def _too_large() -> InvalidParameterError:
    """Return the rejection of a body over :data:`MAX_REQUEST_BODY_BYTES`."""
    return InvalidParameterError(
        f"The request body must not be larger than {MAX_REQUEST_BODY_BYTES} bytes.", parameters=(BODY_PARAMETER,)
    )


async def read_body(request: Request) -> bytes:
    """Return the request's body, refusing one over :data:`MAX_REQUEST_BODY_BYTES`.

    A declared ``Content-Length`` that is an integer over the limit is refused before anything is read; the bytes
    actually received are counted as they arrive, so a body with no length or a false one is stopped at the limit and
    never held whole.

    Raises:
        InvalidParameterError: If the body is larger than the limit; the parameter is ``body``.
    """
    declared = request.headers.get("content-length")
    if declared is not None and declared.isascii() and declared.isdigit() and int(declared) > MAX_REQUEST_BODY_BYTES:
        raise _too_large()
    received = bytearray()
    async for chunk in request.stream():
        received.extend(chunk)
        if len(received) > MAX_REQUEST_BODY_BYTES:
            raise _too_large()
    return bytes(received)


def _reject_constant(token: str) -> NoReturn:
    """Refuse ``NaN``, ``Infinity`` and ``-Infinity``, which Python reads but JSON does not define."""
    raise ValueError(f"{token} is not a JSON number.")


def _finite_float(text: str) -> float:
    """Read a JSON number with a fraction or exponent, refusing one too large for a float (``1e999``)."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text} is not a finite number.")
    return value


def read_json_object(content_type: str | None, body: bytes) -> Mapping[str, object]:
    """Return the JSON object a request carries.

    ``NaN``, ``Infinity``, ``-Infinity`` and a number too large for a float are not JSON numbers a field can hold and
    are refused wherever they stand in the body.

    Raises:
        InvalidParameterError: If the content type is missing or not ``application/json``, or the body is not one JSON
            object or holds a non-standard number; the parameter is ``body``.
    """
    media_type = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if media_type != JSON_MEDIA_TYPE:
        raise InvalidParameterError(
            f"The request must have the content type {JSON_MEDIA_TYPE}.", parameters=(BODY_PARAMETER,)
        )
    try:
        document = json.loads(body, parse_constant=_reject_constant, parse_float=_finite_float)
    except ValueError as exc:
        if isinstance(exc, json.JSONDecodeError):
            message = "The request body must be a JSON object."
        else:
            message = "The request body must not contain NaN, Infinity or a number too large to store."
        raise InvalidParameterError(message, parameters=(BODY_PARAMETER,)) from None
    if not isinstance(document, dict):
        raise InvalidParameterError("The request body must be a JSON object.", parameters=(BODY_PARAMETER,))
    return document


def read_request[BodyT: RequestBody](model: type[BodyT], document: Mapping[str, object]) -> BodyT:
    """Return the body ``document`` as ``model``, naming the first rejected field by its path.

    Raises:
        InvalidParameterError: If a field is unknown, missing or of the wrong type.
    """
    try:
        return model.model_validate(document)
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False)[0]
        field = _path(first["loc"]) or BODY_PARAMETER
        match first["type"]:
            case "extra_forbidden":
                message = f"{field} is not a field of this request."
            case "missing":
                message = f"{field} is required."
            case _:
                message = f"{field} is invalid: {first['msg']}."
        raise InvalidParameterError(message, parameters=(field,)) from None


__all__ = [
    "BODY_PARAMETER",
    "JSON_MEDIA_TYPE",
    "MAX_REQUEST_BODY_BYTES",
    "AddEntriesRequest",
    "AnalysisRequest",
    "ClientRegistrationRequest",
    "ClientScopesRequest",
    "CreateGroupRequest",
    "GroupListeningRequest",
    "JoinGroupRequest",
    "PairingHelloRequest",
    "PortfolioAnalysisRequest",
    "RefreshEntryRequest",
    "RefreshRequest",
    "RemoveMethodRequest",
    "RemoveTickersRequest",
    "RequestBody",
    "UserRequest",
    "WatchlistNameRequest",
    "WorkspaceRequest",
    "read_body",
    "read_json_object",
    "read_request",
]
