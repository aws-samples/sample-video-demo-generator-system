"""Recording timing optimization — compress pauses, speed typing."""

from aws_lambda_powertools import Logger

logger = Logger()

# Timing thresholds
MAX_PAGE_LOAD_DISPLAY = 1.5  # seconds
MAX_IDLE_DISPLAY = 0.5  # seconds
TYPING_SPEED_MULTIPLIER = 2.0
MAX_SPEED_MULTIPLIER = 3.0


class TimingOptimizer:
    """Optimizes recording timing for natural-feeling playback."""

    def optimize_delay(self, actual_delay_ms: int, context: str = "idle") -> int:
        """Compress delays for recording while maintaining natural feel."""
        actual_s = actual_delay_ms / 1000

        if context == "page_load" and actual_s > MAX_PAGE_LOAD_DISPLAY:
            return int(MAX_PAGE_LOAD_DISPLAY * 1000)

        if context == "idle" and actual_s > MAX_IDLE_DISPLAY:
            return int(MAX_IDLE_DISPLAY * 1000)

        return actual_delay_ms

    def optimize_typing_speed(self, char_count: int) -> float:
        """Calculate optimized typing speed multiplier."""
        if char_count > 20:
            return min(TYPING_SPEED_MULTIPLIER, MAX_SPEED_MULTIPLIER)
        return 1.0

    def calculate_step_display_time(self, step_duration_ms: int, has_narration: bool) -> int:
        """Calculate how long a step should display in the recording."""
        if has_narration:
            # Don't compress steps with narration
            return step_duration_ms
        # Compress long steps without narration
        if step_duration_ms > 3000:
            return max(1500, step_duration_ms // 2)
        return step_duration_ms
