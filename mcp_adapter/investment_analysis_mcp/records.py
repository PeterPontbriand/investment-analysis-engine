"""Whether an MCP host may see the investor's own records: watchlists, saved runs and portfolio analyses.

Those records show the companies that interest the investor and, in a portfolio analysis, the holdings with their
values and weights. A host may send what it reads to a cloud model, so the adapter offers no tool that reads or
returns them until the investor turns them on. The setting is separate from the data-use mode, which is about the
data providers' terms.

The setting is kept in ``records.json`` in the adapter's settings folder. Only ``ian-mcp records`` changes it; no
tool can, so a model cannot. A missing or unreadable file means ``hide``.
"""

import json
from enum import StrEnum
from pathlib import Path
from typing import Final

from investment_analysis_mcp.private_files import read_text_or_none, write_private_file

RECORDS_FILE_NAME: Final = "records.json"
"""The file in the adapter's settings folder that keeps the setting."""

RECORDS_SCHEMA_VERSION: Final = 1
"""The shape version of the records file."""

RECORDS_HINT: Final = "The person can change this with `ian-mcp records share`."
"""How the person lets an MCP host see their records."""


class RecordsAccess(StrEnum):
    """Whether the adapter offers the tools that read or return the investor's own records."""

    HIDE = "hide"
    """Offer none of them. The default."""

    SHARE = "share"
    """Offer them, as the adapter's scopes allow."""


def read_records_access(folder: Path) -> RecordsAccess:
    """Return the setting kept in ``folder``; ``hide`` when no file, or no valid setting, is there."""
    text = read_text_or_none(folder / RECORDS_FILE_NAME)
    if text is None:
        return RecordsAccess.HIDE
    try:
        document = json.loads(text)
    except ValueError:
        return RecordsAccess.HIDE
    if not isinstance(document, dict) or document.get("schema_version") != RECORDS_SCHEMA_VERSION:
        return RecordsAccess.HIDE
    value = document.get("records")
    return RecordsAccess(value) if value in {access.value for access in RecordsAccess} else RecordsAccess.HIDE


def write_records_access(folder: Path, access: RecordsAccess) -> None:
    """Keep ``access`` in ``folder``, readable only by the user."""
    document = {"schema_version": RECORDS_SCHEMA_VERSION, "records": access.value}
    write_private_file(folder / RECORDS_FILE_NAME, json.dumps(document, indent=2, ensure_ascii=False) + "\n")
