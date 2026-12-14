"""The license marks of the strategy documents: every part is classified, and each mark follows its sources.

The conformance tests iterate the descriptors, so a strategy added later is checked without editing them. A document
fails when a body key is neither declared as holding no provider data nor given its sources, when a key declared as
holding no provider data has a type that names a provider, when a source names nothing, when the declarations derive a
path from itself, or when a headline cell has no sources.
"""

from __future__ import annotations

import json
import types
from collections.abc import Iterator
from typing import Any, Union, get_args, get_origin

import pytest
from pydantic import BaseModel

from investment_analysis_engine.data.license_classes import LICENSE_CLASSES, LicenseClass
from investment_analysis_engine.reporting.documents.license_marks import (
    FAILURE_KEYS,
    PATH_SEPARATOR,
    PROVIDER_ID_KEYS,
    LicenseDeclarations,
    mark_document,
    whole_document_marks,
)
from investment_analysis_engine.reporting.documents.shared_parts import DocumentPart
from investment_analysis_engine.reporting.documents.strategy_document import (
    LICENSE_CLASSES_KEY,
    StrategyDocumentTail,
    full_declarations,
)
from investment_analysis_engine.strategy_wiring import STRATEGIES
from tests._strategy_document_output import cases, expected_path


def _models_in(annotation: object) -> Iterator[type[BaseModel]]:
    """Yield every model class ``annotation`` mentions, through optionals, unions and tuples."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        yield annotation
        return
    if get_origin(annotation) in (Union, types.UnionType, tuple, list, dict) or get_args(annotation):
        for argument in get_args(annotation):
            yield from _models_in(argument)


def _names_a_provider(annotation: object, seen: frozenset[type[BaseModel]] = frozenset()) -> bool:
    """Return whether a value of ``annotation`` can name a provider outside the failure keys."""
    for model in _models_in(annotation):
        if model in seen:
            continue
        for name, info in model.model_fields.items():
            if name in FAILURE_KEYS:
                continue
            if name in PROVIDER_ID_KEYS and not list(_models_in(info.annotation)):
                return True
            if _names_a_provider(info.annotation, seen | {model}):
                return True
    return False


def _field_names(model: type[BaseModel], key: str) -> set[str]:
    """Return the field names of the model ``key`` holds in ``model``; empty when it holds no model."""
    return {name for part in _models_in(model.model_fields[key].annotation) for name in part.model_fields}


def declaration_errors(model: type[StrategyDocumentTail], headline_keys: set[str]) -> list[str]:
    """Return how ``model``'s license declarations depart from the rules; empty when they conform."""
    declarations = full_declarations(model)
    keys = set(model.model_fields)
    errors: list[str] = []
    derived_keys = {path.partition(PATH_SEPARATOR)[0] for path in declarations.derived}
    for key in sorted(keys - derived_keys - declarations.no_provider_data):
        errors.append(f"{key} is neither declared as holding no provider data nor given its sources")
    own = model.LICENSE_DECLARATIONS
    own_keys = {path.partition(PATH_SEPARATOR)[0] for path in own.derived} | own.no_provider_data
    for key in sorted(own_keys - keys):
        errors.append(f"{key} is declared but is not a key of the document")
    derived_keys &= keys
    for key in sorted(derived_keys & declarations.no_provider_data):
        errors.append(f"{key} is declared both ways")
    for key in sorted((declarations.no_provider_data & keys) - FAILURE_KEYS):
        if _names_a_provider(model.model_fields[key].annotation):
            errors.append(f"{key} is declared as holding no provider data, but its type names a provider")
    for key in sorted(derived_keys & keys):
        split = {path for path in declarations.derived if path.startswith(key + PATH_SEPARATOR)}
        if split and key in declarations.derived:
            errors.append(f"{key} is declared both whole and field by field")
        names = _field_names(model, key)
        marked = {path.partition(PATH_SEPARATOR)[2] for path in split}
        if split and marked != names:
            errors.append(f"{key} is marked field by field, but its fields are {sorted(names)}, not {sorted(marked)}")
    sources = [*declarations.derived.values(), *declarations.headline.values()]
    for source in sorted({item for group in sources for item in group}):
        if source in LICENSE_CLASSES:
            continue
        key, _, name = source.partition(PATH_SEPARATOR)
        if key not in keys or (name and name not in _field_names(model, key)):
            errors.append(f"source {source} names no provider, key or field of the document")
    errors.extend(_cycle_errors(declarations))
    if set(declarations.headline) != headline_keys:
        errors.append(f"headline sources are given for {sorted(declarations.headline)}, not {sorted(headline_keys)}")
    return errors


