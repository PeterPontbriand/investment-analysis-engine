"""Check the bundled sample offline: that it is intact, current, small enough and not too old.

Run it from the repository root::

    uv run python -m scripts.check_sample [--max-age-days N]

It checks, in order, that the bundled file and its description exist and agree (the file's SHA-256 is the one the
description records), that its definition version is the engine's ``SAMPLE_DEFINITION_VERSION``, that it is no larger
than ``MAX_BUNDLE_BYTES`` and, when ``--max-age-days`` is given, that the date it was prepared is no more than that many
days ago. It prints one line per problem and exits 1 when there is any. The release workflow runs it with 180 days, and
a scheduled workflow with 120 days, so the sample is refreshed by ``python -m scripts.build_sample`` before it is stale.
It reads only the repository and never uses the network.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.data.repositories import workspaces as bundle_files

REFRESH_HINT = "Prepare it again with `uv run python -m scripts.build_sample` and commit the two files it writes."


def problems(*, today: date, max_age_days: int | None, directory: Path | None = None) -> list[str]:
    """Return what is wrong with the bundled sample, one sentence each; an empty list means it is fit to ship.

    Args:
        today: The date to measure the sample's age against.
        max_age_days: The oldest the sample may be, in days; ``None`` skips the age check.
        directory: The folder that holds the bundle; the package's own by default.
    """
    folder = bundle_files.BUNDLE_DIRECTORY if directory is None else directory
    database = folder / bundle_files.BUNDLE_DATABASE_NAME
    found: list[str] = []
    if database.is_file() and database.stat().st_size > bundle_files.MAX_BUNDLE_BYTES:
        found.append(f"The bundled sample is larger than {bundle_files.MAX_BUNDLE_BYTES} bytes.")
    bundled = bundle_files.bundled_sample(folder)
    if not bundled.available or bundled.built_on is None:
        found.append(f"The bundled sample is missing or damaged. {REFRESH_HINT}")
        return found
    if bundled.definition_version != SAMPLE_DEFINITION_VERSION:
        found.append(
            f"The bundled sample was prepared from definition version {bundled.definition_version}; "
            f"the engine's is {SAMPLE_DEFINITION_VERSION}. {REFRESH_HINT}"
        )
    if max_age_days is not None and (today - bundled.built_on).days > max_age_days:
        found.append(
            f"The bundled sample was prepared on {bundled.built_on}, more than {max_age_days} days before {today}. "
            f"{REFRESH_HINT}"
        )
    return found


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check; return 0 when the sample is fit to ship and 1 otherwise."""
    parser = argparse.ArgumentParser(prog="python -m scripts.check_sample", description=__doc__.splitlines()[0])
    parser.add_argument("--max-age-days", type=int, default=None, help="fail when the sample is older than this")
    arguments = parser.parse_args(argv)
    found = problems(today=date.today(), max_age_days=arguments.max_age_days)
    for line in found:
        print(f"check_sample: {line}")
    if not found:
        print("check_sample: the bundled sample is intact and current.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
