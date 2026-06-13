"""Narration generation orchestration."""

import boto3
from aws_lambda_powertools import Logger

from .audio_normalizer import AudioNormalizer
from .config import get_bucket_name
from .graceful_degradation import GracefulDegradation
from .models import NarrationImportance, NarrationSegment, NarrationState
from .polly_client import PollyClient

logger = Logger()
s3 = boto3.client("s3")


class NarrationGenerator:
    """Orchestrates narration generation for all script steps."""

    def __init__(self, voice_id: str = "Joanna") -> None:
        self._polly = PollyClient(voice_id=voice_id)
        self._normalizer = AudioNormalizer()
        self._degradation = GracefulDegradation()
        self._voice_id = voice_id

    def generate(self, request_id: str, steps: list[dict]) -> NarrationState:
        """Generate narration for all script steps."""
        segments: list[NarrationSegment] = []
        audio_data: list[bytes] = []
        bucket = get_bucket_name("narration")

        for step in steps:
            narration = step.get("narration", {})
            text = narration.get("text", "")
            importance = narration.get("importance", "SKIP")

            if not text or importance == "SKIP":
                continue

            if importance == "LOW" and len(segments) > len(steps) * 0.6:
                # Only include LOW if total narration is short
                continue

            segment = NarrationSegment(
                step_number=step.get("step_number", 0),
                text=text,
                importance=NarrationImportance(importance),
                pause_before=narration.get("pause_before", 200),
                pause_after=narration.get("pause_after", 100),
            )

            # Synthesize audio
            if self._degradation.is_polly_available:
                try:
                    audio, duration = self._polly.synthesize_with_breaks(
                        text, segment.pause_before, segment.pause_after
                    )
                    segment.duration_ms = duration
                    self._degradation.record_success()

                    # Upload to S3
                    if bucket:
                        s3_key = f"narration/{request_id}/step-{segment.step_number}.mp3"
                        s3.put_object(Bucket=bucket, Key=s3_key, Body=audio, ContentType="audio/mpeg")
                        segment.audio_s3_key = s3_key

                    audio_data.append(audio)
                except Exception as e:
                    logger.warning("Polly synthesis failed", step=segment.step_number, error=str(e))
                    self._degradation.record_failure()
                    silent = self._degradation.get_silent_audio(1000)
                    audio_data.append(silent)
                    segment.duration_ms = 1000
            else:
                silent = self._degradation.get_silent_audio(1000)
                audio_data.append(silent)
                segment.duration_ms = 1000

            segments.append(segment)

        # Normalize audio levels
        if audio_data:
            self._normalizer.normalize(audio_data)

        total_duration = sum(s.duration_ms for s in segments)
        logger.info("Narration generated", segments=len(segments), total_ms=total_duration)

        return NarrationState(
            request_id=request_id,
            segments=segments,
            voice_id=self._voice_id,
            total_duration_ms=total_duration,
            status="COMPLETED",
        )
