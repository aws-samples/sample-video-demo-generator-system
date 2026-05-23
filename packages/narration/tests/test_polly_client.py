"""Tests for Polly client."""

from unittest.mock import MagicMock, patch

from src.polly_client import PollyClient


@patch("src.polly_client.polly")
def test_synthesize_success(mock_polly):
    mock_polly.synthesize_speech.return_value = {
        "AudioStream": MagicMock(read=MagicMock(return_value=b"\x00" * 1600)),
    }
    client = PollyClient(voice_id="Joanna")
    audio, duration = client.synthesize("Hello world")
    assert len(audio) == 1600
    assert duration > 0


@patch("src.polly_client.polly")
def test_synthesize_with_breaks(mock_polly):
    mock_polly.synthesize_speech.return_value = {
        "AudioStream": MagicMock(read=MagicMock(return_value=b"audio")),
    }
    client = PollyClient(voice_id="Joanna")
    audio, _duration = client.synthesize_with_breaks("Test", 200, 100)
    assert audio is not None
    mock_polly.synthesize_speech.assert_called_once()
