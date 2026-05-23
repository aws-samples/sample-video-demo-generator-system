"""Tests for graceful degradation."""

from src.graceful_degradation import GracefulDegradation


def test_initially_available():
    gd = GracefulDegradation()
    assert gd.is_polly_available is True


def test_degrades_after_failures():
    gd = GracefulDegradation()
    for _ in range(3):
        gd.record_failure()
    assert gd.is_polly_available is False


def test_silent_audio_generation():
    gd = GracefulDegradation()
    audio = gd.get_silent_audio(1000)
    assert isinstance(audio, bytes)
    assert len(audio) > 0


def test_success_resets_failures():
    gd = GracefulDegradation()
    gd.record_failure()
    gd.record_failure()
    gd.record_success()
    assert gd.is_polly_available is True
