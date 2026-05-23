"""Pydantic models for the Demo Generator API."""

from .auth_types import AuthConfig, LoginRequest, LoginResponse
from .demo_request import CreateDemoRequest, DemoOptions, DemoResponse, DemoStatus
from .demo_script import AutomationAction, DemoScript, ScriptStep
from .error_types import ErrorCode, ErrorResponse
from .video_metadata import VideoMetadata, VideoQuality
from .website_analysis import FeasibilityScore, InteractiveElement, WebsiteAnalysis
from .workflow_state import WorkflowStage, WorkflowState

__all__ = [
    "AuthConfig",
    "AutomationAction",
    "CreateDemoRequest",
    "DemoOptions",
    "DemoResponse",
    "DemoScript",
    "DemoStatus",
    "ErrorCode",
    "ErrorResponse",
    "FeasibilityScore",
    "InteractiveElement",
    "LoginRequest",
    "LoginResponse",
    "ScriptStep",
    "VideoMetadata",
    "VideoQuality",
    "WebsiteAnalysis",
    "WorkflowStage",
    "WorkflowState",
]
