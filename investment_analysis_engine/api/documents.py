"""The documents only the API serves: the engine information, the strategy list, the replay text and an analysis."""

from collections.abc import Callable
from importlib.metadata import version
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, RootModel, SerializeAsAny

from investment_analysis_engine.data.license_classes import LicenseClass
from investment_analysis_engine.data.provider_checks import PROVIDER_CHECKS
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.help.locales import LOCALES
from investment_analysis_engine.reporting.documents.license_marks import LicenseClassesPart, whole_document_marks
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.strategy_document import document_license_classes
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.reporting.replay_inputs import TextPresentationMode
from investment_analysis_engine.strategy_wiring import PORTFOLIO_STRATEGIES, STRATEGIES
from investment_analysis_engine.workspace_documents.engine_host import EngineConnectionDocument

API_VERSIONS: tuple[str, ...] = ("v1",)
"""The API versions this engine serves, as the first path segment of their endpoints."""

FEATURES: tuple[str, ...] = (
    "client_tokens",
    "diagnostics",
    "durable_runs",
    "exchange_rates",
    "idle_stop",
    "license_classes",
    "listing_match",
    "openapi",
    "portfolio_analyses",
    "prices",
    "refresh_queue",
    "refresh_records",
    "request_ids",
    "run_record",
    "schedules",
    "service",
    "service_status",
    "users",
    "workspaces",
)
"""The named capabilities of this engine, sorted. A slice that adds a capability adds its name; none is removed."""

ENGINE_DISTRIBUTION = "investment-analysis-engine"
"""The name of the installed distribution whose version the information document reports."""


def installed_engine_version() -> str:
    """Return the installed version of the engine distribution.

    Raises:
        importlib.metadata.PackageNotFoundError: If the distribution is not installed.
    """
    return version(ENGINE_DISTRIBUTION)


class LocaleItem(BaseModel):
    """One available locale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tag: str = Field(description="The locale's language tag, as Accept-Language and Content-Language state it.")
    name: str = Field(description="The locale's name in its own language.")


class ProviderItem(BaseModel):
    """One data provider the engine reads from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(description="The provider's identifier, as a provider failure and a provider check name it.")
    name: str = Field(description="The provider's name for a person.")


class InfoDocument(BaseModel):
    """What a client may learn about the engine it is talking to; it never holds a credential's value."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[9] = Field(default=9, description=SCHEMA_VERSION_TEXT)
    api_versions: tuple[str, ...] = Field(description="The API versions this engine serves, such as v1.")
    engine_version: str = Field(description="The version of the engine package.")
    features: tuple[str, ...] = Field(
        description=(
            "The named capabilities this engine has, sorted. A client checks for the feature it needs, not for an "
            "exact engine version. A later version only adds names."
        )
    )
    sec_identity_configured: bool = Field(
        description=(
            "Whether the user who owns the database has set both a name and an email, which the engine sends to SEC "
            "as its identity. GET /v1/users/me shows them."
        )
    )
    database_id: UUID | None = Field(
        description=(
            "The identity of the user's database, as GET /v1/database shows it; null while there is no database file, "
            "or while it comes from a version that did not write one."
        )
    )
    locales: tuple[LocaleItem, ...] = Field(
        description="The locales engine text is available in, for a language picker."
    )
    providers: tuple[ProviderItem, ...] = Field(
        description=(
            "The data providers the engine reads from, which are the providers a provider check can name, with the "
            "name to show for each."
        )
    )
    connection: EngineConnectionDocument | None = Field(
        default=None,
        description=(
            "The Engine host this computer is connected to and whether the apps use its data; null when this computer "
            "is connected to none. While the state is configured_host, database_id and sec_identity_configured are the "
            "Engine host's."
        ),
    )


class OpenApiDocument(RootModel[dict[str, JsonValue]]):
    """The OpenAPI 3.1 description of this engine's API, as ``schemas/openapi.json`` holds it."""


class ServiceStopDocument(BaseModel):
    """The answer to a request to stop the engine: the process has begun to stop."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    state: Literal["stopping"] = Field(
        description=(
            "Always stopping: requests in flight and a running refresh get five seconds to finish, then the process "
            "ends."
        )
    )


class StrategyItem(BaseModel):
    """One strategy this engine supports."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    analysis: str = Field(description="The analysis identifier, as a strategy document's analysis key names it.")
    method: str = Field(description="The method identifier, as a strategy document's method key and a run's method_id.")
    label: str = Field(description="The name a person sees.")
    term: str = Field(description="The id of the glossary term that explains the strategy.")


