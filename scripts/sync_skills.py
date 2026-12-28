"""Keep the two agent skill folders equal, and check each skill against the project's rules.

``.agents/skills/`` is the source. ``.claude/skills/`` is a generated copy, written by this script, because the agents
that read project skills look in different folders. A symbolic link is not used, because a Windows checkout may not
create it. It uses no third-party package.

``uv run python -m scripts.sync_skills`` writes the generated folder. With ``--check`` it prints each difference and
the command that fixes it, and exits with 1 when there is one.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from scripts.repository_root import REPOSITORY_ROOT

SOURCE_FOLDER: Final = Path(".agents/skills")
GENERATED_FOLDER: Final = Path(".claude/skills")
FIX_COMMAND: Final = "uv run python -m scripts.sync_skills"
AUTHORITY_STATEMENT: Final = "This skill ranks below `AGENTS.md`; when they differ, follow `AGENTS.md`."
MAXIMUM_LINES: Final = 120
MAXIMUM_DESCRIPTION_LENGTH: Final = 200
_MATH_SYMBOLS: Final = frozenset("×÷≥≤≈√∑∏")
_FRONT_MATTER: Final = re.compile(r"\A---\n(?P<body>.*?)\n---\n", re.DOTALL)
_AGENTS_LINK: Final = re.compile(r"\]\((?:\.\./)+AGENTS\.md(?:#[^)]*)?\)")


def read_files(folder: Path) -> dict[str, bytes]:
    """Return every file below the folder as a posix path relative to it, with its bytes; empty if it is missing."""
    if not folder.is_dir():
        return {}
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()
    }


def differences(source: Mapping[str, bytes], generated: Mapping[str, bytes]) -> list[str]:
    """Return one line for each file that the generated copy lacks, adds or holds with other bytes."""
    found = [f"{GENERATED_FOLDER}/{name} is missing." for name in sorted(source.keys() - generated.keys())]
    found += [
        f"{GENERATED_FOLDER}/{name} is not in {SOURCE_FOLDER}." for name in sorted(generated.keys() - source.keys())
    ]
    found += [
        f"{GENERATED_FOLDER}/{name} differs from {SOURCE_FOLDER}/{name}."
        for name in sorted(source.keys() & generated.keys())
        if source[name] != generated[name]
    ]
    return found


def write_generated(root: Path) -> None:
    """Replace the generated folder below the root with a copy of the source folder."""
    target = root / GENERATED_FOLDER
    if target.exists():
        shutil.rmtree(target)
    source = root / SOURCE_FOLDER
    if source.is_dir():
        shutil.copytree(source, target)


def check_skill(folder_name: str, text: str) -> list[str]:
    """Return the findings for one ``SKILL.md``: a list of rule breaks, empty when the skill follows every rule."""
    findings: list[str] = []
    match = _FRONT_MATTER.match(text)
    fields: dict[str, str] = {}
    if match is None:
        findings.append("The file does not start with front matter between two --- lines.")
    else:
        for line in match.group("body").splitlines():
            key, separator, value = line.partition(":")
            if separator:
                fields[key.strip()] = value.strip()
    if match is not None and fields.get("name") != folder_name:
        findings.append(f"The front matter name must be the folder name {folder_name!r}.")
    description = fields.get("description", "")
    if match is not None and not description:
        findings.append("The front matter has no description.")
    if len(description) > MAXIMUM_DESCRIPTION_LENGTH:
        findings.append(f"The description is {len(description)} characters; the most is {MAXIMUM_DESCRIPTION_LENGTH}.")
    lines = text.splitlines()
    if len(lines) > MAXIMUM_LINES:
        findings.append(f"The skill has {len(lines)} lines; the most is {MAXIMUM_LINES}.")
    if AUTHORITY_STATEMENT not in text:
        findings.append(f"The skill lacks the authority statement: {AUTHORITY_STATEMENT}")
    if _AGENTS_LINK.search(text) is None:
        findings.append("The skill has no relative link to AGENTS.md.")
    for number, line in enumerate(lines, start=1):
        if _MATH_SYMBOLS & set(line) or " = " in line:
            findings.append(f"Line {number} looks like a formula; a skill states no financial rule.")
    return findings


def check_repository(root: Path) -> list[str]:
    """Return every finding for the repository below the root: copy differences, then rule breaks of each skill."""
    source = read_files(root / SOURCE_FOLDER)
    found = differences(source, read_files(root / GENERATED_FOLDER))
    for name, content in sorted(source.items()):
        parts = name.split("/")
        if len(parts) == 2 and parts[1] == "SKILL.md":
            found += [
                f"{SOURCE_FOLDER}/{name}: {finding}" for finding in check_skill(parts[0], content.decode("utf-8"))
            ]
    return found


def main(arguments: Sequence[str] | None = None) -> int:
    """Write the generated folder, or with ``--check`` report findings; return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="report differences and rule breaks; write nothing")
    options = parser.parse_args(arguments)
    if not options.check:
        write_generated(REPOSITORY_ROOT)
        print(f"sync_skills: wrote {GENERATED_FOLDER} from {SOURCE_FOLDER}.")
        return 0
    findings = check_repository(REPOSITORY_ROOT)
    for finding in findings:
        print(finding)
    if findings:
        print(
            f"sync_skills: {len(findings)} finding(s). Run `{FIX_COMMAND}` to rewrite {GENERATED_FOLDER}.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
