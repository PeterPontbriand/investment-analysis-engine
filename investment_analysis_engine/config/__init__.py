# investment_analysis_engine/config/__init__.py
"""Application configurations managed via Pydantic-settings and external TOML profiles."""

import os
import re
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Self

from dotenv import dotenv_values, load_dotenv
from pydantic import Field, ValidationError, model_validator
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, EnvSettingsSource, PydanticBaseSettingsSource, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

import investment_analysis_engine.config.paths as anchored_paths  # noqa: PLR0402 - the initializer cannot name its own package in a from-import
from investment_analysis_engine.config.user_folders import (
    CONFIG_DIR_VARIABLE,
    resolve_settings_folder,
    user_data_folder,
    user_log_folder,
    user_runtime_folder,
    user_settings_folder,
)
from investment_analysis_engine.core.settings_error import SettingsEnvironmentError

ENV_PREFIX = "IAN_"
DATABASE_FILE_NAME = "investment-analysis-engine.sqlite3"
DOTENV_FILE_NAME = ".env"
REMOVED_SETTINGS: Final = {
    f"{ENV_PREFIX}{name}".lower(): "run telemetry setting"
    for name in (
        "TELEMETRY_SINK",
        "TELEMETRY_LOG_DIR",
        "TELEMETRY_LEVEL",
        "TELEMETRY_MAX_LOG_FILES",
        "TELEMETRY_MAX_TOTAL_SIZE",
    )
}
"""Lower-cased variables of settings the engine once had, each with what it set, so that setting one is reported as
removed rather than as a misspelling."""


def load_user_dotenv(environ: Mapping[str, str]) -> Path:
    """Load the ``.env`` file of the settings folder into the process environment and return the folder.

    The file is looked up only in the settings folder, with an explicit path and no search upward. A variable that is
    already in the process environment keeps its value, so the order is the process environment, then the file.
    ``IAN_CONFIG_DIR`` locates the file and so cannot be set in it.

    Args:
        environ: The process environment, from which ``IAN_CONFIG_DIR`` is read.

    Returns:
        The settings folder, whether or not it exists.

    Raises:
        SettingsEnvironmentError: If ``IAN_CONFIG_DIR`` is not absolute, or the file sets it.
    """
    folder = resolve_settings_folder(environ)
    path = folder / DOTENV_FILE_NAME
    if path.is_file():
        if any(key.upper() == CONFIG_DIR_VARIABLE for key in dotenv_values(path)):
            raise SettingsEnvironmentError(
                f"{CONFIG_DIR_VARIABLE} is set in {path}, but it names the folder that holds this file, so it cannot "
                "be set there; set it in the process environment or remove it from the file."
            )
        load_dotenv(path, override=False)
    return folder


def names_supplied_by_dotenv(environ: Mapping[str, str]) -> frozenset[str]:
    """Return, in upper case, the names the settings folder's ``.env`` file would add to ``environ``.

    A name already in ``environ`` (in any letter case) keeps its value, so the file does not supply it. The file is read
    only when it exists, and nothing is changed.

    Args:
        environ: The process environment before the file is loaded; ``IAN_CONFIG_DIR`` is read from it.
    """
    path = resolve_settings_folder(environ) / DOTENV_FILE_NAME
    if not path.is_file():
        return frozenset()
    present = {name.upper() for name in environ}
    return frozenset(key.upper() for key in dotenv_values(path) if key.upper() not in present)


# The names the file supplies, recorded before it is loaded, so a value that came from the file can be told from one
# that was in the process environment; the SEC identity's source depends on it.
DOTENV_SUPPLIED_NAMES: Final = names_supplied_by_dotenv(os.environ)

# Populate the process environment from the user's .env file before any setting is read.
load_user_dotenv(os.environ)


def _environment_name(name: str, field: FieldInfo) -> str:
    """Return the upper-case environment variable that sets a field (its alias, or the prefixed field name)."""
    if isinstance(field.validation_alias, str):
        return field.validation_alias.upper()
    return f"{ENV_PREFIX}{name}".upper()


