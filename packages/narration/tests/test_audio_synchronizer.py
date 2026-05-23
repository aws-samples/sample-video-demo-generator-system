"""Tests for audio synchronizer."""

from src.audio_synchronizer import AudioSynchronizer
from src.models import NarrationImportance, NarrationSegment


def test_calculate_timing_empty():
    sync = AudioSynchronizer()
    result = sync.calculate_timing([], [])
    assert result == []


def test_calculate_timing_single_segment():
    segments = [
        NarrationSegment(
            step_number=1,
            text="Hello",
            importance=NarrationImportance.HIGH,
            pause_before=200,
            pause_after=100,
            duration_ms=1500,
        ),
    ]
    result = sync = AudioSynchronizer()
    result = sync.calculate_timing(segments, [2000])
    assert len(result) == 1
    assert result[0]["step_number"] == 1


def test_calculate_timing_narration_longer_than_action():
    segments = [
        NarrationSegment(
            step_number=1,
            text="Long narration",
            importance=NarrationImportance.HIGH,
            pause_before=0,
            pause_after=0,
            duration_ms=5000,
        ),
    ]
    sync = AudioSynchronizer()
    result = sync.calculate_timing(segments, [1000])
    assert result[0]["display_duration_ms"] >= 5000
