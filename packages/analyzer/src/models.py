"""Pydantic schemas for website analysis."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ElementType(StrEnum):
    BUTTON = "BUTTON"
    LINK = "LINK"
    INPUT = "INPUT"
    SELECT = "SELECT"
    FORM = "FORM"
    MENU = "MENU"


class InteractiveElement(BaseModel):
    element_id: str
    type: ElementType
    selector: str
    alternate_selectors: list[str] = Field(default_factory=list)
    text: str = ""
    aria_label: str | None = None
    is_visible: bool = True
    is_enabled: bool = True
    parent_section: str | None = None


class FeasibilityScore(BaseModel):
    overall: float = Field(ge=0, le=100)
    element_accessibility: float = Field(ge=0, le=100)
    navigation_clarity: float = Field(ge=0, le=100)
    dynamic_content: float = Field(ge=0, le=100)
    auth_complexity: float = Field(ge=0, le=100)
    challenges: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class DetectedFramework(BaseModel):
    name: str
    version: str | None = None
    implications: list[str] = Field(default_factory=list)


class WebsiteAnalysis(BaseModel):
    analysis_id: str
    url: str
    title: str = ""
    elements: list[InteractiveElement] = Field(default_factory=list)
    frameworks: list[DetectedFramework] = Field(default_factory=list)
    feasibility: FeasibilityScore
    total_elements: int = 0
    dom_depth: int = 0
    cached: bool = False