def _cycle_errors(declarations: LicenseDeclarations) -> list[str]:
    """Return an error for each declared path that is derived from itself."""
    split = {path.partition(PATH_SEPARATOR)[0] for path in declarations.derived if PATH_SEPARATOR in path}

    def targets(source: str) -> list[str]:
        if source in LICENSE_CLASSES:
            return []
        if source in split:
            return [path for path in declarations.derived if path.startswith(source + PATH_SEPARATOR)]
        return [source]

    errors: list[str] = []
    for start in declarations.derived:
        pending = [target for source in declarations.derived[start] for target in targets(source)]
        visited: set[str] = set()
        while pending:
            current = pending.pop()
            if current == start:
                errors.append(f"{start} is derived from itself")
                break
            if current in visited:
                continue
            visited.add(current)
            pending.extend(target for source in declarations.derived.get(current, ()) for target in targets(source))
    return errors


@pytest.mark.parametrize("descriptor", STRATEGIES, ids=lambda item: item.alias)
def test_every_strategy_document_classifies_each_part_for_its_license_marks(descriptor: Any) -> None:
    """Each body key holds no provider data or has its sources, and each headline cell has its sources."""
    model = descriptor.json_envelope
    assert issubclass(model, StrategyDocumentTail)
    assert declaration_errors(model, set(descriptor.headline_terms)) == []


@pytest.mark.parametrize("descriptor", STRATEGIES, ids=lambda item: item.alias)
def test_every_strategy_document_writes_the_marks_after_the_tail(descriptor: Any) -> None:
    """The schema lists ``license_classes`` last, after the shared tail."""
    schema = descriptor.json_envelope.model_json_schema(mode="serialization")
    assert list(schema["properties"])[-1] == LICENSE_CLASSES_KEY
    assert schema["required"][-1] == LICENSE_CLASSES_KEY


def test_the_conformance_check_rejects_declarations_that_do_not_conform() -> None:
    """Negative control: each kind of drift is reported, so the check can fail."""

    class _Inner(DocumentPart):
        value: float | None
        provider_id: str

    class _Undeclared(StrategyDocumentTail):
        extra: _Inner

    class _Mislabelled(StrategyDocumentTail):
        LICENSE_DECLARATIONS = LicenseDeclarations(no_provider_data=frozenset({"extra"}))
        extra: _Inner

    class _Unknown(StrategyDocumentTail):
        LICENSE_DECLARATIONS = LicenseDeclarations(derived={"extra": ("nowhere",)})
        extra: _Inner

    class _Circular(StrategyDocumentTail):
        LICENSE_DECLARATIONS = LicenseDeclarations(derived={"extra": ("other",), "other": ("extra",)})
        extra: _Inner
        other: _Inner

    class _PartlySplit(StrategyDocumentTail):
        LICENSE_DECLARATIONS = LicenseDeclarations(derived={"extra.value": ()})
        extra: _Inner

    class _Conforming(StrategyDocumentTail):
        LICENSE_DECLARATIONS = LicenseDeclarations(
            derived={"extra.value": ("other",), "extra.provider_id": (), "other": ("sec_edgar",)},
            headline={"cell": ("extra.value",)},
        )
        extra: _Inner
        other: _Inner

    assert declaration_errors(_Undeclared, set())
    assert declaration_errors(_Mislabelled, set())
    assert declaration_errors(_Unknown, set())
    assert declaration_errors(_Circular, set())
    assert declaration_errors(_PartlySplit, set())
    assert declaration_errors(_Conforming, {"other"})
    assert declaration_errors(_Conforming, {"cell"}) == []


class _Source(DocumentPart):
    provider_id: str | None
    value: float | None
    provider_failure: dict[str, str] | None = None


class _Result(DocumentPart):
    computed: float | None
    margin: float | None


class _Sample(StrategyDocumentTail):
    LICENSE_DECLARATIONS = LicenseDeclarations(
        derived={
            "earnings": (),
            "price": (),
            "result.computed": ("earnings",),
            "result.margin": ("result.computed", "price"),
            "filing_date": ("sec_edgar",),
        },
        no_provider_data=frozenset({"note"}),
        headline={"computed": ("result.computed",), "margin": ("result.margin",)},
    )

    earnings: _Source
    price: _Source | None
    result: _Result
    filing_date: str | None
    note: str