def declared_environment_names(settings_cls: type[BaseSettings]) -> frozenset[str]:
    """Return every environment variable name the settings class accepts, lower-cased.

    Fields are read as ``IAN_<FIELD>``; a field with a string validation alias keeps that alias (the provider
    credentials).
    """
    return frozenset(_environment_name(name, field).lower() for name, field in settings_cls.model_fields.items())


ADAPTER_VARIABLE_PREFIX: Final = "IAN_MCP_"
"""The prefix of the variables that belong to the MCP adapter. The engine leaves them alone."""


def _engine_spellings(environ: Mapping[str, str], declared: frozenset[str]) -> dict[str, list[str]]:
    """Group the variables of ``environ`` that the engine reads or that use its prefix, by lower-cased name."""
    spellings: dict[str, list[str]] = defaultdict(list)
    for key in environ:
        lowered = key.lower()
        if lowered.startswith(ADAPTER_VARIABLE_PREFIX.lower()):
            continue
        if lowered in declared or lowered.startswith(ENV_PREFIX.lower()):
            spellings[lowered].append(key)
    return spellings


def check_environment(environ: Mapping[str, str], declared: frozenset[str]) -> None:
    """Fail closed when two variables set the same engine setting.

    An ``IAN_`` variable that names no setting does not stop the engine: :func:`environment_warnings` reports it.

    Args:
        environ: The process environment (or any mapping of variable names to values).
        declared: Lower-cased names from :func:`declared_environment_names`.

    Raises:
        SettingsEnvironmentError: Two variables that differ only by case are both set for the same setting. The
            message names them.
    """
    for lowered, keys in sorted(_engine_spellings(environ, declared).items()):
        if lowered in declared and len(keys) > 1:
            listed = " and ".join(sorted(keys))
            raise SettingsEnvironmentError(
                f"Environment variables {listed} differ only by letter case and both set the same engine setting; "
                "set exactly one."
            )


def environment_warnings(environ: Mapping[str, str], declared: frozenset[str]) -> tuple[str, ...]:
    """Return one warning for each ``IAN_`` variable that names no engine setting, in name order.

    A misspelled setting would otherwise go unnoticed, so the engine names it. It does not stop the engine, because
    another program may use a variable that starts with ``IAN_`` for its own purpose. A variable of a removed setting
    is named as removed. Variables that start with ``IAN_MCP_`` belong to the MCP adapter and get no warning.

    Args:
        environ: The process environment (or any mapping of variable names to values).
        declared: Lower-cased names from :func:`declared_environment_names`.
    """
    warnings: list[str] = []
    for lowered, keys in sorted(_engine_spellings(environ, declared).items()):
        if lowered in REMOVED_SETTINGS:
            warnings.append(
                f"Environment variable {keys[0]} set the {REMOVED_SETTINGS[lowered]}, which the engine no longer "
                f"has; the engine ignores it. Remove the variable from the environment or from {DOTENV_FILE_NAME} in "
                "the settings folder."
            )
        elif lowered not in declared:
            warnings.append(
                f"Environment variable {keys[0]} matches no engine setting (engine settings are read as "
                f"{ENV_PREFIX}<NAME>, for example {ENV_PREFIX}DATA_DIR); the engine ignores it. Correct the name if "
                "it was meant for the engine."
            )
    return tuple(warnings)


class _EngineEnvSource(EnvSettingsSource):
    """Environment source that validates the whole environment before any value is read."""

    def _load_env_vars(self) -> Mapping[str, str | None]:
        """Validate the process environment, then load it as the base source does."""
        check_environment(os.environ, declared_environment_names(self.settings_cls))
        return super()._load_env_vars()


LOG_FILE_NAME: Final = "app.log"
"""The name of the application log in the log folder."""

LOG_MAX_BYTES: Final = 1 * 1024 * 1024
"""The size at which the log file rotates before its day ends: one megabyte."""

LOG_ROTATION_WHEN: Final = "D"
LOG_ROTATION_INTERVAL: Final = 1
"""The log file rotates once a day."""

