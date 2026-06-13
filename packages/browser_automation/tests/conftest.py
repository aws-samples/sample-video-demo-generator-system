"""Shared test fixtures for browser automation package."""

import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _env_vars():
    env = {
        "DEMO_REQUESTS_TABLE": "test-demo-requests",
        "VIDEOS_BUCKET": "test-videos",
        "POWERTOOLS_SERVICE_NAME": "test-browser",
        "POWERTOOLS_LOG_LEVEL": "DEBUG",
        "POWERTOOLS_METRICS_NAMESPACE": "test-browser-automation",
        "AWS_DEFAULT_REGION": "us-east-1",
        "AGENTCORE_BROWSER_ID": "test-browser-id",
    }
    with patch.dict(os.environ, env):
        yield


@pytest.fixture
def sample_steps():
    return [
        {"step_number": 1, "action": {"type": "NAVIGATE"}, "target": {"selector": ""}, "is_critical": True},
        {"step_number": 2, "action": {"type": "CLICK", "value": None}, "target": {"selector": "#login-btn"}, "is_critical": True},
        {"step_number": 3, "action": {"type": "TYPE", "value": "demo-user"}, "target": {"selector": "#username"}, "is_critical": True},
        {"step_number": 4, "action": {"type": "CLICK"}, "target": {"selector": "#submit"}, "is_critical": True},
    ]


@pytest.fixture
def sample_options():
    return {"video_quality": "1080p"}


@pytest.fixture
def sample_execution_event(sample_steps, sample_options):
    return {
        "requestId": "req-123",
        "steps": sample_steps,
        "options": sample_options,
    }
