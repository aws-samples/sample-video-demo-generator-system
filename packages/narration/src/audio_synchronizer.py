"""Narration-to-action timing synchronization."""

from aws_lambda_powertools import Logger

from .models import NarrationSegment

logger = Logger()


class AudioSynchronizer:
    """Synchronizes narration audio with browser action timing."""

    def calculate_timing(
        self,
        segments: list[NarrationSegment],
        step_durations: list[int],
    ) -> list[dict]:
        """Calculate synchronized timing for narration and actions."""
        timeline: list[dict] = []
        current_time_ms = 0

        for segment in segments:
            step_idx = segment.step_number - 1
            step_duration = step_durations[step_idx] if step_idx < len(step_durations) else 1000

            entry = {
                "step_number": segment.step_number,
                "start_ms": current_time_ms + segment.pause_before,
                "narration_duration_ms": segment.duration_ms,
                "action_duration_ms": step_duration,
            }

            # If narration is longer than action, extend the display time
            if segment.duration_ms > step_duration:
                entry["display_duration_ms"] = segment.duration_ms + segment.pause_after
            else:
                entry["display_duration_ms"] = step_duration + segment.pause_after

            current_time_ms += entry["display_duration_ms"] + segment.pause_before
            timeline.append(entry)

        logger.info("Timeline calculated", segments=len(timeline), total_ms=current_time_ms)
        return timeline
