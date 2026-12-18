"""The scopes of a client token: what an application that uses the engine service may do."""

from collections.abc import Collection, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class Scope(StrEnum):
    """What a client token allows, in the fixed order documents list them."""

    READ = "read"
    """Every ``GET``."""

    ANALYZE = "analyze"
    """Analyses, lookups and refreshes, which ask data providers and save runs."""

    EDIT = "edit"
    """Watchlists, the active workspace and the user's own name and email."""

    ADMIN = "admin"
    """Care of the user's own databases and the user's own client registrations."""

    ENGINE_ADMIN = "engine_admin"
    """Care of the engine itself, such as stopping the service. Only the administrator's clients hold it."""


ALL_SCOPES: Final[tuple[Scope, ...]] = tuple(Scope)
"""Every scope, in the fixed order."""

SCOPE_NAMES: Final[tuple[str, ...]] = tuple(scope.value for scope in Scope)
"""Every scope's name, in the fixed order."""

SCOPE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {scope.value: f"scope-{scope.value.replace('_', '-')}" for scope in Scope}
)
"""The glossary term that explains each scope; ``scope`` is the general entry for the idea."""


def ordered_scopes(scopes: Collection[Scope]) -> tuple[Scope, ...]:
    """Return ``scopes`` once each, in the fixed order."""
    return tuple(scope for scope in ALL_SCOPES if scope in scopes)


__all__ = ["ALL_SCOPES", "SCOPE_NAMES", "SCOPE_TERMS", "Scope", "ordered_scopes"]
