"""Script execution orchestration — step-by-step browser automation via AgentCore."""

import asyncio
import time

from aws_lambda_powertools import Logger

from .action_performer import ActionPerformer
from .auth_handler import AuthHandler
from .browser_manager import BrowserManager
from .circuit_breaker import CircuitBreaker
from .error_recovery import ErrorRecovery
from .models import ExecutionResult, StepResult
from .popup_dismisser import PopupDismisser
from .progress_reporter import ProgressReporter
from .video_recorder import VideoRecorder

logger = Logger()

# Global execution timeout (seconds). Prevents runaway sessions.
# 8 minutes gives enough headroom for multi-page demos on heavy SPA
# sites (AWS, Bedrock, console pages) that need 5-10s per navigation.
MAX_EXECUTION_SECONDS = 480  # 8 minutes


class ScriptExecutor:
    """Orchestrates step-by-step script execution via AgentCore Browser."""

    def __init__(self, request_id: str, options: dict) -> None:
        self._request_id = request_id
        quality = options.get("video_quality", "1080p").lower()
        w, h = {"720p": (1280, 720), "1080p": (1920, 1080)}.get(quality, (1920, 1080))

        self._browser = BrowserManager(viewport_width=w, viewport_height=h)
        self._performer = ActionPerformer(self._browser)
        self._recovery = ErrorRecovery(self._browser)
        self._recorder = VideoRecorder(self._browser)
        self._reporter = ProgressReporter(request_id)
        self._circuit = CircuitBreaker()
        self._dismisser = PopupDismisser(self._browser)
        self._max_seconds = MAX_EXECUTION_SECONDS

    async def execute(self, steps: list[dict], auth_config: dict | None = None) -> ExecutionResult:
        """Execute all script steps through AgentCore Browser."""
        start = time.time()
        results: list[StepResult] = []
        completed = 0
        failed = 0
        skipped = 0
        session_id = ""

        try:
            # Start AgentCore Browser session (creates managed Chrome instance)
            session_id = await self._browser.start_session()
            logger.info("Browser session ready", session_id=session_id)

            # Handle authentication if configured
            if auth_config and auth_config.get("type") != "NONE":
                auth = AuthHandler()
                auth_ok = await auth.authenticate(self._browser, auth_config)
                if not auth_ok:
                    logger.error("Authentication failed")

            # Start CDP screencast recording
            await self._recorder.start()

            # Track overlay encounters so we can proactively dismiss before steps
            _overlay_seen = False
            # Track the expected URL so we can detect unexpected back-navigation
            _last_known_url = ""

            for step_data in steps:
                # Global timeout guard
                elapsed = time.time() - start
                if elapsed > self._max_seconds:
                    logger.warning(
                        "Global execution timeout reached",
                        elapsed=round(elapsed, 1),
                        max_seconds=self._max_seconds,
                        completed=completed,
                        total=len(steps),
                    )
                    remaining = len(steps) - (completed + failed + skipped)
                    skipped += remaining
                    break

                step_num = int(step_data.get("step_number", 0))
                action = step_data.get("action", {})
                target = step_data.get("target", {})
                is_critical = step_data.get("is_critical", True)

                if not self._circuit.can_execute():
                    logger.warning("Circuit breaker open, skipping step", step=step_num)
                    skipped += 1
                    continue

                action_type = action.get("type", "CLICK")
                action_value = action.get("value")
                target_selector = target.get("selector", "")
                target_url = target.get("url", "")

                # For NAVIGATE, the URL lives in target.url, not action.value
                if action_type == "NAVIGATE" and not action_value:
                    action_value = target_url

                # Proactively dismiss overlays before any interactive step.
                if action_type in ("CLICK", "HOVER", "TYPE", "SELECT") and _overlay_seen:
                    await self._dismisser.dismiss_all()

                # Before interactive steps, verify we're still on the expected page.
                # If the browser navigated away unexpectedly (SPA redirect to homepage),
                # recover by navigating back to where we should be.
                if _last_known_url and action_type in ("CLICK", "HOVER", "TYPE", "SELECT"):
                    current_url = self._browser.page.url
                    if self._is_unexpected_navigation(current_url, _last_known_url):
                        logger.warning(
                            "Unexpected navigation detected — recovering",
                            expected=_last_known_url[:100],
                            actual=current_url[:100],
                            step=step_num,
                        )
                        try:
                            await self._browser.navigate(_last_known_url)
                            await asyncio.sleep(0.5)
                        except Exception as nav_err:
                            logger.warning("Recovery navigation failed", error=str(nav_err)[:100])

                self._reporter.report(step_num, len(steps))
                step_start = time.time()

                # Mark this step's start in the video timeline
                self._recorder.mark_step_start(step_num)

                try:
                    await self._performer.perform(
                        action_type,
                        target_selector,
                        action_value,
                    )

                    # After navigation, proactively dismiss popups/overlays
                    if action_type == "NAVIGATE":
                        dismissed = await self._dismisser.dismiss_all()
                        if dismissed > 0:
                            _overlay_seen = True

                    # Track URL after navigation or clicks that change pages
                    if action_type in ("NAVIGATE", "CLICK"):
                        new_url = self._browser.page.url
                        # For CLICK steps with an expected target URL, verify we arrived
                        if action_type == "CLICK" and target_url:
                            if not self._url_matches_target(new_url, target_url):
                                logger.warning(
                                    "Click did not reach expected URL — navigating directly",
                                    expected=target_url[:100],
                                    actual=new_url[:100],
                                    step=step_num,
                                )
                                try:
                                    await self._browser.navigate(target_url)
                                    await asyncio.sleep(0.5)
                                    new_url = self._browser.page.url
                                except Exception as exc:
                                    # Best effort — log and continue with wherever we are.
                                    logger.debug(
                                        "URL recovery navigation failed",
                                        error=str(exc)[:120],
                                    )
                        _last_known_url = new_url

                    await self._recorder.capture_frame()
                    self._circuit.record_success()
                    completed += 1
                    results.append(StepResult(
                        step_number=step_num,
                        success=True,
                        duration_ms=int((time.time() - step_start) * 1000),
                    ))
                except Exception as e:
                    error_msg = str(e)
                    is_overlay_block = "intercepts pointer events" in error_msg

                    logger.warning("Step failed", step=step_num, error=error_msg[:200], overlay_block=is_overlay_block)

                    # If overlay is blocking, dismiss and retry immediately
                    if is_overlay_block:
                        _overlay_seen = True
                        dismissed = await self._dismisser.dismiss_all()
                        if dismissed > 0:
                            logger.info("Dismissed popups, retrying step", step=step_num, dismissed=dismissed)
                            try:
                                await self._performer.perform(
                                    action_type,
                                    target_selector,
                                    action_value or target_url,
                                )
                                await self._recorder.capture_frame()
                                self._circuit.record_success()
                                completed += 1
                                results.append(StepResult(
                                    step_number=step_num,
                                    success=True,
                                    duration_ms=int((time.time() - step_start) * 1000),
                                ))
                                continue
                            except Exception as exc:
                                # Fall through to normal recovery.
                                logger.debug(
                                    "Retry after popup dismiss failed",
                                    step=step_num,
                                    error=str(exc)[:120],
                                )

                    # For CLICK steps with a target URL, try direct navigation as recovery
                    if action_type == "CLICK" and target_url:
                        logger.info("Click failed — trying direct navigation", url=target_url[:100], step=step_num)
                        try:
                            await self._browser.navigate(target_url)
                            await asyncio.sleep(0.5)
                            _last_known_url = self._browser.page.url
                            await self._recorder.capture_frame()
                            self._circuit.record_success()
                            completed += 1
                            results.append(StepResult(
                                step_number=step_num,
                                success=True,
                                duration_ms=int((time.time() - step_start) * 1000),
                            ))
                            continue
                        except Exception as nav_err:
                            logger.warning("Direct navigation fallback also failed", error=str(nav_err)[:100])

                    self._circuit.record_failure()
                    success, recovery_attempts = await self._recovery.recover(
                        step_num,
                        target_selector,
                        target.get("alternate_selectors", []),
                        action_type,
                        is_critical,
                        last_error=error_msg,
                    )
                    if success:
                        completed += 1
                    elif is_critical:
                        failed += 1
                    else:
                        skipped += 1
                    results.append(StepResult(
                        step_number=step_num,
                        success=success,
                        duration_ms=int((time.time() - step_start) * 1000),
                        recovery_attempts=recovery_attempts,
                        error=error_msg if not success else None,
                    ))

            # Stop CDP screencast and encode video
            await self._recorder.stop()

        finally:
            # Close browser session
            await self._browser.close()

        # Upload encoded video to S3
        video_key = ""
        if session_id:
            video_key = self._recorder.upload_metadata(self._request_id, session_id)

        duration = time.time() - start
        return ExecutionResult(
            request_id=self._request_id,
            total_steps=len(steps),
            completed_steps=completed,
            failed_steps=failed,
            skipped_steps=skipped,
            step_results=results,
            video_s3_key=video_key,
            duration_seconds=round(duration, 2),
            success=failed == 0,
            step_video_timing=self._recorder.get_step_video_timing(),
            video_duration_ms=self._recorder.get_video_duration_ms(),
        )

    @staticmethod
    def _is_unexpected_navigation(current_url: str, expected_url: str) -> bool:
        """Detect if the browser navigated away unexpectedly (e.g. back to homepage).

        Returns True if the current URL looks like a homepage/root page but
        the expected URL was a deeper page.
        """
        from urllib.parse import urlparse
        current = urlparse(current_url)
        expected = urlparse(expected_url)

        # Same domain, but current is at root while expected was deeper
        if current.netloc == expected.netloc:
            current_depth = len([p for p in current.path.strip("/").split("/") if p])
            expected_depth = len([p for p in expected.path.strip("/").split("/") if p])
            if current_depth == 0 and expected_depth > 0:
                return True

        # Different domain entirely (redirected away)
        if current.netloc != expected.netloc and expected.netloc:
            return True

        return False

    @staticmethod
    def _url_matches_target(actual_url: str, target_url: str) -> bool:
        """Check if the actual URL reasonably matches the target URL.

        Allows for query params, trailing slashes, and minor differences.
        """
        from urllib.parse import urlparse
        actual = urlparse(actual_url)
        target = urlparse(target_url)

        # Check if the target path is contained in the actual path
        actual_path = actual.path.rstrip("/").lower()
        target_path = target.path.rstrip("/").lower()

        if target_path and target_path in actual_path:
            return True

        # Check if domains match and paths are close
        if actual.netloc == target.netloc and actual_path == target_path:
            return True

        return False
