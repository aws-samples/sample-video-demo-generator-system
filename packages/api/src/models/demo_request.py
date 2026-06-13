"""Demo request models."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, field_validator

from ..utils.url_security import UrlSecurityError, validate_target_url


class DemoStatus(StrEnum):
    """Demo generation status."""

    SUBMITTED = "SUBMITTED"
    ANALYZING = "ANALYZING"
    GENERATING_SCRIPT = "GENERATING_SCRIPT"
    SCRIPT_REVIEW = "SCRIPT_REVIEW"
    EXECUTING = "EXECUTING"
    RECORDING = "RECORDING"
    GENERATING_NARRATION = "GENERATING_NARRATION"
    UPLOADING = "UPLOADING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DemoOptions(BaseModel):
    """Options for demo generation."""

    voice_id: str = Field(default="Joanna", description="Amazon Polly voice ID")
    video_quality: str = Field(default="1080p", pattern=r"^(720p|1080p)$")
    enable_narration: bool = Field(default=True)
    enable_enhancements: bool = Field(default=True)
    max_duration_seconds: int = Field(default=900, ge=60, le=1800)
    authentication_required: bool = Field(default=False)


class CreateDemoRequest(BaseModel):
    """Request to create a new demo."""

    target_url: HttpUrl
    description: str = Field(min_length=10, max_length=2000)
    options: DemoOptions = Field(default_factory=DemoOptions)
    idempotency_key: str | None = None

    @field_validator("target_url")
    @classmethod
    def _ssrf_check(cls, value: HttpUrl) -> HttpUrl:
        """Reject URLs targeting cloud metadata or private network space."""
        try:
            validate_target_url(str(value))
        except UrlSecurityError as exc:
            # Pydantic surfaces ValueError as a 422-style validation error,
            # which our submit_demo handler converts to a 400 response.
            raise ValueError(f"target_url is not allowed: {exc}") from exc
        return value


class DemoResponse(BaseModel):
    """Demo response returned by API."""

    demo_id: str
    user_id: str
    target_url: str
    description: str
    status: DemoStatus
    options: DemoOptions
    created_at: datetime
    updated_at: datetime
    video_url: str | None = None
    script: dict[str, Any] | None = None
    error: str | None = None
    progress: dict[str, Any] | None = None
