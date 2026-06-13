"""Tests for narration generator orchestration."""

from unittest.mock import MagicMock, patch

from src.narration_generator import NarrationGenerator


@patch("src.narration_generator.s3")
@patch.object(NarrationGenerator, "__init__", lambda self, **kw: None)
def test_generate_skips_empty_narration(mock_s3):
    gen = NarrationGenerator.__new__(NarrationGenerator)
    gen._polly = MagicMock()
    gen._normalizer = MagicMock()
    gen._degradation = MagicMock()
    gen._degradation.is_polly_available = True
    gen._voice_id = "Joanna"

    steps = [{"step_number": 1, "narration": {"text": "", "importance": "SKIP"}}]
    result = gen.generate("req-1", steps)
    assert len(result.segments) == 0


@patch("src.narration_generator.s3")
@patch.object(NarrationGenerator, "__init__", lambda self, **kw: None)
def test_generate_with_polly(mock_s3):
    gen = NarrationGenerator.__new__(NarrationGenerator)
    gen._polly = MagicMock()
    gen._polly.synthesize_with_breaks.return_value = (b"audio-data", 1500)
    gen._normalizer = MagicMock()
    gen._degradation = MagicMock()
    gen._degradation.is_polly_available = True
    gen._degradation.record_success = MagicMock()
    gen._voice_id = "Joanna"

    steps = [{
        "step_number": 1,
        "narration": {"text": "Hello world", "importance": "HIGH", "pause_before": 200, "pause_after": 100},
    }]
    result = gen.generate("req-1", steps)
    assert len(result.segments) == 1
    assert result.total_duration_ms == 1500
