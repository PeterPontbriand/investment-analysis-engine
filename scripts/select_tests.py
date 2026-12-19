"""Choose the test files that cover the files changed on the current branch.

The fast check (``scripts/run-quality-gates.sh --fast`` and ``-Fast``) runs only these tests. The pull
request's CI runs the whole suite, so this selection only has to find the tests a change most likely
breaks. The script prints one test file path per line, or the single word ``ALL`` when the change can
affect any test, or nothing when no test covers the change. It runs as ``python -m scripts.select_tests``.

A changed file selects:

* a changed test file: that file;
* a changed helper or data file under ``tests/``: each test file that names the helper's module;
* a changed ``conftest.py`` below ``tests/``: each test file in its folder;
* a changed Python module: each test file that names the module, or that names the module's package
  and the module's last name, plus the mirror file ``tests/<same path>/test_<name>.py``;
* any other changed file: each test file that names the file's base name.

A change to the dependency files, the pytest configuration, the root ``conftest.py`` or the wrapper
scripts selects ``ALL``, and so does a selection over ``MAXIMUM_FILES`` files.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Final

from scripts.repository_root import REPOSITORY_ROOT

ALL: Final[str] = "ALL"
MAXIMUM_FILES: Final[int] = 400
"""A selection over this many files is no faster than the whole suite, so it selects ``ALL``."""

ALL_TRIGGERS: Final[frozenset[str]] = frozenset(
    {
        "pyproject.toml",
        "uv.lock",
        "tests/conftest.py",
        "tests/__init__.py",
        "scripts/run-quality-gates.sh",
        "scripts/run-quality-gates.ps1",
    }
)
PACKAGE_ROOTS: Final[tuple[str, ...]] = ("investment_analysis_engine", "investment_analysis_mcp", "scripts", "launcher")


def dotted_name(path: str) -> str:
    """Return the dotted module name of a Python file path."""
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def mentions(text: str, name: str) -> bool:
    """Return whether the text contains the name as a whole word (dots and underscores count as word parts)."""
    return re.search(r"(?<![\w.])" + re.escape(name) + r"(?![\w])", text) is not None


def tests_for_module(path: str, tests: Mapping[str, str]) -> set[str]:
    """Return the test files that cover a changed Python module."""
    module = dotted_name(path)
    if module.endswith("__init__") or PurePosixPath(path).name == "__init__.py":
        package = module
        return {name for name, text in tests.items() if mentions(text, package)}
    package, _, stem = module.rpartition(".")
    found: set[str] = set()
    mirror = PurePosixPath("tests", *PurePosixPath(path).parts[1:]).with_name("test_" + PurePosixPath(path).name)
    for name, text in tests.items():
        by_package = bool(package) and mentions(text, package) and mentions(text, stem)
        if mentions(text, module) or by_package or name == mirror.as_posix():
            found.add(name)
    return found


def select(changed: Iterable[str], tests: Mapping[str, str]) -> list[str]:
    """Return the sorted test file paths for the changed paths, or ``[ALL]`` when everything must run."""
    selected: set[str] = set()
    for path in changed:
        if path in ALL_TRIGGERS:
            return [ALL]
        posix = PurePosixPath(path)
        if path.startswith("tests/"):
            if posix.name == "conftest.py":
                selected |= {name for name in tests if name.startswith(str(posix.parent) + "/")}
            elif posix.suffix == ".py" and posix.name.startswith("test_"):
                if path in tests:
                    selected.add(path)
            elif posix.suffix == ".py":
                selected |= {name for name, text in tests.items() if mentions(text, posix.stem)}
            else:
                selected |= {name for name, text in tests.items() if posix.name in text}
        elif posix.suffix == ".py" and posix.parts[0] in PACKAGE_ROOTS:
            selected |= tests_for_module(path, tests)
        elif posix.name:
            selected |= {name for name, text in tests.items() if posix.name in text}
    if len(selected) > MAXIMUM_FILES:
        return [ALL]
    return sorted(selected)


def read_tests(root: Path) -> dict[str, str]:
    """Return every test file below ``tests/`` as a posix path with its text."""
    found: dict[str, str] = {}
    for file in sorted((root / "tests").rglob("test_*.py")):
        found[file.relative_to(root).as_posix()] = file.read_text(encoding="utf-8", errors="replace")
    return found


def git_lines(root: Path, *args: str) -> list[str]:
    """Return the lines git prints for the arguments."""
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True, text=True)  # noqa: S603, S607
    return result.stdout.splitlines()


def changed_paths(root: Path) -> list[str]:
    """Return the paths changed against the merge base with origin/main, plus untracked files."""
    base = git_lines(root, "merge-base", "HEAD", "origin/main")[0]
    tracked = git_lines(root, "diff", "--name-only", base)
    untracked = git_lines(root, "ls-files", "--others", "--exclude-standard")
    return sorted({*tracked, *untracked})


def main(argv: Sequence[str]) -> int:
    """Print the selection for the repository that holds this script."""
    del argv
    root = REPOSITORY_ROOT
    for line in select(changed_paths(root), read_tests(root)):
        sys.stdout.write(line + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
