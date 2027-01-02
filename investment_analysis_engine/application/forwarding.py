"""Sending a request of an app on this computer to the Engine host, over the Suite link.

The link answers for another computer at an address on this one. :class:`HostForwarder` asks the link for that address
once, keeps it, and asks again when it stops working. It never turns to this computer's own data: a request that cannot
reach the host fails.
"""

import http.client
import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar, Final

from investment_analysis_engine.application.host_connection import Connection, active_connection, failover_headers
from investment_analysis_engine.application.link import LinkError, OpenedAddress, open_engine
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode

FORWARD_TIMEOUT_SECONDS: Final = 300.0
"""How long a forwarded request may wait for the host's answer; an analysis can ask slow data sources."""

PROBE_TIMEOUT_SECONDS: Final = 5.0
"""How long a question about the host itself may wait, so that a status answer stays quick."""

_ATTEMPTS: Final = 2


class HostNotReachedError(RuntimeError):
    """The Engine host did not answer, or no longer accepts this computer."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.HOST_UNREACHABLE


@dataclass(frozen=True)
class HostReply:
    """What the Engine host answered: its status, its headers and its body, unread."""

    status: int
    headers: Mapping[str, str]
    body: bytes


class HostForwarder:
    """Sends requests to the Engine host that this computer's apps use."""

    def __init__(self, settings: ProjectSettings) -> None:
        """Keep the settings that name the connection file and the link program."""
        self._settings = settings
        self._lock = threading.Lock()
        self._addresses: dict[str, OpenedAddress] = {}

    def target(self) -> Connection | None:
        """Return the Engine host the apps use, or ``None`` when they use this computer's own data.

        Raises:
            BackupCopyError: If the connection file exists but cannot be read.
        """
        return active_connection(self._settings.config_dir)

    def send(  # noqa: PLR0913 - the parts of one request
        self,
        connection: Connection,
        method: str,
        target: str,
        headers: Mapping[str, str],
        body: bytes | None = None,
        *,
        timeout: float = FORWARD_TIMEOUT_SECONDS,
    ) -> HostReply:
        """Send one request and return the host's answer, whatever its status.

        A request is sent a second time only when that cannot run it twice: the connection could not be made, the host
        refused the address as not its own, or the request is a ``GET``.

        Raises:
            HostNotReachedError: If the host does not answer or does not accept this computer's credential.
        """
        name = connection.engine_name
        for attempt in range(1, _ATTEMPTS + 1):
            last = attempt == _ATTEMPTS
            address = self._address(connection)
            host, _, port = address.address.rpartition(":")
            link = http.client.HTTPConnection(host, int(port), timeout=timeout)
            sent = False
            try:
                link.connect()
                sent = True
                link.request(
                    method,
                    target,
                    body=body,
                    headers={
                        **headers,
                        **failover_headers(connection),
                        "Host": address.host,
                        "Authorization": f"Bearer {connection.credential}",
                    },
                )
                response = link.getresponse()
                reply = HostReply(response.status, dict(response.headers.items()), response.read())
            except (OSError, http.client.HTTPException, ValueError) as exc:
                self._forget(connection)
                if not last and (not sent or (method == "GET" and not isinstance(exc, TimeoutError))):
                    continue
                raise HostNotReachedError(_unreachable(name)) from exc
            finally:
                link.close()
            if reply.status == http.HTTPStatus.BAD_REQUEST and _reason_code(reply) == "host_not_allowed":
                self._forget(connection)
                if not last:
                    continue
                raise HostNotReachedError(_unreachable(name))
            if reply.status == http.HTTPStatus.UNAUTHORIZED:
                raise HostNotReachedError(
                    f"{name} does not accept this computer. It may no longer be the Engine host, or it removed this "
                    f"computer. Connect again with `ian host use {connection.host}`, or use this computer's own data "
                    "with `ian host use --this-computer`."
                )
            return reply
        raise HostNotReachedError(_unreachable(name))

    def _address(self, connection: Connection) -> OpenedAddress:
        with self._lock:
            known = self._addresses.get(connection.host)
            if known is None:
                try:
                    known = open_engine(self._settings, connection.host)
                except LinkError as exc:
                    raise HostNotReachedError(f"{_unreachable(connection.engine_name)} {exc}") from exc
                self._addresses[connection.host] = known
            return known

    def _forget(self, connection: Connection) -> None:
        with self._lock:
            self._addresses.pop(connection.host, None)


def _unreachable(name: str) -> str:
    return (
        f"The Engine host {name} did not answer. Check that it is on and on this network, or use this computer's own "
        "data with `ian host use --this-computer`."
    )


def _reason_code(reply: HostReply) -> str | None:
    try:
        return str(json.loads(reply.body)["reason_code"])
    except (ValueError, KeyError, TypeError):
        return None


__all__ = [
    "FORWARD_TIMEOUT_SECONDS",
    "PROBE_TIMEOUT_SECONDS",
    "HostForwarder",
    "HostNotReachedError",
    "HostReply",
]
