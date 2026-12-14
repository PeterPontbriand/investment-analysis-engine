"""The adapter's own client token, kept in a file that only the user may read.

``ian-mcp setup`` registers the adapter as a client of the engine service and writes the token the engine answers,
with the client's ID, to ``token.json`` in the adapter's settings folder. The engine keeps only a hash of the token, so
this file is the only copy.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from investment_analysis_mcp.private_files import read_text_or_none, write_private_file

TOKEN_FILE_NAME: Final = "token.json"
"""The adapter's token file, in its settings folder."""

TOKEN_FILE_VERSION: Final = 1
"""The shape version of the token file."""


@dataclass(frozen=True)
class StoredToken:
    """The adapter's registration with the engine service."""

    client_id: str
    token: str


class TokenFileError(Exception):
    """The token file exists but cannot be read as a token file."""


def read_token(adapter_folder: Path) -> StoredToken | None:
    """Return the stored registration, or ``None`` when the adapter has not been set up.

    Raises:
        TokenFileError: If the file is not a token file of a version this adapter reads.
    """
    text = read_text_or_none(adapter_folder / TOKEN_FILE_NAME)
    if text is None:
        return None
    try:
        document = json.loads(text)
        version = document["schema_version"]
        client_id = document["client_id"]
        token = document["token"]
    except (ValueError, KeyError, TypeError) as error:
        raise TokenFileError(f"{TOKEN_FILE_NAME} is not a token file: {error}") from None
    if version != TOKEN_FILE_VERSION or not isinstance(client_id, str) or not isinstance(token, str):
        raise TokenFileError(f"{TOKEN_FILE_NAME} is not a token file of version {TOKEN_FILE_VERSION}.")
    return StoredToken(client_id=client_id, token=token)


def write_token(adapter_folder: Path, stored: StoredToken) -> None:
    """Write the registration to the token file, replacing any earlier one."""
    document = {"schema_version": TOKEN_FILE_VERSION, "client_id": stored.client_id, "token": stored.token}
    write_private_file(adapter_folder / TOKEN_FILE_NAME, json.dumps(document, indent=2, ensure_ascii=False) + "\n")
