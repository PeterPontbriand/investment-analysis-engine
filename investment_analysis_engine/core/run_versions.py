"""The version numbers of a saved run, and the numbers this engine reads, for a refusal that names both.

A saved run is read only when every version it stores is one this engine reads. When it is not, the refusal names
these facts in its message, so a person can see what the run says it is and what the engine would have read.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class RunVersionNumbers:
    """The six version numbers a saved run stores in its row.

    Attributes:
        run_schema_version: The version of the run envelope.
        config_schema_version: The version of the strategy's configuration.
        method_version: The version of the strategy's method.
        result_schema_version: The version of the strategy's result.
        evidence_codec_version: The version of the strategy's stored evidence.
        projection_version: The version of the replay projection.
    """

    run_schema_version: int
    config_schema_version: int
    method_version: int
    result_schema_version: int
    evidence_codec_version: int
    projection_version: int


@dataclass(frozen=True)
class RunVersionsRead:
    """The versions this engine reads, for each of the six numbers.

    The four strategy numbers are ``None`` when this engine declares no strategy for the run's method, because then
    none of its versions is read.
    """

    run_schema_version: tuple[int, ...]
    projection_version: tuple[int, ...]
    config_schema_version: tuple[int, ...] | None
    method_version: tuple[int, ...] | None
    result_schema_version: tuple[int, ...] | None
    evidence_codec_version: tuple[int, ...] | None


@dataclass(frozen=True)
class RunVersionFacts:
    """What a run stores and what this engine reads, for a failure that refuses the run by version."""

    stored: RunVersionNumbers
    read: RunVersionsRead


def _numbers(values: tuple[int, ...] | None) -> str:
    return "none, because this engine declares no strategy for it" if values is None else ", ".join(map(str, values))


def describe_versions(facts: RunVersionFacts) -> str:
    """Return the message text that names each version a run stores and the versions this engine reads for it.

    The text holds only version numbers, so it is safe to show. ``GET /v1/runs/{id}/record`` gives the same
    numbers as data.
    """
    stored, read = facts.stored, facts.read
    names = (
        ("run schema", stored.run_schema_version, read.run_schema_version),
        ("projection", stored.projection_version, read.projection_version),
        ("configuration", stored.config_schema_version, read.config_schema_version),
        ("method", stored.method_version, read.method_version),
        ("result", stored.result_schema_version, read.result_schema_version),
        ("evidence", stored.evidence_codec_version, read.evidence_codec_version),
    )
    parts = (f"{name} {have} (read: {_numbers(wanted)})" for name, have, wanted in names)
    return "The run stores these versions: " + "; ".join(parts) + "."


__all__ = [
    "RunVersionFacts",
    "RunVersionNumbers",
    "RunVersionsRead",
    "describe_versions",
]
