"""Error type models."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class ErrorCode(StrEnum):
    """Application error codes."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    RATE_LIMITED = "RATE_LIMITED"
    CONFLICT = "CONFLICT"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"
    SCRIPT_GENERATION_FAILED = "SCRIPT_GENERATION_FAILED"
    BROWSER_AUTOMATION_FAILED = "BROWSER_AUTOMATION_FAILED"
    NARRATION_FAILED = "NARRATION_FAILED"
    UPLOAD_FAILED = "UPLOAD_FAILED"
    WORKFLOW_FAILED = "WORKFLOW_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    ADMISSION_REJECTED = "ADMISSION_REJECTED"


class ErrorResponse(BaseModel):
    """Structured error response."""

    code: ErrorCode
    message: str
    correlation_id: str = ""
    retryable: bool = False
    retry_after: int | None = None
    details: dict[str, Any] | None = None
