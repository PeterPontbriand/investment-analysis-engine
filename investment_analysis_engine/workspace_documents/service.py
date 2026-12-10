"""The service documents: the service file a running engine service writes, and the status the service commands print.

The service file tells a client on the same computer where the service listens. It holds no secret: the token a client
presents is in a separate file that only the user can read.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp


class ServiceFileDocument(BaseModel):
    """Where the running engine service listens, and which engine it is.

    The service writes it to its settings folder once it listens, and deletes it when it stops normally. A file whose
    engine does not answer ``GET /v1/info`` is left over from a process that ended without cleanup.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    port: int = Field(ge=1, le=65535, description="The port on 127.0.0.1 where the service listens.")
    pid: int = Field(ge=1, description="The process ID of the service.")
    engine_version: str = Field(description="The version of the engine package that runs the service.")
    api_versions: tuple[str, ...] = Field(description="The API versions the service serves, such as v1.")
    started_at: DocumentTimestamp = Field(description="When the service started to listen, in UTC.")


class ServiceStatusDocument(BaseModel):
    """Whether the engine service runs on this computer, and whether it starts at login."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    running: bool = Field(description="Whether a service answers for this user's settings folder.")
    service: ServiceFileDocument | None = Field(
        description="The running service's service file; null when no service runs."
    )
    login_start: bool = Field(
        description="Whether the operating system starts the service when the user logs in (ian service enable)."
    )


class ServiceOriginsDocument(BaseModel):
    """The origins whose pages may call the engine service: the service's ``service-origins.json``.

    The service reads it for each request that names an origin, so a change applies without a restart.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    origins: tuple[str, ...] = Field(
        description="Each allowed origin as scheme://host or scheme://host:port, lower-cased, in the order added."
    )


__all__ = ["ServiceFileDocument", "ServiceOriginsDocument", "ServiceStatusDocument"]
