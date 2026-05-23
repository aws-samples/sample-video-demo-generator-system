"""Pydantic schemas for narration."""

from enum import StrEnum

from pydantic import BaseModel, Field


class NarrationImportance(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    SKIP = "SKIP"


class NarrationSegment(BaseModel):
    step_number: int
    text: str
    importance: NarrationImportance
    pause_before: int = 0
    pause_after: int = 0
    audio_s3_key: str | None = None
    duration_ms: int = 0


class NarrationState(BaseModel):
    request_id: str
    segments: list[NarrationSegment] = Field(default_factory=list)
    voice_id: str = "Joanna"
    total_duration_ms: int = 0
    status: str = "PENDING"