class StrategiesDocument(BaseModel):
    """The strategies this engine supports, in the order they are declared."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    items: tuple[StrategyItem, ...] = Field(description="The strategies the engine supports.")


class ReplayTextDocument(BaseModel):
    """A saved run replayed as text in one presentation mode."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    mode: TextPresentationMode = Field(description="The presentation mode of the text.")
    text: str = Field(description="The text the mode shows, as the command line would print it.")
    license_classes: LicenseClassesPart = Field(
        description=(
            "The license classes of the provider data in the run's document, which the text shows. The text is "
            "marked as a whole, so `parts` is empty."
        )
    )


class AnalysisTextDocument(BaseModel):
    """An analysis rendered as text in each presentation mode, as the command line would print it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    concise: str = Field(description="The short text form of the result, as the command line prints it.")
    details: str = Field(description="The longer text form of the result, as the command line prints it with details.")
    diagnostics: str = Field(description="The text form of the diagnostics, as the command line prints it.")
    license_classes: LicenseClassesPart = Field(
        description=(
            "The license classes of the provider data in the analysis document, which each text shows. The texts are "
            "marked as a whole, so `parts` is empty."
        )
    )


class AnalysisDocument(BaseModel):
    """One analysis of one ticker under one selection: the strategy's document and its text.

    A run that is unavailable or failed is still an analysis document, because ``document`` reports it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    analysis_run_id: UUID | None = Field(description="The saved run's ID; null when the run was not saved.")
    document: SerializeAsAny[BaseModel] = Field(
        description="The strategy's document, as its command's --json writes it; its analysis key says which strategy."
    )
    text: AnalysisTextDocument = Field(description="The same run as text, in each presentation mode.")


def build_info_document(
    *, engine_version: str, sec_identity_configured: bool, database_id: UUID | None
) -> InfoDocument:
    """Build the information document."""
    return InfoDocument(
        api_versions=API_VERSIONS,
        engine_version=engine_version,
        features=FEATURES,
        sec_identity_configured=sec_identity_configured,
        database_id=database_id,
        locales=tuple(LocaleItem(tag=item.tag, name=item.name) for item in LOCALES),
        providers=tuple(
            ProviderItem(id=item.provider_id, name=provider_display_name(item.provider_id)) for item in PROVIDER_CHECKS
        ),
    )


def build_strategies_document() -> StrategiesDocument:
    """Build the strategies document from the declared strategies."""
    return StrategiesDocument(
        items=tuple(
            StrategyItem(analysis=item.analysis_id, method=item.method_id, label=item.label, term=item.term)
            for item in STRATEGIES
        )
    )


def build_portfolio_strategies_document() -> StrategiesDocument:
    """Build the portfolio strategies document from the declared portfolio strategies."""
    return StrategiesDocument(
        items=tuple(
            StrategyItem(analysis=item.analysis_id, method=item.method_id, label=item.label, term=item.term)
            for item in PORTFOLIO_STRATEGIES
        )
    )


def build_replay_text_document(
    mode: TextPresentationMode, text: str, classes: tuple[LicenseClass, ...]
) -> ReplayTextDocument:
    """Build the replay text document for a text presentation mode, marked with the classes of the run's document."""
    return ReplayTextDocument(mode=mode, text=text, license_classes=whole_document_marks(classes))


def build_analysis_text_document(
    document: BaseModel, render: Callable[[TextPresentationMode], str]
) -> AnalysisTextDocument:
    """Build the text of an analysis in each presentation mode, marked with the classes of its ``document``."""
    return AnalysisTextDocument(
        concise=render(PresentationMode.CONCISE),
        details=render(PresentationMode.DETAILS),
        diagnostics=render(PresentationMode.DIAGNOSTICS),
        license_classes=whole_document_marks(document_license_classes(document)),
    )


__all__ = [
    "API_VERSIONS",
    "FEATURES",
    "AnalysisDocument",
    "AnalysisTextDocument",
    "InfoDocument",
    "LocaleItem",
    "OpenApiDocument",
    "ProviderItem",
    "ReplayTextDocument",
    "ServiceStopDocument",
    "StrategiesDocument",
    "build_portfolio_strategies_document",
    "StrategyItem",
    "build_analysis_text_document",
    "build_info_document",
    "build_replay_text_document",
    "build_strategies_document",
]
