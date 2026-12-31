"""Answering an app's request with the Engine host's data, while this computer uses an Engine host.

Which computer answers each operation is in :mod:`~investment_analysis_engine.application.operation_targets`. A request
that names a sample workspace of this computer is answered here, since sample workspaces stay on their computer.
"""

import json
import logging
import re
from collections.abc import Mapping
from typing import Final
from urllib.parse import quote

from starlette.requests import Request
from starlette.responses import Response

from investment_analysis_engine.api.client_header import CLIENT_HEADER
from investment_analysis_engine.api.forwarded_headers import APP_NAME_HEADER, APP_SCOPES_HEADER
from investment_analysis_engine.api.responses import document_response
from investment_analysis_engine.api.routes import RouteSpec
from investment_analysis_engine.api.workspace_header import (
    WORKSPACE_HEADER,
    WORKSPACE_KIND_HEADER,
    record_workspace,
)
from investment_analysis_engine.application.backup_copies import BackupCopyError
from investment_analysis_engine.application.clients import Caller
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.forwarding import (
    PROBE_TIMEOUT_SECONDS,
    HostForwarder,
    HostNotReachedError,
    HostReply,
)
from investment_analysis_engine.application.host_connection import Connection, read_connection
from investment_analysis_engine.application.operation_targets import (
    FORWARDED_OPERATIONS,
    HOST_ONLY_OPERATIONS,
    MERGED_OPERATIONS,
    USER_OPERATIONS,
)
from investment_analysis_engine.application.sample_documents import build_workspaces_document
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.workspaces import workspace_status
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind
from investment_analysis_engine.workspace_documents.engine_host import EngineConnectionDocument
from investment_analysis_engine.workspace_documents.sample_workspace import WorkspacesDocument

logger = logging.getLogger(__name__)

_REQUEST_HEADERS: Final = ("Content-Type", "Accept-Language", WORKSPACE_HEADER, CLIENT_HEADER)
_REPLY_HEADERS: Final = ("content-type", "content-language", "location")
_VERSION: Final = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def answers_here(context: ApplicationContext, caller: Caller, route: RouteSpec, workspace: str | None) -> bool:
    """Return whether a request that may be forwarded names a sample workspace of this computer."""
    if workspace is None or route.operation_id in USER_OPERATIONS:
        return False
    entry = load_store(context.settings.config_dir).workspace(caller.user_id, workspace)
    return entry is not None and entry.kind is WorkspaceKind.SAMPLE


def host_target(forwarder: HostForwarder | None, route: RouteSpec, caller: Caller) -> Connection | None:
    """Return the Engine host that takes part in this request, or ``None`` when this computer answers it alone.

    Raises:
        BackupCopyError: If the connection file exists but cannot be read.
    """
    if forwarder is None or caller.computer is not None or caller.operations is not None:
        return None
    if route.operation_id not in FORWARDED_OPERATIONS | HOST_ONLY_OPERATIONS | MERGED_OPERATIONS:
        return None
    return forwarder.target()


def forwarded_response(  # noqa: PLR0913, PLR0917 - the parts of one request
    forwarder: HostForwarder,
    connection: Connection,
    context: ApplicationContext,
    route: RouteSpec,
    request: Request,
    caller: Caller,
    body: bytes | None,
) -> Response:
    """Return the answer to a request that the Engine host takes part in.

    Raises:
        HostNotReachedError: If the host does not answer.
    """
    headers = {name: request.headers[name] for name in _REQUEST_HEADERS if name in request.headers}
    headers[APP_NAME_HEADER] = quote(caller.name, safe=" ")
    headers[APP_SCOPES_HEADER] = " ".join(sorted(scope.value for scope in caller.scopes))
    if route.operation_id in MERGED_OPERATIONS:
        headers.pop(WORKSPACE_HEADER, None)
    target = request.scope["raw_path"].decode("ascii")
    if request.url.query:
        target = f"{target}?{request.url.query}"
    reply = forwarder.send(connection, request.method, target, headers, body)
    if route.operation_id in MERGED_OPERATIONS and reply.status == route.success_status:
        return document_response(_merged_workspaces(context, caller, reply))
    return _relayed(request, reply)


def _merged_workspaces(context: ApplicationContext, caller: Caller, reply: HostReply) -> WorkspacesDocument:
    """Return the host's own workspaces together with this computer's sample workspaces."""
    hosted = WorkspacesDocument.model_validate_json(reply.body)
    here = build_workspaces_document(workspace_status(context, caller.user_id))
    items = [item for item in hosted.items if item.kind == WorkspaceKind.USER.value]
    items += [item for item in here.items if item.kind == WorkspaceKind.SAMPLE.value]
    return here.model_copy(update={"items": tuple(items)})


def _relayed(request: Request, reply: HostReply) -> Response:
    """Return the host's answer as this server's own."""
    found = {name.lower(): value for name, value in reply.headers.items()}
    headers = {"Cache-Control": "no-store"}
    headers.update({name: found[name] for name in _REPLY_HEADERS if name in found})
    workspace = found.get(WORKSPACE_HEADER.lower())
    kind = found.get(WORKSPACE_KIND_HEADER.lower())
    if workspace is not None and kind in {item.value for item in WorkspaceKind}:
        record_workspace(request.scope, workspace, WorkspaceKind(kind))
    return Response(reply.body, status_code=reply.status, headers=headers)


def connection_document(
    forwarder: HostForwarder | None, context: ApplicationContext, engine_version: str
) -> tuple[EngineConnectionDocument | None, Mapping[str, object]]:
    """Return the state of the connection to an Engine host, and the host's description when it uses the host.

    The description is empty unless the state is ``configured_host``. The document is ``None`` when this computer is
    connected to no Engine host, or when the connection cannot be read.
    """
    if forwarder is None:
        return None, {}
    try:
        connection = read_connection(context.settings.config_dir)
    except BackupCopyError as exc:
        logger.warning("%s", exc)
        return None, {}
    if connection is None:
        return None, {}
    state: str = "local"
    described: Mapping[str, object] = {}
    if connection.active:
        state, described = _asked_the_host(forwarder, connection)
    version = str(described["engine_version"]) if described else None
    document = EngineConnectionDocument(
        state=state,
        engine_name=connection.engine_name,
        host_engine_version=version,
        host_engine_older=version is not None and _is_older(version, engine_version),
    )
    return document, described


def _asked_the_host(forwarder: HostForwarder, connection: Connection) -> tuple[str, Mapping[str, object]]:
    """Return the state of a host the apps use, and its description when it answered."""
    try:
        reply = forwarder.send(connection, "GET", "/v1/info", {}, timeout=PROBE_TIMEOUT_SECONDS)
        described = json.loads(reply.body)
        if reply.status == 200 and "engine_version" in described:  # noqa: PLR2004 - HTTP OK
            return "configured_host", described
    except (HostNotReachedError, ValueError, TypeError) as exc:
        logger.warning("The Engine host could not describe itself: %s", exc)
    return "host_unreachable", {}


def _is_older(version: str, than: str) -> bool:
    found, wanted = _VERSION.match(version), _VERSION.match(than)
    if found is None or wanted is None:
        return False
    return tuple(map(int, found.groups())) < tuple(map(int, wanted.groups()))


__all__ = [
    "answers_here",
    "connection_document",
    "forwarded_response",
    "host_target",
]
