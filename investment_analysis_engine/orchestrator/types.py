"""The request and result shapes of one tool call, shared by the tool dispatcher and the Golden Suite."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.provider_failure_element import ProviderFailure


class ToolCallRequest(BaseModel):
    """Represents a request to call a tool with specific arguments."""

    model_config = ConfigDict(frozen=True)
    call_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tool_name: str
    arguments: dict[str, Any]


class ToolCallResult(BaseModel):
    """Represents the result of calling a tool."""

    model_config = ConfigDict(frozen=True)
    call_id: str
    tool_name: str
    success: bool
    result: Any
    error_message: str | None = None
    reason_code: FailureReasonCode | None = None
    provider_failure: ProviderFailure | None = None

    @model_validator(mode="after")
    def validate_failure_classification(self) -> ToolCallResult:
        """Require a stable code on a failure, and nothing on a success."""
        if self.success:
            if self.reason_code is not None or self.provider_failure is not None:
                raise ValueError("A successful tool call carries no failure code or provider failure.")
        elif self.reason_code is None:
            raise ValueError("A failed tool call requires a failure reason code.")
        elif self.provider_failure is not None and self.provider_failure.reason_code is not self.reason_code:
            raise ValueError("The provider failure must carry the same code as the failed tool call.")
        return self
