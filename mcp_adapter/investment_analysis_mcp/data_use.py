"""The data-use mode, and the removal of personal-use-only data from the engine's documents in the default mode.

The engine marks the license classes of the provider data in each document: part by part in a strategy document, cell
by cell in the run overview and the runs comparison, and as a whole in a text or a profile. In the mode ``withhold``,
the default, the adapter replaces each value marked ``personal_use_only`` with null and says which ones it replaced. A
document marked ``personal_use_only`` as a whole, with no part to remove, is not answered at all. In the mode ``share``
the adapter passes every document unchanged.

The mode is the person's choice, kept in ``settings.json`` in the adapter's settings folder. Only ``ian-mcp data-use``
changes it; no tool can, so a model cannot. A missing or unreadable file means ``withhold``.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from investment_analysis_mcp.private_files import read_text_or_none, write_private_file

SETTINGS_FILE_NAME: Final = "settings.json"
"""The file in the adapter's settings folder that keeps the data-use mode."""

SETTINGS_SCHEMA_VERSION: Final = 1
"""The shape version of the settings file."""

PERSONAL_USE_ONLY: Final = "personal_use_only"
"""The license class whose data the default mode withholds."""

MARKS_KEY: Final = "license_classes"
"""The key of the engine's license marks."""

PATH_SEPARATOR: Final = "."
"""The separator between a part and one of its fields in a marked key."""

CHANGE_HINT: Final = "The person can change this with `ian-mcp data-use share`."
"""How the person lets the adapter pass personal-use data."""


class DataUse(StrEnum):
    """What the adapter does with data whose terms allow personal use only."""

    WITHHOLD = "withhold"
    """Remove it from each answer. The default."""

    SHARE = "share"
    """Pass it unchanged, for a model on the person's own computers, or by the person's choice."""


def read_data_use(folder: Path) -> DataUse:
    """Return the mode kept in ``folder``; ``withhold`` when no file, or no valid mode, is there."""
    text = read_text_or_none(folder / SETTINGS_FILE_NAME)
    if text is None:
        return DataUse.WITHHOLD
    try:
        document = json.loads(text)
    except ValueError:
        return DataUse.WITHHOLD
    if not isinstance(document, dict) or document.get("schema_version") != SETTINGS_SCHEMA_VERSION:
        return DataUse.WITHHOLD
    value = document.get("data_use")
    return DataUse(value) if value in {mode.value for mode in DataUse} else DataUse.WITHHOLD


def write_data_use(folder: Path, mode: DataUse) -> None:
    """Keep ``mode`` in ``folder``, readable only by the user."""
    document = {"schema_version": SETTINGS_SCHEMA_VERSION, "data_use": mode.value}
    write_private_file(folder / SETTINGS_FILE_NAME, json.dumps(document, indent=2, ensure_ascii=False) + "\n")


@dataclass
class Withholding:
    """The result of removing personal-use data from one document.

    Attributes:
        document: The document with each personal-use value replaced by null; ``None`` when the whole document is
            personal-use data.
        withheld: The JSON paths of the values that were replaced, in document order.
    """

    document: Any
    withheld: list[str] = field(default_factory=list)


def _is_marks(value: object) -> bool:
    """Return whether ``value`` is a document's or a part's marks: a ``document`` list and a ``parts`` map."""
    return isinstance(value, dict) and isinstance(value.get("document"), list) and isinstance(value.get("parts"), dict)


def _personal(classes: object) -> bool:
    return isinstance(classes, list) and PERSONAL_USE_ONLY in classes


def _marked_below(node: Any) -> bool:  # noqa: ANN401 - any parsed JSON value
    """Return whether a value inside ``node`` carries marks of its own, such as the cells of a headline."""
    return any(
        (isinstance(child, dict) and MARKS_KEY in child) or _marked_below(child) for _, child, _ in _children(node)
    )


def _withhold_marked(node: dict[str, Any], marks: dict[str, Any], path: str, withheld: list[str]) -> bool:
    """Replace each marked part of ``node`` that holds personal-use data; return whether the whole node must go.

    A part whose values carry marks of their own is left to those finer marks, so that only its personal-use values
    go. The whole node goes when its marks name personal-use data that no listed part and no finer mark holds.
    """
    covered = False
    for key, classes in marks["parts"].items():
        if not _personal(classes):
            continue
        covered = True
        part, _, name = str(key).partition(PATH_SEPARATOR)
        if name and isinstance(node.get(part), dict) and name in node[part]:
            node[part][name] = None
        elif not name and part in node:
            if _marked_below(node[part]):
                continue
            node[part] = None
        withheld.append(f"{path}.{key}")
    return _personal(marks["document"]) and not covered and not _marked_below(node)


def _children(node: Any) -> Iterator[tuple[str, Any, Any]]:  # noqa: ANN401 - any parsed JSON value
    """Yield each child of a parsed JSON value with its key and the container that holds it."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key != MARKS_KEY:
                yield str(key), value, node
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield str(index), value, node


def _walk(node: Any, path: str, withheld: list[str]) -> bool:  # noqa: ANN401 - any parsed JSON value
    """Remove personal-use data under ``node``; return whether ``node`` itself must be replaced by null."""
    if isinstance(node, dict):
        marks = node.get(MARKS_KEY)
        if isinstance(marks, dict) and _is_marks(marks) and _withhold_marked(node, marks, path, withheld):
            return True
        if isinstance(marks, list) and _personal(marks) and "value" in node:
            node["value"] = None
            withheld.append(f"{path}.value")
    for key, child, container in list(_children(node)):
        child_path = f"{path}[{key}]" if isinstance(container, list) else f"{path}.{key}"
        if _walk(child, child_path, withheld):
            withheld.append(child_path)
            container[int(key) if isinstance(container, list) else key] = None
    return False


def withhold_personal_use(document: Any) -> Withholding:  # noqa: ANN401 - any parsed JSON document
    """Return ``document`` with every value marked ``personal_use_only`` replaced by null, and where they were.

    ``document`` is changed in place. A document marked ``personal_use_only`` as a whole, with no listed part, gives a
    result whose ``document`` is ``None``.
    """
    withheld: list[str] = []
    if _walk(document, "$", withheld):
        return Withholding(document=None, withheld=["$"])
    return Withholding(document=document, withheld=withheld)


__all__ = [
    "CHANGE_HINT",
    "PERSONAL_USE_ONLY",
    "SETTINGS_FILE_NAME",
    "DataUse",
    "Withholding",
    "read_data_use",
    "withhold_personal_use",
    "write_data_use",
]
