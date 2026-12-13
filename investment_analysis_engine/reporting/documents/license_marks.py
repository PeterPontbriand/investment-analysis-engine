"""The license marks of a served document: which license classes the provider data in each part of it carries.

A client that passes a document on, such as an adapter that gives it to a model, needs to know which of its parts hold
data whose provider's terms allow personal use only. The engine never stores a class with a value
(:mod:`~investment_analysis_engine.data.license_classes`), so a document's marks are derived when it is served:

* **Own provider IDs.** A part that names the provider of a value it holds, under a ``provider_id``, ``provider`` or
  ``source`` key at any depth, carries that provider's class. An ID that names no data provider, such as a test
  fixture's, adds nothing. A failure, a provider check or a diagnostic names a provider without holding its data, so
  the walk does not enter the keys in :data:`FAILURE_KEYS`.
* **Declared derivations.** A part computed from other parts, or from a provider its document does not name, carries
  the classes of each source its strategy declares (:class:`LicenseDeclarations`). A source is another part, one field
  of another part (``part.field``) or a provider ID.

A part whose value is null or empty holds no data and has no marks. A mark never understates: a part is marked with a
class whenever a source it is declared from holds data of that class, even when the part does not use that value.

The marks are keyed by part, so that a client can remove the parts it may not pass on and keep the rest. A strategy may
mark the fields of one part separately (``part.field``) when the part mixes values of different origins, such as a
result that holds both a value computed from filings and a margin computed from a price.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final

from pydantic import BaseModel, Field

from investment_analysis_engine.data.license_classes import LICENSE_CLASSES, LicenseClass, license_class_of
from investment_analysis_engine.reporting.documents.shared_parts import DocumentPart

PROVIDER_ID_KEYS: Final[frozenset[str]] = frozenset({"provider_id", "provider", "source"})
"""The keys whose text value names the provider of the data beside it."""

FAILURE_KEYS: Final[frozenset[str]] = frozenset(
    {"provider_failure", "provider_check", "failure", "diagnostics", "input_failure"}
)
"""The keys that describe a failure or a check: they name a provider without holding its data."""

PATH_SEPARATOR: Final = "."
"""The separator between a part and one of its fields in a marked path or a declared source."""

LICENSE_CLASS_ORDER: Final[tuple[LicenseClass, ...]] = tuple(LicenseClass)
"""The order classes are listed in: the order :class:`LicenseClass` declares them."""


class LicenseClassesPart(DocumentPart):
    """The license classes of the provider data a document holds, for the whole document and for each part."""

    document: tuple[LicenseClass, ...] = Field(
        description=(
            "Every license class of the provider data anywhere in the document, in a fixed order; empty when the "
            "document holds no provider data. `personal_use_only` means that the provider's terms allow the data "
            "only for the person who fetched it, on that person's own devices."
        )
    )
    parts: dict[str, tuple[LicenseClass, ...]] = Field(
        description=(
            "The license classes of each part that holds provider data, keyed by the part's top-level key, or by "
            "`key.field` for a part whose fields are marked one by one. A part that holds no provider data is not "
            "listed. Empty when the document is marked only as a whole: then `document` covers all of it."
        )
    )


@dataclass(frozen=True)
class LicenseDeclarations:
    """What one document declares about the provider data in its top-level parts.

    Attributes:
        derived: The sources each marked path is computed from, keyed by ``part`` or ``part.field``. A source is a
            top-level key, ``key.field``, or a provider ID from the license table. An empty tuple says that the path
            carries only the provider IDs it names itself.
        no_provider_data: The top-level keys that hold no provider data: identifiers, codes, counts and settings.
        headline: The sources of each headline cell the strategy offers for the refresh table, keyed by the cell's
            key, in the same form as ``derived``.
    """

    derived: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    no_provider_data: frozenset[str] = frozenset()
    headline: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def ordered_classes(classes: Iterable[LicenseClass]) -> tuple[LicenseClass, ...]:
    """Return ``classes`` without repeats, in the order :class:`LicenseClass` declares them."""
    present = set(classes)
    return tuple(item for item in LICENSE_CLASS_ORDER if item in present)


def classes_of_providers(provider_ids: Iterable[str]) -> tuple[LicenseClass, ...]:
    """Return the license classes of ``provider_ids``; an ID that names no data provider adds none."""
    return ordered_classes(
        found for found in (license_class_of(provider_id) for provider_id in provider_ids) if found is not None
    )


def provider_ids_in(value: object) -> set[str]:
    """Return every provider ID ``value`` names, at any depth, outside the failure keys."""
    found: set[str] = set()
    _collect(value, found)
    return found


def _collect(value: object, found: set[str]) -> None:
    if isinstance(value, BaseModel):
        for name in type(value).model_fields:
            _collect_item(name, getattr(value, name), found)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            _collect_item(str(key), item, found)
    elif isinstance(value, tuple | list):
        for item in value:
            _collect(item, found)


def _collect_item(name: str, item: object, found: set[str]) -> None:
    if name in FAILURE_KEYS:
        return
    if name in PROVIDER_ID_KEYS and isinstance(item, str):
        found.add(item)
        return
    _collect(item, found)


def holds_data(value: object) -> bool:
    """Return whether ``value`` holds anything: it is neither null nor an empty sequence or mapping."""
    if value is None:
        return False
    if isinstance(value, tuple | list | Mapping):
        return len(value) > 0
    return True


def _field_value(document: BaseModel, path: str) -> object:
    """Return the value at ``path`` (``key`` or ``key.field``) in ``document``, or ``None`` when it is absent."""
    key, _, name = path.partition(PATH_SEPARATOR)
    value: object = getattr(document, key, None)
    if not name:
        return value
    if isinstance(value, BaseModel):
        return getattr(value, name, None)
    return None


class _Marker:
    """Derives the classes of each path of one document, following its declarations; each path is derived once."""

    def __init__(self, document: BaseModel, declarations: LicenseDeclarations) -> None:
        self._document = document
        self._declarations = declarations
        self._split = {path.partition(PATH_SEPARATOR)[0] for path in declarations.derived if PATH_SEPARATOR in path}
        self._done: dict[str, tuple[LicenseClass, ...]] = {}
        self._active: set[str] = set()

    def marked_paths(self, keys: Iterable[str]) -> tuple[str, ...]:
        """Return the paths the document is marked by: each key, or each declared field of a split key."""
        paths: list[str] = []
        for key in keys:
            if key in self._split:
                paths.extend(path for path in self._declarations.derived if path.partition(PATH_SEPARATOR)[0] == key)
            else:
                paths.append(key)
        return tuple(paths)

    def classes(self, path: str) -> tuple[LicenseClass, ...]:
        """Return the classes of ``path``: the providers it names and the classes of each source it is declared from.

        Raises:
            ValueError: If the declarations derive a path from itself, directly or through other paths.
        """
        if path in self._done:
            return self._done[path]
        if path in self._active:
            raise ValueError(f"The license declarations derive {path!r} from itself.")
        self._active.add(path)
        value = _field_value(self._document, path)
        found: tuple[LicenseClass, ...] = ()
        if holds_data(value):
            own = classes_of_providers(provider_ids_in(value))
            derived = [self._source_classes(source) for source in self._declarations.derived.get(path, ())]
            found = ordered_classes([*own, *(item for group in derived for item in group)])
        self._active.discard(path)
        self._done[path] = found
        return found

    def sources_classes(self, sources: Iterable[str]) -> tuple[LicenseClass, ...]:
        """Return the classes of every source in ``sources``, as a declared path takes them."""
        return ordered_classes(item for source in sources for item in self._source_classes(source))

    def _source_classes(self, source: str) -> tuple[LicenseClass, ...]:
        if source in LICENSE_CLASSES:
            return (LICENSE_CLASSES[source],)
        if PATH_SEPARATOR not in source and source in self._split:
            return ordered_classes(item for path in self.marked_paths((source,)) for item in self.classes(path))
        return self.classes(source)


def mark_document(document: BaseModel, keys: Iterable[str], declarations: LicenseDeclarations) -> LicenseClassesPart:
    """Return the license marks of ``document``'s ``keys``, following ``declarations``.

    Args:
        document: The document to mark.
        keys: The top-level keys that may hold provider data, in document order.
        declarations: The document's declarations.

    Raises:
        ValueError: If the declarations derive a path from itself.
    """
    marker = _Marker(document, declarations)
    parts = {path: marker.classes(path) for path in marker.marked_paths(keys)}
    kept = {path: classes for path, classes in parts.items() if classes}
    return LicenseClassesPart(
        document=ordered_classes(item for classes in kept.values() for item in classes), parts=kept
    )


def mark_headline(document: BaseModel, declarations: LicenseDeclarations) -> dict[str, tuple[LicenseClass, ...]]:
    """Return the license classes of each headline cell ``declarations`` names, from ``document``'s parts.

    Raises:
        ValueError: If the declarations derive a path from itself.
    """
    marker = _Marker(document, declarations)
    return {key: marker.sources_classes(sources) for key, sources in declarations.headline.items()}


def whole_document_marks(classes: Iterable[LicenseClass]) -> LicenseClassesPart:
    """Return the marks of a document marked only as a whole, such as a text, with ``classes``."""
    return LicenseClassesPart(document=ordered_classes(classes), parts={})


__all__ = [
    "FAILURE_KEYS",
    "LICENSE_CLASS_ORDER",
    "PATH_SEPARATOR",
    "PROVIDER_ID_KEYS",
    "LicenseClassesPart",
    "LicenseDeclarations",
    "classes_of_providers",
    "holds_data",
    "mark_document",
    "mark_headline",
    "ordered_classes",
    "provider_ids_in",
    "whole_document_marks",
]
