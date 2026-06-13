"""Pydantic schemas for demo scripts."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ActionType(StrEnum):
    NAVIGATE = "NAVIGATE"
    CLICK = "CLICK"
    TYPE = "TYPE"
    SELECT = "SELECT"
    SCROLL = "SCROLL"
    WAIT = "WAIT"
    HOVER = "HOVER"
    DRAG = "DRAG"
    SCREENSHOT = "SCREENSHOT"


class NarrationImportance(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    SKIP = "SKIP"


class ComplexityLevel(StrEnum):
    SIMPLE = "SIMPLE"
    MODERATE = "MODERATE"
    COMPLEX = "COMPLEX"


class AutomationAction(BaseModel):
    type: ActionType
    value: str | None = None
    modifiers: list[str] = Field(default_factory=list)


class ElementTarget(BaseModel):
    selector: str = "body"
    alternate_selectors: list[str] = Field(default_factory=list)
    url: str | None = None
    description: str = ""
    wait_for_visible: bool = True
    timeout: int = 10000


class NarrationSegment(BaseModel):
    text: str = ""
    importance: NarrationImportance = NarrationImportance.MEDIUM
    pause_before: int = 200
    pause_after: int = 100


class StepTiming(BaseModel):
    delay_before: int = 0
    estimated_duration: int = 1000
    max_duration: int = 30000
    speed_multiplier: float = 1.0


class ScriptStep(BaseModel):
    step_number: int
    action: AutomationAction
    target: ElementTarget
    narration: NarrationSegment
    timing: StepTiming = Field(default_factory=StepTiming)
    is_critical: bool = True


class ScriptMetadata(BaseModel):
    total_steps: int
    estimated_duration: int
    complexity: ComplexityLevel


class DemoScript(BaseModel):
    script_id: str
    request_id: str
    steps: list[ScriptStep]
    metadata: ScriptMetadata
    status: str = "DRAFT"
