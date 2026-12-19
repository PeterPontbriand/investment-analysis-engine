"""The maintenance report that ``ian db status`` and ``ian db upgrade`` write with ``--json``.

It is an inspection report, not a failure document: ``status`` says whether the operation ran, not
whether the database is ready, so ``db status`` on a database that needs upgrading reports
``"success"``. It shares the failure envelope's names for the stable code (``reason_code``) and the
message (``reason``), and its codes are drawn from the same vocabulary. Like the envelope it carries
facts and no instructions.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT


class DatabaseMaintenanceReport(BaseModel):
    """Versioned maintenance evidence independent of analysis-result documents.

    Version 2 renamed the stable code from ``reason`` to ``reason_code`` and the message from
    ``message`` to ``reason``. A reader of version 1 that branches on ``reason`` would silently read a
    message, so check ``schema_version`` first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    command: Literal["db status", "db upgrade"] = Field(
        description="The command that wrote the report: `db status` or `db upgrade`."
    )
    status: Literal["success", "error"] = Field(description="Whether the operation ran, not whether it succeeded.")
    database_path: str | None = Field(
        description=("The path of the database file, as the platform writes a path; null when none was found.")
    )
    state: str | None = Field(
        description=(
            "The state of the database, such as `ready` or `upgrade_required`; null when it could not be read."
        )
    )
    current_revision: str | None = Field(
        description="The revision of the database's layout; null when the database has none."
    )
    expected_revision: str | None = Field(
        description="The revision of the layout this engine needs; null when it could not be found."
    )
    reason_code: FailureReasonCode | None = Field(description="The stable code, or null when there is none.")
    reason: str = Field(description="A message for people; not stable.")
    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
