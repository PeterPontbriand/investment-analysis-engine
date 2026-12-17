"""The diagnostic report: what a person attaches to a problem report, made on request and never sent.

The report holds the versions, the workspaces, the state of the user's own database, what the running service reports
and the last lines of the engine's log. It holds no token, user name or email address: the log is read through
:func:`scrub`, and a folder under the user's home folder is written with ``~``. Nothing here reaches the network.
"""

import platform
import re
import sys
from collections import deque
from collections.abc import Iterable
from pathlib import Path
from typing import Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database_care import (
    build_database_status_document,
    database_status,
    engine_version,
)
from investment_analysis_engine.application.service import read_credential
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import LOG_FILE_NAME
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.workspace_documents.service import (
    DiagnosticReportDocument,
    DiagnosticWorkspaceDocument,
    EngineStatusDocument,
)

LOG_LINES_LIMIT: Final = 1000
"""The most log lines a report holds: the last ones."""

TOKEN_MASK: Final = "[token removed]"
"""What replaces a bearer token or the administrator credential in a log line."""

NAME_MASK: Final = "[name removed]"
"""What replaces a user's name in a log line."""

EMAIL_MASK: Final = "[email removed]"
"""What replaces an email address in a log line."""

_BEARER: Final = re.compile(r"(?i)\bbearer\s+\S+")
_EMAIL: Final = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
_MIN_NAME_LENGTH: Final = 2


def scrub(line: str, *, credential: str | None, names: Iterable[str]) -> str:
    """Return ``line`` with every bearer token, the administrator credential, every user name and every email removed.

    Args:
        line: One line of the log.
        credential: The service's administrator credential, or ``None`` when there is none.
        names: The users' names, each matched whole and without regard to case.
    """
    cleaned = _BEARER.sub(f"Bearer {TOKEN_MASK}", line)
    if credential:
        cleaned = cleaned.replace(credential, TOKEN_MASK)
    cleaned = _EMAIL.sub(EMAIL_MASK, cleaned)
    for name in names:
        if len(name) >= _MIN_NAME_LENGTH:
            cleaned = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", NAME_MASK, cleaned, flags=re.IGNORECASE)
    return cleaned


def shorten_home(path: Path | str) -> str:
    """Return ``path`` with the user's home folder written as ``~``, so the report does not hold the user's login."""
    text = str(path)
    home = str(Path.home())
    return "~" + text[len(home) :] if home and text.startswith(home) else text


def log_tail(log_file: Path, limit: int = LOG_LINES_LIMIT) -> tuple[str, ...]:
    """Return the last ``limit`` lines of ``log_file``, oldest first; none when the file cannot be read."""
    try:
        with log_file.open(encoding="utf-8", errors="replace") as handle:
            return tuple(line.rstrip("\r\n") for line in deque(handle, maxlen=limit))
    except OSError:
        return ()


def build_diagnostic_report(
    context: ApplicationContext, user_id: UUID, service: EngineStatusDocument | None
) -> DiagnosticReportDocument:
    """Make the diagnostic report for the user ``user_id``.

    Args:
        context: What the operation reads: the settings and the user's own database.
        user_id: The user whose workspaces the report lists.
        service: What the running service reports about itself, or ``None`` when no service answered.

    Raises:
        ServiceStoreUnreadableError: If the service store cannot be read.
    """
    settings = context.settings
    store = load_store(settings.config_dir)
    try:
        database = build_database_status_document(database_status(context))
        problem = None
    except DatabaseError as exc:
        database = None
        problem = exc.reason.value
    names = tuple(user.name for user in store.users if user.name)
    credential = read_credential(settings.config_dir)
    lines = tuple(
        scrub(line, credential=credential, names=names) for line in log_tail(settings.log_dir / LOG_FILE_NAME)
    )
    return DiagnosticReportDocument(
        generated_at=utc_now(),
        engine_version=engine_version(),
        python_version=sys.version.split()[0],
        platform=f"{platform.system()} {platform.release()} {platform.machine()}",
        settings_folder=shorten_home(settings.config_dir),
        data_folder=shorten_home(settings.data_dir),
        log_folder=shorten_home(settings.log_dir),
        service=service,
        workspaces=tuple(
            DiagnosticWorkspaceDocument(name=entry.name, kind=entry.kind.value)
            for entry in store.workspaces_of(user_id)
        ),
        database=database,
        database_problem=problem,
        log_lines=lines,
    )


__all__ = [
    "EMAIL_MASK",
    "LOG_LINES_LIMIT",
    "NAME_MASK",
    "TOKEN_MASK",
    "build_diagnostic_report",
    "log_tail",
    "scrub",
    "shorten_home",
]
