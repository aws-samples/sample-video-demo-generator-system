"""Pydantic schemas for browser automation."""

from enum import StrEnum

from pydantic import BaseModel, Field


class RecoveryStrategy(StrEnum):
    RETRY_SAME = "RETRY_SAME"
    ALTERNATE_SELECTOR = "ALTERNATE_SELECTOR"
    AI_PATHFINDING = "AI_PATHFINDING"
    PAGE_REFRESH = "PAGE_REFRESH"
    SKIP_STEP = "SKIP_STEP"


class RecoveryAttempt(BaseModel):
    attempt_number: int
    strategy: RecoveryStrategy
    success: bool
    details: str = ""


class StepResult(BaseModel):
    step_number: int
    success: bool
    duration_ms: int = 0
    screenshot_key: str | None = None
    recovery_attempts: list[RecoveryAttempt] = Field(default_factory=list)
    error: str | None = None


class ExecutionResult(BaseModel):
    request_id: str
    total_steps: int
    completed_steps: int
    failed_steps: int
    skipped_steps: int
    step_results: list[StepResult] = Field(default_factory=list)
    video_s3_key: str | None = None
    duration_seconds: float = 0
    success: bool = True
    # Mapping of step_number → start time in the encoded video (ms).
    # Derived from actual frame timestamps after dedup + encoding, so it
    # reflects the real video timeline — not wall-clock execution time.
    step_video_timing: dict[int, int] = Field(default_factory=dict)
    # Total duration of the encoded video in milliseconds.
    video_duration_ms: int = 0
