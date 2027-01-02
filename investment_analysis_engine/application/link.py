"""The Suite link, as the engine uses it: the ``ian-link`` program with its JSON output.

The link pairs computers and passes connections between them; the engine opens no network port. A computer that is the
Engine host shares its service port under the name :data:`SERVICE_NAME`. Another computer opens that name on the host
and gets an address on its own computer that leads there.
"""

import json
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode

SERVICE_NAME: Final = "engine"
"""The name under which an Engine host shares its service."""

PROGRAM_NAME: Final = "ian-link"
"""The link's program, looked for on the program path when no setting names it."""

COMMAND_TIMEOUT_SECONDS: Final = 30.0
"""How long one link command may take."""


class LinkError(RuntimeError):
    """The Suite link could not do what the engine asked."""

    reason_code = FailureReasonCode.CONFIGURATION_ERROR


@dataclass(frozen=True)
class OpenedAddress:
    """Where the engine of another computer answers on this one.

    Attributes:
        address: The ``address:port`` to connect to.
        host: The ``Host`` header to send, which names the other engine's own address.
        reached: Whether the other computer answered.
    """

    address: str
    host: str
    reached: bool


def _program(settings: ProjectSettings) -> str:
    found = settings.link_program or shutil.which(PROGRAM_NAME)
    if found is None:
        raise LinkError(
            "Investment Analysis Link is not installed: the program ian-link is not on the program path. "
            "Install it, or set IAN_LINK_PROGRAM to it."
        )
    return found


def _run(settings: ProjectSettings, *arguments: str) -> Mapping[str, object]:
    """Run one link command and return the reply it printed.

    Raises:
        LinkError: If the program is missing, does not answer, or reports a failure.
    """
    program = _program(settings)
    try:
        finished = subprocess.run(  # noqa: S603 - the program is the link's own, with fixed arguments
            [program, *arguments, "--json"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LinkError("Investment Analysis Link could not be run.") from exc
    try:
        reply = json.loads(finished.stdout.strip().splitlines()[-1])
        kind = reply["reply"]
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        raise LinkError("Investment Analysis Link gave an answer that could not be read.") from exc
    if kind == "failed" or finished.returncode != 0:
        raise LinkError(f"Investment Analysis Link: {reply.get('message', 'the command failed.')}")
    return dict(reply)


def share(settings: ProjectSettings, port: int) -> None:
    """Let the user's other computers use the engine service that listens on ``port``.

    Raises:
        LinkError: If the link cannot do it.
    """
    _run(settings, "share", SERVICE_NAME, str(port))


def unshare(settings: ProjectSettings) -> None:
    """Stop offering the engine service to other computers.

    Raises:
        LinkError: If the link cannot do it.
    """
    _run(settings, "unshare", SERVICE_NAME)


def other_computers(settings: ProjectSettings) -> tuple[str, ...]:
    """Return the names of the paired computers, without this one.

    Raises:
        LinkError: If the link cannot be used.
    """
    reply = _run(settings, "list")
    try:
        listed = reply["computers"]
        assert isinstance(listed, list)
        return tuple(str(item["name"]) for item in listed if not item["this"])
    except (AssertionError, KeyError, TypeError) as exc:
        raise LinkError("Investment Analysis Link gave an answer that could not be read.") from exc


def open_engine(settings: ProjectSettings, computer: str) -> OpenedAddress:
    """Return where the engine of ``computer`` answers on this computer.

    Raises:
        LinkError: If the link cannot do it, for example because no paired computer has that name.
    """
    reply = _run(settings, "open", SERVICE_NAME, "--on", computer)
    try:
        return OpenedAddress(str(reply["address"]), str(reply["host"]), bool(reply.get("reached", True)))
    except KeyError as exc:
        raise LinkError("Investment Analysis Link gave an answer that could not be read.") from exc


__all__ = [
    "COMMAND_TIMEOUT_SECONDS",
    "PROGRAM_NAME",
    "SERVICE_NAME",
    "LinkError",
    "OpenedAddress",
    "open_engine",
    "other_computers",
    "share",
    "unshare",
]
