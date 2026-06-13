"""Shared test fixtures for narration package."""

import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _env_vars():
    env = {
        "NARRATION_BUCKET": "test-narration",
        "VIDEOS_BUCKET": "test-videos",
        "POWERTOOLS_SERVICE_NAME": "test-narration",
        "POWERTOOLS_LOG_LEVEL": "DEBUG",
        "POWERTOOLS_METRICS_NAMESPACE": "test-narration",
        "AWS_DEFAULT_REGION": "us-east-1",
    }
    with patch.dict(os.environ, env):
        yield


@pytest.fixture
def sample_steps():
    return [
        {
            "step_number": 1, "action": "navigate",
            "narration": {
                "text": "First, open the application.",
                "importance": "HIGH", "pause_before": 200, "pause_after": 100,
            },
        },
        {
            "step_number": 2, "action": "click",
            "narration": {
                "text": "Click the login button.",
                "importance": "MEDIUM", "pause_before": 100, "pause_after": 100,
            },
        },
        {"step_number": 3, "action": "type", "narration": {"text": "", "importance": "SKIP"}},
    ]