LOG_BACKUP_COUNT: Final = 5
"""The number of rotated log files kept."""

LOG_ENCODING: Final = "utf-8"
"""The text encoding of the log file."""


class ProjectSettings(BaseSettings):
    """Application configuration loaded from environment variables and config tables.

    Every setting is read from ``IAN_<NAME>`` in any letter case (for example ``IAN_DATA_DIR``); unprefixed names
    are not read. The provider credential ``SEC_USER_AGENT`` keeps its own name, also
    in any case. Two variables differing only by case for one setting raise :class:`SettingsEnvironmentError`. An
    ``IAN_`` variable that names no setting is ignored, and :func:`environment_warnings` names it.
    """

    # External data-provider settings
    sec_user_agent: str | None = Field(default=None, validation_alias="SEC_USER_AGENT")

    yahoo_finance_requests_per_second: float = Field(
        default=4.0,
        gt=0,
        le=100,
        allow_inf_nan=False,
        description=(
            "The most requests per second that every engine process of this computer sends to Yahoo Finance together; "
            "four by default. A request waits for its turn and never fails because of this limit. Read as "
            "IAN_YAHOO_FINANCE_REQUESTS_PER_SECOND."
        ),
    )

    # Automatic provider check: after a provider failure, one bounded test request to the implicated provider
    provider_check: bool = Field(
        default=True,
        description=(
            "After a provider failure, send one bounded test request to the implicated provider and print what it "
            "found; false turns the check off. Read as IAN_PROVIDER_CHECK."
        ),
    )
    provider_check_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=60,
        allow_inf_nan=False,
        description=(
            "Time limit in seconds for the whole test request of the automatic provider check; ten seconds by "
            "default. Read as IAN_PROVIDER_CHECK_TIMEOUT_SECONDS."
        ),
    )

    # Automatic checks of the engine's own backups, run by the engine service in the background
    backup_check_enabled: bool = Field(
        default=True,
        description=(
            "Whether the engine service checks its own backups in the background; false turns the checks off. "
            "Read as IAN_BACKUP_CHECK_ENABLED."
        ),
    )
    backup_check_interval_days: int = Field(
        default=7,
        ge=1,
        le=3_650,
        description=(
            "Days between two checks of one backup; a backup that has never been checked, or was last checked longer "
            "ago, is due. Seven by default. Read as IAN_BACKUP_CHECK_INTERVAL_DAYS."
        ),
    )
    backup_checks_per_run: int = Field(
        default=3,
        ge=1,
        le=100,
        description=(
            "The most backups that one pass of the automatic check examines, newest first; three by default. "
            "Read as IAN_BACKUP_CHECKS_PER_RUN."
        ),
    )

    # The Engine host: the Suite link carries the requests between computers; the engine opens no network port
    link_program: str | None = Field(
        default=None,
        description=(
            "The path of the Suite link's program ian-link; by default the one on the program path. Read as "
            "IAN_LINK_PROGRAM."
        ),
    )
    host_backup_enabled: bool = Field(
        default=True,
        description=(
            "Whether an Engine host that has confirmed computers makes a backup after its data changes; false makes "
            "none. Read as IAN_HOST_BACKUP_ENABLED."
        ),
    )
    backup_pull_enabled: bool = Field(
        default=True,
        description=(
            "Whether an engine that is connected to an Engine host copies the host's backups; false copies none. "
            "Read as IAN_BACKUP_PULL_ENABLED."
        ),
    )
    backup_pull_interval_minutes: int = Field(
        default=10,
        ge=1,
        le=1_440,
        description=(
            "Minutes between two passes that make an Engine host's backups and copy them; ten by default. Read as "
            "IAN_BACKUP_PULL_INTERVAL_MINUTES."
        ),
    )
    backup_pull_keep: int = Field(
        default=11,
        ge=1,
        le=100,
        description=(
            "The most copied backups an engine keeps from an Engine host; eleven by default, the newest of each of "
            "seven days and of four weeks. Read as IAN_BACKUP_PULL_KEEP."
        ),
    )

    # Test-only slowing of a refresh, so another application's tests can act on a refresh while it runs.
    test_only_refresh_entry_delay_seconds: float = Field(
        default=0.0,
        ge=0,
        le=60,
        allow_inf_nan=False,
        description=(
            "For tests only: seconds to wait before each entry of a refresh is analyzed, so that a test can act on a "
            "refresh while it runs. Zero by default, which adds no wait. The engine refuses a positive value unless "
            "the data folder or the database is set explicitly, and logs a warning while a refresh waits. A stop "
            "request ends the wait early. Read as IAN_TEST_ONLY_REFRESH_ENTRY_DELAY_SECONDS."
        ),
    )

    # Human-readable operational logging. The file name, size, rotation and encoding are the LOG_* constants above.
    log_level: str = Field(
        default="INFO",
        description=(
            "The lowest level of the records the application log keeps: DEBUG, INFO, WARNING, ERROR or CRITICAL; "
            "INFO by default. Read as IAN_LOG_LEVEL."
        ),
    )

    # Database Configuration
    database_url: str = Field(
        default="",
        description="SQLite URL; an empty value means the database file in the data folder.",
    )
    database_busy_timeout_ms: int = Field(
        default=5_000,
        gt=0,
        le=2_147_483_647,
        description="Bounded SQLite lock wait in milliseconds; five seconds permits short concurrent writes.",
    )
    historical_cache_ttl_seconds: float | None = Field(
        default=3_600,
        ge=0,
        allow_inf_nan=False,
        description="Historical cache reuse age: one hour by default; None disables TTL, zero allows no positive age.",
    )
    financial_cache_ttl_seconds: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False,
        description="Financial cache residence age; None preserves unlimited reuse subject to temporal quality checks.",
    )
    quote_cache_ttl_seconds: float = Field(
        default=300,
        ge=0,
        allow_inf_nan=False,
        description="Maximum quote-response reuse age; zero disables quote cache reuse.",
    )
    instrument_profile_ttl_seconds: float | None = Field(
        default=2_592_000,
        ge=0,
        allow_inf_nan=False,
        description=(
            "Durable instrument-profile reuse age: thirty days by default; None disables TTL "
            "(always reuse the durable profile until an explicit refresh is requested)."
        ),
    )

    # Per-user folders; each default is the platform's conventional folder and an environment variable overrides it.
    config_dir: Path = Field(
        default_factory=user_settings_folder,
        description="Settings folder, holding the .env file and the strategy settings; read as IAN_CONFIG_DIR.",
    )
    data_dir: Path = Field(default_factory=user_data_folder, description="Folder holding the database.")
    log_dir: Path = Field(default_factory=user_log_folder, description="Folder holding the application log.")
    runtime_dir: Path = Field(
        default_factory=user_runtime_folder,
        description="Runtime folder, holding the installed engine program that every application shares.",
    )

    model_config = SettingsConfigDict(
        extra="ignore",
        env_ignore_empty=True,
        env_prefix=ENV_PREFIX,
        case_sensitive=False,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,  # noqa: ARG003 - fixed override signature
        dotenv_settings: PydanticBaseSettingsSource,  # noqa: ARG003 - fixed override signature
        file_secret_settings: PydanticBaseSettingsSource,  # noqa: ARG003 - fixed override signature
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Read explicit arguments first, then the validated process environment."""
        return (init_settings, _EngineEnvSource(settings_cls))

    @model_validator(mode="before")
    @classmethod
    def require_absolute_user_paths(cls, data: Any) -> Any:
        """Reject a folder or a database file path the user set that is not absolute.

        A relative path would depend on where the command happens to run. On Windows a path that is only partly
        anchored (a root without a drive, or a drive without a root) is rejected with advice on writing a full path;
        see :func:`investment_analysis_engine.config.paths.require_absolute_path`. This sees only the values the user
        gave, from arguments or the environment, never the defaults.
        """
        if not isinstance(data, dict):
            return data
        windows = anchored_paths.is_windows()
        for name in ("config_dir", "data_dir", "log_dir", "runtime_dir"):
            if data.get(name) is not None:
                anchored_paths.require_absolute_path(Path(data[name]).as_posix(), name=name, windows=windows)
        database_url = data.get("database_url")
        if isinstance(database_url, str):
            try:
                database = make_url(database_url).database
            except ArgumentError:
                return data
            if database not in (None, "", ":memory:") and not database.startswith("file:"):
                anchored_paths.require_absolute_path(database, name="database_url", windows=windows)
        return data

    @model_validator(mode="after")
    def resolve_database_configuration(self) -> Self:
        """Resolve the folders and the SQLite target without opening a connection or creating anything.

        The database is the file in the data folder unless a URL is set. Explicit SQLite memory URLs remain available
        for injected tests.
        """
        # Assignments below add fields to model_fields_set, so the user's choices are captured first.
        user_set = frozenset(self.model_fields_set)
        if self.test_only_refresh_entry_delay_seconds > 0 and not {"data_dir", "database_url"} & user_set:
            raise ValueError(
                "test_only_refresh_entry_delay_seconds needs data_dir or database_url set explicitly, "
                "so that it never slows the refreshes of your own database."
            )
        self.config_dir = self.config_dir.resolve()
        self.data_dir = self.data_dir.resolve()
        self.log_dir = self.log_dir.resolve()
        self.runtime_dir = self.runtime_dir.resolve()
        if "database_url" not in user_set:
            self.database_url = URL.create(
                "sqlite", database=(self.data_dir / DATABASE_FILE_NAME).as_posix()
            ).render_as_string()
        try:
            url = make_url(self.database_url)
        except ArgumentError as error:
            raise ValueError("database_url must be a valid SQLite URL.") from error
        if url.drivername not in ("sqlite", "sqlite+pysqlite"):
            raise ValueError("database_url must use synchronous SQLite (sqlite or sqlite+pysqlite).")
        if any(value is not None for value in (url.username, url.password, url.host, url.port)) or url.query:
            raise ValueError("database_url must not contain credentials, host, port, or query parameters.")
        if url.database not in (None, "", ":memory:"):
            if url.database.startswith("file:"):
                raise ValueError("SQLite file URI databases are not supported; use a filesystem path.")
            url = url.set(database=Path(url.database).resolve().as_posix())
        self.database_url = url.render_as_string()
        return self


def describe_validation_error(error: ValidationError, environ: Mapping[str, str]) -> str:
    """Describe the first invalid setting as a one-sentence message that names the environment variable.

    The offending value is never included: pydantic's message text describes the rule.

    Args:
        error: The validation error raised while building :class:`ProjectSettings` from the environment.
        environ: The process environment, used to quote the variable in the spelling the user set.

    Returns:
        A one-sentence message naming the variable and what was wrong with its value.
    """
    first = error.errors(include_input=False, include_url=False, include_context=False)[0]
    location = tuple(str(part) for part in first["loc"])
    message = first["msg"].removeprefix("Value error, ").rstrip(".")
    fields = ProjectSettings.model_fields
    if not location:
        # A whole-model rule (such as path anchoring) names the setting by field name; quote the variable instead.
        for name, field in fields.items():
            message = re.sub(rf"\b{re.escape(name)}\b", _environment_name(name, field), message)
        return f"The engine settings are invalid: {message}."
    owner = next(
        (
            (name, field)
            for name, field in fields.items()
            if location[0] == name or location[0] == field.validation_alias
        ),
        None,
    )
    if owner is None:
        return f"The engine settings are invalid: {message}."
    name, field = owner
    expected = _environment_name(name, field)
    actual = next((key for key in environ if key.lower() == expected.lower()), expected)
    return f"Environment variable {actual} is invalid: {message}."


def _build_settings() -> ProjectSettings:
    """Build the settings from the environment, reporting an invalid value as :class:`SettingsEnvironmentError`."""
    try:
        return ProjectSettings()
    except ValidationError as error:
        raise SettingsEnvironmentError(describe_validation_error(error, os.environ)) from None


# Instantiate singleton settings proxy
settings = _build_settings()
