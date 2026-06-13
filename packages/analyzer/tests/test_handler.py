"""Tests for analyzer Lambda handler."""

from unittest.mock import MagicMock, patch

import pytest


def test_handler_missing_url():
    from src.handler import handler

    with pytest.raises(ValueError, match="targetUrl is required"):
        handler({}, MagicMock())


@patch("src.handler.analyze_website")
def test_handler_success(mock_analyze, sample_analysis_event):
    mock_result = MagicMock()
    mock_result.model_dump.return_value = {"url": "https://example.com", "feasibility_score": 85}
    mock_analyze.return_value = mock_result

    from src.handler import handler

    result = handler(sample_analysis_event, MagicMock())
    assert result["url"] == "https://example.com"
    mock_analyze.assert_called_once_with("https://example.com", "req-123")
