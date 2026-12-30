"""Outside text is marked: each field that can hold text from an outside source says so, twice."""

import json
from typing import Any, Final

from investment_analysis_engine.api.openapi import openapi_text
from investment_analysis_engine.reporting.documents.outside_text import (
    OUTSIDE_TEXT_EXTENSION,
    OUTSIDE_TEXT_NOTE,
    outside_text,
)

MARKED: Final = frozenset(
    {
        ("ChiefExecutivePart", "name"),
        ("ChiefExecutivePart", "title"),
        ("ClientDocument", "name"),
        ("CompanyAboutDocument", "country"),
        ("CompanyAboutDocument", "description"),
        ("CompanyAboutDocument", "industry"),
        ("CompanyAboutDocument", "website"),
        ("DiagnosticPart", "message"),
        ("DiagnosticWorkspaceDocument", "name"),
        ("FailedBackupCheckDocument", "source"),
        ("GroupBackupDocument", "origin"),
        ("GroupBackupListDocument", "engine_name"),
        ("GroupDocument", "engine_name"),
        ("GroupStateDocument", "engine_name"),
        ("GroupStateMemberDocument", "name"),
        ("GroupHostDocument", "name"),
        ("GroupMemberDocument", "name"),
        ("InstrumentProfileDocument", "instrument_name"),
        ("PairingRequestDocument", "name"),
        ("PairingHelloDocument", "host_name"),
        ("PairingResultDocument", "host_name"),
        ("JoinStartedDocument", "host_name"),
        ("PriceItemDocument", "reason"),
        ("PortfolioJobDocument", "origin"),
        ("ProviderDiagnosticPart", "message"),
        ("RefreshJobDocument", "origin"),
        ("RefreshSummaryDocument", "watchlist_name"),
        ("RefreshSummaryItemDocument", "origin"),
        ("RefreshSummaryItemDocument", "watchlist_name"),
        ("RunsCompareDocument", "origin"),
        ("RunsCompareDocument", "watchlist_name"),
        ("ScheduleDocument", "watchlist_name"),
        ("SecurityIdentityPart", "instrument_name"),
        ("UserDocument", "email"),
        ("UserDocument", "name"),
        ("WatchlistDocument", "display_name"),
        ("WatchlistSummaryDocument", "display_name"),
        ("WorkspaceDocument", "name"),
    }
)
"""The fields that hold text an outside source wrote: a data provider, a filing, or another client of the engine."""


def _properties() -> dict[tuple[str, str], dict[str, Any]]:
    """Return each document property's schema, with a property that names a shared type read as that type."""
    components = json.loads(openapi_text())["components"]["schemas"]

    def resolved(schema: dict[str, Any]) -> dict[str, Any]:
        reference = schema.get("$ref")
        return schema if reference is None else components[reference.removeprefix("#/components/schemas/")]

    return {
        (component, name): resolved(schema)
        for component, body in components.items()
        for name, schema in (body.get("properties") or {}).items()
    }


def test_each_field_that_holds_outside_text_carries_the_note_and_the_extension() -> None:
    properties = _properties()

    for key in sorted(MARKED):
        assert key in properties, f"{key} is not in the API description."
        assert properties[key].get(OUTSIDE_TEXT_EXTENSION) is True, f"{key} lacks {OUTSIDE_TEXT_EXTENSION}."
        assert properties[key]["description"].endswith(OUTSIDE_TEXT_NOTE), f"{key} lacks the note."


def test_only_the_decided_fields_are_marked_and_each_marked_field_has_the_note() -> None:
    marked = {key for key, schema in _properties().items() if OUTSIDE_TEXT_EXTENSION in schema}
    noted = {key for key, schema in _properties().items() if OUTSIDE_TEXT_NOTE in schema.get("description", "")}

    assert marked == MARKED
    assert noted == MARKED


def test_the_field_helper_adds_the_note_and_the_extension() -> None:
    field = outside_text("A name.")

    assert field.description == f"A name. {OUTSIDE_TEXT_NOTE}"
    assert field.json_schema_extra == {OUTSIDE_TEXT_EXTENSION: True}
