"""Tests for script generation orchestration."""

from unittest.mock import MagicMock, patch

import pytest


@patch("src.generator.dynamodb")
@patch("src.generator.bedrock")
def test_generate_script(mock_bedrock, mock_ddb, sample_analysis):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    mock_bedrock.converse.return_value = {
        "output": {
            "message": {
                "content": [{"text": '[{"action":{"type":"NAVIGATE","value":"https://example.com"},'
                             '"target":{"selector":"body"},"narration":{"text":"Open app","importance":"HIGH"}}]'}]
            }
        }
    }

    from src.generator import generate_script

    result = generate_script("req-1", "Show login flow", sample_analysis)
    assert result is not None
    assert result.request_id == "req-1"
    mock_bedrock.converse.assert_called_once()


@patch("src.generator.dynamodb")
@patch("src.generator.bedrock")
def test_generate_script_raises_on_zero_steps(mock_bedrock, mock_ddb, sample_analysis):
    """Garbled / unparseable model output must fail loudly, not silently
    persist an empty DRAFT script that dumps the user on a blank screen.
    """
    mock_ddb.Table.return_value = MagicMock()

    # Model returns text that yields zero parseable steps after recovery.
    mock_bedrock.converse.return_value = {
        "output": {
            "message": {
                "content": [{"text": "this is not json at all"}]
            }
        }
    }

    from src.generator import generate_script

    with pytest.raises(RuntimeError, match="zero parseable steps"):
        generate_script("req-zero", "Show something", sample_analysis)

