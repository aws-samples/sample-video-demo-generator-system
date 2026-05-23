"""Workflow state models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class WorkflowStage(StrEnum):
    """Workflow execution stages."""

    INITIALIZE = "INITIALIZE"
    ANALYZE = "ANALYZE"
    GENERATE_SCRIPT = "GENERATE_SCRIPT"
    SCRIPT_REVIEW = "SCRIPT_REVIEW"
    EXECUTE_BROWSER = "EXECUTE_BROWSER"
    GENERATE_NARRATION = "GENERATE_NARRATION"
    UPLOAD_VIDEO = "UPLOAD_VIDEO"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"


class WorkflowState(BaseModel):
    """Current state of a demo generation workflow."""

    demo_id: str
    execution_arn: str = ""
    current_stage: WorkflowStage = WorkflowStage.INITIALIZE
    current_step: int = 0
    total_steps: int = 0
    percent_complete: int = Field(default=0, ge=0, le=100)
    task_token: str | None = None  # For .waitForTaskToken pattern
    error_message: str | None = None
    started_at: str = ""
    updated_at: str = ""
