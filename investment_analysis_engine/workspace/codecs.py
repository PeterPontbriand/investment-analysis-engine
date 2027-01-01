"""Version dispatch and safe errors for stored workspace evidence, over injected codecs.

Each strategy's codec arrives as an :class:`EvidenceCodec` in a mapping the composition root builds, so
this module names no strategy. A result or stored run that matches no injected codec is rejected, never
handled as another strategy's.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from investment_analysis_engine.analysis.run_models import StrictJsonMapping
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.run_versions import (
    RunVersionFacts,
    RunVersionNumbers,
    RunVersionsRead,
    describe_versions,
)
from investment_analysis_engine.core.strategy_errors import find
from investment_analysis_engine.workspace.runs import (
    PROJECTION_VERSION,
    SUPPORTED_RUN_SCHEMA_VERSIONS,
    AnalysisRun,
    reads_run_schema_version,
)
from investment_analysis_engine.workspace.strategy_types import NativeEvidence


class UnsupportedRunVersionError(ValueError):
    """The stored method or version has no supported evidence decoder.

    When the raiser has the run, ``run_versions`` holds the versions the run stores and the versions this engine reads,
    and the message names them.
    """

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.UNSUPPORTED_RUN_VERSION

    def __init__(self, message: str, run_versions: RunVersionFacts | None = None) -> None:
        """Keep the message and the version facts."""
        super().__init__(message if run_versions is None else f"{message} {describe_versions(run_versions)}")
        self.run_versions = run_versions


class InvalidStoredRunError(ValueError):
    """Stored evidence violates its declared schema or envelope identity."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.INVALID_STORED_RUN


@dataclass(frozen=True)
class EvidenceCodec:
    """One strategy's evidence codec, its display label and the versions it writes and accepts.

    ``encode`` raises for an object that is not exactly the strategy's result type. ``decode`` receives the
    stored payload and the run envelope's ticker, and raises ``ValueError`` when the evidence is about
    another ticker. ``older_method_versions`` are earlier versions of the calculation whose stored shape is unchanged:
    their runs are shown as they were computed. ``older_config_schema_versions`` are earlier settings shapes that the
    strategy's selection reads as the current one.
    """

    label: str
    config_schema_version: int
    method_version: int
    result_schema_version: int
    evidence_codec_version: int
    encode: Callable[[object], StrictJsonMapping]
    decode: Callable[[StrictJsonMapping, str], NativeEvidence]
    older_method_versions: tuple[int, ...] = ()
    older_config_schema_versions: tuple[int, ...] = ()

    @property
    def readable_method_versions(self) -> tuple[int, ...]:
        """Return every method version whose runs this codec reads, the oldest first."""
        return (*self.older_method_versions, self.method_version)

    @property
    def readable_config_schema_versions(self) -> tuple[int, ...]:
        """Return every settings version whose runs this codec reads, the oldest first."""
        return (*self.older_config_schema_versions, self.config_schema_version)


def stored_versions(values: Mapping[str, Any]) -> RunVersionNumbers:
    """Return the six version numbers of a stored row or of a decoded run, read by their names."""
    return RunVersionNumbers(
        run_schema_version=values["run_schema_version"],
        config_schema_version=values["config_schema_version"],
        method_version=values["method_version"],
        result_schema_version=values["result_schema_version"],
        evidence_codec_version=values["evidence_codec_version"],
        projection_version=values["projection_version"],
    )


def version_facts(stored: RunVersionNumbers, codec: EvidenceCodec | None) -> RunVersionFacts:
    """Return what a run stores beside what this engine reads for it; ``codec`` is ``None`` for an unknown strategy."""
    return RunVersionFacts(
        stored=stored,
        read=RunVersionsRead(
            run_schema_version=SUPPORTED_RUN_SCHEMA_VERSIONS,
            projection_version=(PROJECTION_VERSION,),
            config_schema_version=None if codec is None else codec.readable_config_schema_versions,
            method_version=None if codec is None else codec.readable_method_versions,
            result_schema_version=None if codec is None else (codec.result_schema_version,),
            evidence_codec_version=None if codec is None else (codec.evidence_codec_version,),
        ),
    )


def encode_with(codec: EvidenceCodec, evidence: NativeEvidence) -> StrictJsonMapping:
    """Encode ``evidence`` with ``codec``, wrapping a schema failure as :class:`InvalidStoredRunError`."""
    try:
        return codec.encode(evidence)
    except (ValueError, TypeError) as exc:
        raise InvalidStoredRunError(f"Invalid {codec.label} evidence.") from exc


def decode_evidence(run: AnalysisRun, codecs: Mapping[tuple[str, str], EvidenceCodec]) -> NativeEvidence | None:
    """Decode supported evidence using the envelope's explicit version tuple.

    Attempts that ended before resolution may have no result. Version checks
    still apply; unsupported records must never trigger recomputation.
    """
    codec = find(codecs, (run.analysis_id, run.method_id))
    if (
        codec is None
        or not reads_run_schema_version(run.run_schema_version)
        or type(run.projection_version) is not int
        or run.projection_version != PROJECTION_VERSION
        or type(run.evidence_codec_version) is not int
        or run.evidence_codec_version != codec.evidence_codec_version
        or (
            type(run.config_schema_version),
            type(run.method_version),
            type(run.result_schema_version),
        )
        != (int, int, int)
        or run.method_version not in codec.readable_method_versions
        or run.config_schema_version not in codec.readable_config_schema_versions
        or run.result_schema_version != codec.result_schema_version
    ):
        raise UnsupportedRunVersionError(
            "Unsupported Analysis Run method or version.",
            version_facts(stored_versions(run.model_dump()), codec),
        )
    if run.result_evidence is None:
        return None
    try:
        return codec.decode(run.result_evidence, run.ticker)
    except (ValueError, TypeError) as exc:
        raise InvalidStoredRunError(f"Invalid stored {codec.label} evidence.") from exc
