"""Silent recording fallback when Polly is unavailable."""

from aws_lambda_powertools import Logger

logger = Logger()


class GracefulDegradation:
    """Handles Polly failures with graceful fallback to silent recording."""

    def __init__(self) -> None:
        self._polly_available = True
        self._failure_count = 0
        self._max_failures = 3

    def record_failure(self) -> None:
        """Record a Polly failure."""
        self._failure_count += 1
        if self._failure_count >= self._max_failures:
            self._polly_available = False
            logger.warning("Polly marked unavailable after repeated failures")

    def record_success(self) -> None:
        """Record a successful Polly call."""
        self._failure_count = 0
        self._polly_available = True

    @property
    def is_polly_available(self) -> bool:
        return self._polly_available

    def get_silent_audio(self, duration_ms: int) -> bytes:
        """Generate silent MP3 audio of specified duration.

        Uses Polly to synthesize a silent SSML break, which produces
        a valid MP3 file. Falls back to a minimal valid MP3 frame if
        Polly is completely unavailable.
        """
        logger.info("Generating silent audio fallback", duration_ms=duration_ms)
        try:
            import boto3
            polly = boto3.client("polly")
            resp = polly.synthesize_speech(
                Text=f'<speak><break time="{duration_ms}ms"/></speak>',
                TextType="ssml",
                OutputFormat="mp3",
                VoiceId="Joanna",
                Engine="neural",
            )
            return resp["AudioStream"].read()
        except Exception:
            # Minimal valid MP3 frame (MPEG1 Layer3, 128kbps, 44100Hz, stereo, ~26ms of silence)
            # This is a single valid MP3 frame header + zero audio data
            mp3_frame = (
                b"\xff\xfb\x90\x00"  # MP3 sync + header
                + b"\x00" * 413       # zero-padded frame body (417 bytes total for 128kbps)
            )
            # Repeat frames to approximate requested duration (~26ms per frame)
            frames_needed = max(1, duration_ms // 26)
            return mp3_frame * frames_needed
