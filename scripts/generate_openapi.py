"""Generate the checked-in OpenAPI description of the local API, or check it for drift.

The description is OpenAPI 3.1, built by ``investment_analysis_engine.api.openapi`` from the API's route table with
every response declared for each status code. It is written to ``schemas/openapi.json`` with sorted keys, two-space
indent and a trailing line feed. The engine also serves it at ``GET /v1/openapi.json``. The drift test and the managed
quality gate compare these exact bytes with the file.

Usage, as a module from the repository root::

    uv run python -m scripts.generate_openapi          # write the description
    uv run python -m scripts.generate_openapi --check  # report a description that is missing or out of date

This is a developer script, not an ``ian`` command.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from investment_analysis_engine.api.openapi import openapi_text
from scripts.repository_root import REPOSITORY_ROOT

OPENAPI_FILE = REPOSITORY_ROOT / "schemas" / "openapi.json"


def openapi_gaps(path: Path = OPENAPI_FILE) -> list[str]:
    """Return a message when the description file is missing or differs from the regenerated text."""
    if path.is_file() and path.read_bytes() == openapi_text().encode("utf-8"):
        return []
    return ["schemas/openapi.json is missing or out of date; run uv run python -m scripts.generate_openapi"]


def write_openapi(path: Path = OPENAPI_FILE) -> bool:
    """Write the description, returning whether the file changed."""
    data = openapi_text().encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return True


def main(argv: Sequence[str] | None = None, *, path: Path = OPENAPI_FILE) -> int:
    """Write the description to ``path``, or with ``--check`` report drift and return 1 when there is any."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0] if __doc__ else None)
    parser.add_argument(
        "--check", action="store_true", help="Report a missing or out-of-date description; write nothing."
    )
    arguments = parser.parse_args(argv)
    if arguments.check:
        gaps = openapi_gaps(path)
        sys.stderr.write("".join(f"{gap}\n" for gap in gaps))
        return 1 if gaps else 0
    sys.stdout.write("wrote openapi.json\n" if write_openapi(path) else "openapi.json is current\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