def _sample(**changes: Any) -> _Sample:
    values: dict[str, Any] = {
        "earnings": _Source(provider_id="sec_edgar", value=1.0),
        "price": _Source(provider_id="yfinance", value=10.0),
        "result": _Result(computed=5.0, margin=50.0),
        "filing_date": "2026-03-01",
        "note": "fixed",
        "warnings": (),
        "limitations": (),
        "diagnostics": (),
    }
    values.update(changes)
    return _Sample(**values)


def test_a_part_carries_its_own_providers_and_the_classes_of_its_sources() -> None:
    """A part names its provider, and a derived field takes its sources' classes, also within a split part."""
    marks = _sample().license_classes

    assert marks.parts == {
        "earnings": (LicenseClass.OPEN,),
        "price": (LicenseClass.PERSONAL_USE_ONLY,),
        "result.computed": (LicenseClass.OPEN,),
        "result.margin": (LicenseClass.OPEN, LicenseClass.PERSONAL_USE_ONLY),
        "filing_date": (LicenseClass.OPEN,),
    }
    assert marks.document == (LicenseClass.OPEN, LicenseClass.PERSONAL_USE_ONLY)
    assert _sample().headline_license_classes() == {
        "computed": (LicenseClass.OPEN,),
        "margin": (LicenseClass.OPEN, LicenseClass.PERSONAL_USE_ONLY),
    }


def test_a_null_part_has_no_marks_and_adds_none_to_what_is_derived_from_it() -> None:
    """A missing price leaves the margin open; a missing margin has no marks at all."""
    marks = _sample(price=None, result=_Result(computed=5.0, margin=None)).license_classes

    assert "price" not in marks.parts
    assert "result.margin" not in marks.parts
    assert marks.document == (LicenseClass.OPEN,)


def test_a_failure_names_a_provider_without_marking_the_part() -> None:
    """A provider named only inside a failure adds no class; an ID that names no data provider adds none either."""
    failed = _Source(provider_id="fixture_market", value=None, provider_failure={"provider_id": "yfinance"})

    marks = _sample(price=failed, result=_Result(computed=5.0, margin=None)).license_classes

    assert "price" not in marks.parts


def test_a_document_read_back_drops_its_written_marks_and_derives_them_again() -> None:
    """The marks are never read: a document parsed from its own text derives the same marks."""
    document = _sample()
    written = json.loads(document.model_dump_json())

    assert written[LICENSE_CLASSES_KEY]["document"] == ["open", "personal_use_only"]
    assert _Sample.model_validate(written).license_classes == document.license_classes


def test_a_declaration_that_derives_a_path_from_itself_is_refused() -> None:
    """A loop in the declarations cannot be resolved, so marking refuses it."""
    declarations = LicenseDeclarations(derived={"earnings": ("price",), "price": ("earnings",)})

    with pytest.raises(ValueError, match="from itself"):
        mark_document(_sample(), ("earnings", "price"), declarations)


def test_a_whole_document_mark_has_no_parts() -> None:
    """A text is marked as a whole: its classes, in the fixed order, and no parts."""
    marks = whole_document_marks([LicenseClass.PERSONAL_USE_ONLY, LicenseClass.OPEN, LicenseClass.OPEN])

    assert marks.document == (LicenseClass.OPEN, LicenseClass.PERSONAL_USE_ONLY)
    assert marks.parts == {}


@pytest.mark.parametrize("stem", list(cases()))
def test_every_written_document_lists_in_document_each_class_its_parts_carry(stem: str) -> None:
    """``document`` is exactly the classes of the marked parts, and each part is a key of the document."""
    document = json.loads(expected_path(stem).read_bytes())
    marks = document[LICENSE_CLASSES_KEY]
    order = [item.value for item in LicenseClass]
    union = {item for classes in marks["parts"].values() for item in classes}
    assert marks["document"] == [item for item in order if item in union]
    for path in marks["parts"]:
        key, _, name = path.partition(PATH_SEPARATOR)
        assert key in document
        if name:
            assert name in document[key]


def test_a_graham_number_document_keeps_the_filings_value_apart_from_the_quoted_price() -> None:
    """The Graham Number itself is open data; the price comparison and the inputs carry the price's class."""
    marks = json.loads(expected_path("graham-number-success.direct").read_bytes())[LICENSE_CLASSES_KEY]

    assert marks["parts"]["result.maximum_indicated_price"] == ["open"]
    assert "personal_use_only" in marks["parts"]["price_comparison"]
    assert "personal_use_only" in marks["parts"]["inputs"]
