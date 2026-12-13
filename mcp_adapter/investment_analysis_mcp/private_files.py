"""Reading and writing the small files that only the user may read."""

import os
import secrets
from pathlib import Path
from typing import Final

PRIVATE_FILE_MODE: Final = 0o600
"""The permission bits of a file that only its owner may read and write."""


def write_private_file(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8 in one replace, readable only by the user."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def read_text_or_none(path: Path) -> str | None:
    """Return the stripped text of ``path``, or ``None`` when the file does not exist or is empty."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    return text or None
