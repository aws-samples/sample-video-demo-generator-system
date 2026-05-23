"""Shared test fixtures for script generator package."""

import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _env_vars():
    env = {
        "DEMO_SCRIPTS_TABLE": "test-demo-scripts",
        "POWERTOOLS_SERVICE_NAME": "test-script-gen",
        "POWERTOOLS_LOG_LEVEL": "DEBUG",
        "POWERTOOLS_METRICS_NAMESPACE": "test-namespace",
        "AWS_DEFAULT_REGION": "us-east-1",
    }
    with patch.dict(os.environ, env):
        yield


@pytest.fixture
def sample_analysis():
    return {
        "url": "https://example.com",
        "title": "Example App",
        "interactive_elements": [
            {"tag": "button", "text": "Login", "selector": "#login-btn"},
            {"tag": "input", "type": "text", "selector": "#username"},
        ],
        "navigation_links": [{"href": "/dashboard", "text": "Dashboard"}],
        "feasibility_score": 85,
    }


@pytest.fixture
def sample_generation_event(sample_analysis):
    return {
        "requestId": "req-123",
        "description": "Show how to log in and view the dashboard",
        "analysis": sample_analysis,
    }
