"""Tests for script generator Lambda handler."""

from unittest.mock import MagicMock, patch

import pytest


def test_handler_missing_fields():
    from src.handler import handler

    with pytest.raises(ValueError, match="requestId and description are required"):
        handler({}, MagicMock())


@patch("src.handler.generate_script")
def test_handler_success(mock_gen, sample_generation_event):
    mock_result = MagicMock()
    mock_result.model_dump.return_value = {"request_id": "req-123", "steps": []}
    mock_gen.return_value = mock_result

    from src.handler import handler

    result = handler(sample_generation_event, MagicMock())
    assert result["request_id"] == "req-123"
    mock_gen.assert_called_once()
