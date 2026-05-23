"""Shared test fixtures for analyzer package."""

import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _env_vars():
    env = {
        "ANALYSIS_CACHE_TABLE": "test-analysis-cache",
        "ANALYSIS_CACHE_BUCKET": "test-analysis-cache",
        "POWERTOOLS_SERVICE_NAME": "test-analyzer",
        "POWERTOOLS_LOG_LEVEL": "DEBUG",
        "POWERTOOLS_METRICS_NAMESPACE": "test-namespace",
        "AWS_DEFAULT_REGION": "us-east-1",
    }
    with patch.dict(os.environ, env):
        yield


@pytest.fixture
def sample_html():
    return """
    <html>
    <head><title>Test Page</title></head>
    <body>
        <nav><a href="/home">Home</a><a href="/about">About</a></nav>
        <form id="login">
            <input type="text" name="username" />
            <input type="password" name="password" />
            <button type="submit">Login</button>
        </form>
        <div class="content"><p>Hello World</p></div>
    </body>
    </html>
    """


@pytest.fixture
def sample_analysis_event():
    return {
        "requestId": "req-123",
        "targetUrl": "https://example.com",
    }
