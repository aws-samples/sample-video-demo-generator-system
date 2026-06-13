"""Demo script models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class AutomationAction(StrEnum):
    """Browser automation action types."""

    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    SELECT = "select"
    SCROLL = "scroll"
    WAIT = "wait"
    SCREENSHOT = "screenshot"
    HOVER = "hover"
    DRAG_DROP = "drag_drop"
    ASSERT = "assert"


class NarrationImportance(StrEnum):
    """Narration importance level for a step."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    SKIP = "SKIP"


class ScriptStep(BaseModel):
    """A single step in a demo script."""

    step_number: int = Field(ge=1)
    action: AutomationAction
    target: str = ""  # CSS selector or URL
    value: str = ""  # Input value for type/select actions
    narration_text: str = ""
    narration_importance: NarrationImportance = NarrationImportance.MEDIUM
    wait_after_ms: int = Field(default=500, ge=0, le=10000)
    is_critical: bool = True
    description: str = ""


class DemoScript(BaseModel):
    """Complete demo script with steps and metadata."""

    demo_id: str
    steps: list[ScriptStep] = Field(default_factory=list)
    total_estimated_duration_seconds: int = 0
    complexity_score: float = Field(default=0.5, ge=0.0, le=1.0)
    model_used: str = ""
    generated_at: str = ""
    version: int = 1
