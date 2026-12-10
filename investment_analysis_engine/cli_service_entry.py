"""The entry point of the start at login: set the carried folders, then run the engine's command line.

The operating system's start at login cannot set environment variables on every system, so the command it runs carries
the folder variables as leading ``--set NAME=VALUE`` options. They are set here, before the engine reads its settings,
and the rest of the arguments run as an ``ian`` command. Only the folder variables can be set this way.

A windowless interpreter (``pythonw.exe``) has no standard streams, so missing streams are pointed at the null device
before the engine writes anything; what the service reports goes to its log.
"""

import os
import sys
from collections.abc import Sequence

from investment_analysis_engine.application.login_start import CARRIED_VARIABLES, SET_OPTION

USAGE_EXIT_CODE = 2
"""The exit code of arguments this entry point refuses, as for any refused command line."""


def carried_variables(arguments: Sequence[str]) -> tuple[dict[str, str], list[str]]:
    """Split the leading ``--set NAME=VALUE`` options from the command, and return both.

    Raises:
        ValueError: If an option names a variable other than the carried folders, or has no ``=``.
    """
    variables: dict[str, str] = {}
    remaining = list(arguments)
    while len(remaining) >= 2 and remaining[0] == SET_OPTION:  # noqa: PLR2004 - the option and its value
        name, separator, value = remaining[1].partition("=")
        if not separator or name not in CARRIED_VARIABLES:
            raise ValueError(f"{SET_OPTION} accepts only {', '.join(CARRIED_VARIABLES)} as NAME=VALUE.")
        variables[name] = value
        remaining = remaining[2:]
    return variables, remaining


def _open_missing_streams() -> None:
    """Point a missing standard stream at the null device, as a windowless interpreter leaves all three missing."""
    if sys.stdin is None:
        sys.stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 - open for the life of the process
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - open for the life of the process
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - open for the life of the process


def run(arguments: Sequence[str]) -> None:
    """Set the carried folders from ``arguments``, then run the rest as an ``ian`` command."""
    _open_missing_streams()
    try:
        variables, command = carried_variables(arguments)
    except ValueError as error:
        sys.stderr.write(f"{error}\n")
        sys.exit(USAGE_EXIT_CODE)
    os.environ.update(variables)
    sys.argv = ["ian", *command]
    from investment_analysis_engine.main import main  # noqa: PLC0415 - settings are read on this import

    main()


if __name__ == "__main__":
    run(sys.argv[1:])
