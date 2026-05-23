"""Website analysis models."""

from pydantic import BaseModel, Field


class InteractiveElement(BaseModel):
    """An interactive element found on a webpage."""

    selector: str
    element_type: str  # button, link, input, select, etc.
    text: str = ""
    aria_label: str = ""
    is_visible: bool = True
    parent_section: str = ""


class FeasibilityScore(BaseModel):
    """Automation feasibility assessment."""

    overall: float = Field(ge=0.0, le=1.0)
    navigation: float = Field(ge=0.0, le=1.0)
    interaction: float = Field(ge=0.0, le=1.0)
    stability: float = Field(ge=0.0, le=1.0)
    complexity: float = Field(ge=0.0, le=1.0)


class WebsiteAnalysis(BaseModel):
    """Complete website analysis result."""

    url: str
    title: str = ""
    dom_element_count: int = 0
    interactive_elements: list[InteractiveElement] = Field(default_factory=list)
    frameworks_detected: list[str] = Field(default_factory=list)
    feasibility: FeasibilityScore = Field(default_factory=FeasibilityScore)
    page_structure: dict[str, list[str]] = Field(default_factory=dict)
    has_authentication: bool = False
    analyzed_at: str = ""
    cached: bool = False
