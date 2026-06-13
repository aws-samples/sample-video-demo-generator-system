"""Lambda handler entry point for narration generation."""

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from .narration_generator import NarrationGenerator
from .post_processor import PostProcessor

logger = Logger()
tracer = Tracer()
metrics = Metrics()


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Generate narration audio for demo script steps, then mux into video."""
    request_id = event.get("requestId", "")
    options = event.get("options", {})
    voice_id = options.get("voice_id", "Joanna") if isinstance(options, dict) else "Joanna"

    # Resolve steps — prefer confirmed steps (may have user edits),
    # fall back to original script steps, then raw event steps.
    script_result = event.get("scriptResult", {}) or {}
    browser_result = event.get("browserResult", {}) or {}
    confirmation = event.get("confirmation", {}) or {}

    # Confirmed steps have the user-approved script (may include edits).
    # Original scriptResult.steps have the LLM-generated narration text.
    # Browser result steps do NOT have narration — they're execution results.
    confirmed_steps = confirmation.get("steps", [])
    script_steps = script_result.get("steps", [])

    # Use confirmed steps if they have narration data, otherwise use script steps
    steps = _pick_steps_with_narration(confirmed_steps, script_steps) or event.get("steps", [])

    # Filter to only steps that the browser actually completed successfully.
    # This keeps narration in sync with the video — no audio for steps that
    # were skipped or failed during browser automation.
    steps = _filter_to_completed_steps(steps, browser_result)

    # Video S3 key from browser execution result
    video_s3_key = browser_result.get("video_s3_key", "")

    if not request_id:
        raise ValueError("requestId is required")

    if not steps:
        logger.warning("No steps with narration found — returning empty result")
        return {
            "request_id": request_id,
            "segments": [],
            "voice_id": voice_id,
            "total_duration_ms": 0,
            "status": "SKIPPED",
        }

    logger.info(
        "Starting narration",
        request_id=request_id,
        steps=len(steps),
        video_key=video_s3_key,
        has_confirmed=bool(confirmed_steps),
        has_script=bool(script_steps),
    )

    # Phase 1: Generate narration audio segments via Polly
    generator = NarrationGenerator(voice_id=voice_id)
    result = generator.generate(request_id, steps)

    metrics.add_metric(name="NarrationGenerated", unit=MetricUnit.Count, value=1)

    # Phase 2: Mux narration audio into the video with timestamp alignment
    audio_keys = [s.audio_s3_key for s in result.segments if s.audio_s3_key]
    if video_s3_key and audio_keys:
        logger.info("Muxing narration into video", audio_segments=len(audio_keys))
        processor = PostProcessor()

        # Build timing map: step_number → start time in the encoded video (ms).
        # Prefer step_video_timing from the video encoder — it reflects the
        # actual video timeline after frame dedup and timestamp-aware encoding.
        # Fall back to cumulative wall-clock durations only if the encoder
        # didn't provide timing (e.g. older browser_automation version).
        step_timing: dict[int, int] = {}
        video_duration_ms: int = 0

        encoder_timing = browser_result.get("step_video_timing", {})
        if encoder_timing:
            # Keys may be strings after JSON round-trip through Step Functions
            step_timing = {int(k): int(v) for k, v in encoder_timing.items()}
            video_duration_ms = int(browser_result.get("video_duration_ms", 0))
            logger.info(
                "Using encoder-derived video timing",
                steps=len(step_timing),
                video_duration_ms=video_duration_ms,
            )
        else:
            # Fallback: accumulate wall-clock step durations
            step_results = browser_result.get("step_results", [])
            cumulative_ms = 0
            for sr in sorted(step_results, key=lambda x: int(x.get("step_number", 0))):
                try:
                    sn = int(sr.get("step_number", 0))
                    step_timing[sn] = cumulative_ms
                    cumulative_ms += int(sr.get("duration_ms", 0))
                except (ValueError, TypeError):
                    continue
            video_duration_ms = cumulative_ms
            logger.warning(
                "No encoder timing available — falling back to wall-clock durations",
                steps=len(step_timing),
            )

        # Map narration segments to their video timestamps
        segment_step_numbers = [s.step_number for s in result.segments if s.audio_s3_key]

        final_key = processor.merge_audio_video(
            request_id, video_s3_key, audio_keys,
            step_timing=step_timing,
            segment_step_numbers=segment_step_numbers,
            video_duration_ms=video_duration_ms,
        )
        logger.info("Final video with narration", s3_key=final_key)
        metrics.add_metric(name="NarrationMuxed", unit=MetricUnit.Count, value=1)
    else:
        logger.warning(
            "Skipping audio mux — no video or no audio segments",
            video_key=video_s3_key,
            audio_segments=len(audio_keys),
        )

    return result.model_dump()


def _pick_steps_with_narration(
    confirmed: list[dict], script: list[dict],
) -> list[dict]:
    """Pick the step list that has narration data.

    Confirmed steps may have been edited by the user and might lack
    narration fields. In that case, merge narration from the original
    script steps by step_number.
    """
    if not confirmed and not script:
        return []

    # If no confirmed steps, use script steps directly
    if not confirmed:
        return script

    # Check if confirmed steps already have narration text
    has_narration = any(
        (s.get("narration") or {}).get("text") for s in confirmed
    )
    if has_narration:
        return confirmed

    # Merge: use confirmed steps but inject narration from script steps
    if script:
        narration_by_step = {
            s.get("step_number"): s.get("narration", {})
            for s in script
            if (s.get("narration") or {}).get("text")
        }
        if narration_by_step:
            merged = []
            for step in confirmed:
                step_copy = dict(step)
                step_num = step_copy.get("step_number")
                if step_num in narration_by_step and not (step_copy.get("narration") or {}).get("text"):
                    step_copy["narration"] = narration_by_step[step_num]
                merged.append(step_copy)
            return merged

    return confirmed



def _filter_to_completed_steps(
    steps: list[dict], browser_result: dict,
) -> list[dict]:
    """Keep only steps that the browser automation completed successfully.

    The browserResult.step_results array contains per-step success/failure
    info.  If a step failed or was skipped, we drop it from the narration
    so the audio timeline matches the video.

    NOTE: step_number may be int in browser results but str in script/confirmed
    steps (or vice-versa).  We normalise to int for comparison.
    """
    step_results = browser_result.get("step_results", [])
    if not step_results:
        # No browser result data — narrate everything (best effort)
        return steps

    completed_step_numbers: set[int] = set()
    for sr in step_results:
        if sr.get("success", False):
            try:
                completed_step_numbers.add(int(sr.get("step_number", 0)))
            except (ValueError, TypeError):
                continue

    if not completed_step_numbers:
        return steps

    filtered: list[dict] = []
    for s in steps:
        try:
            sn = int(s.get("step_number", -1))
        except (ValueError, TypeError):
            continue
        if sn in completed_step_numbers:
            filtered.append(s)

    logger.info(
        "Filtered narration to completed steps",
        total_script_steps=len(steps),
        completed_browser_steps=len(completed_step_numbers),
        narration_steps=len(filtered),
    )

    return filtered

