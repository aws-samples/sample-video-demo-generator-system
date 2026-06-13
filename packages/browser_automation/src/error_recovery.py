"""5-level error recovery cascade for browser automation."""

import asyncio

from aws_lambda_powertools import Logger

from .browser_manager import BrowserManager
from .models import RecoveryAttempt, RecoveryStrategy

logger = Logger()


class ErrorRecovery:
    """Implements tiered error recovery for browser automation."""

    def __init__(self, browser: BrowserManager) -> None:
        self._browser = browser

    async def recover(
        self,
        step_number: int,
        selector: str,
        alternate_selectors: list[str],
        action_type: str,
        is_critical: bool,
        last_error: str = "",
    ) -> tuple[bool, list[RecoveryAttempt]]:
        """Execute recovery cascade. Returns (success, attempts).

        ``last_error`` is the message from the failed primary attempt.
        We use it to skip Level 1 (same-selector retry) when the
        failure was a ``wait_for_selector: Timeout`` — repeating the
        same wait against the same hidden element would just burn
        another 8 s for no benefit. The remaining levels (alternate
        selectors, text-based fallback, skip) still run.
        """
        attempts: list[RecoveryAttempt] = []

        # For non-interactive actions (SCROLL, WAIT, SCREENSHOT), just retry once
        if action_type in ("SCROLL", "WAIT", "SCREENSHOT", "PRESS_KEY"):
            try:
                await asyncio.sleep(1)
                await self._retry_action(action_type, selector)
                attempts.append(RecoveryAttempt(
                    attempt_number=1,
                    strategy=RecoveryStrategy.RETRY_SAME,
                    success=True,
                    details=f"Retry {action_type} succeeded",
                ))
                return True, attempts
            except Exception:
                attempts.append(RecoveryAttempt(
                    attempt_number=1,
                    strategy=RecoveryStrategy.RETRY_SAME,
                    success=False,
                    details=f"Retry {action_type} failed",
                ))
                if not is_critical:
                    attempts.append(RecoveryAttempt(
                        attempt_number=2,
                        strategy=RecoveryStrategy.SKIP_STEP,
                        success=True,
                        details="Non-critical step skipped",
                    ))
                    return True, attempts
                return False, attempts

        # Level 1: Retry with the SAME selector — but only when there's
        # a reasonable chance it will succeed. If the primary attempt
        # already exhausted ``wait_for_selector`` (i.e. the element was
        # missing or hidden for the full timeout), retrying immediately
        # against the same selector just burns another timeout for no
        # benefit. Skip straight to alternate selectors / text fallback.
        is_visibility_timeout = (
            "wait_for_selector" in last_error.lower()
            and ("timeout" in last_error.lower() or "hidden" in last_error.lower())
        )

        if is_visibility_timeout:
            attempts.append(RecoveryAttempt(
                attempt_number=len(attempts) + 1,
                strategy=RecoveryStrategy.RETRY_SAME,
                success=False,
                details="Skipped — primary attempt already timed out on visibility",
            ))
        else:
            try:
                await asyncio.sleep(1)
                await self._perform_click_action(action_type, selector)
                attempts.append(RecoveryAttempt(
                    attempt_number=len(attempts) + 1,
                    strategy=RecoveryStrategy.RETRY_SAME,
                    success=True,
                    details="Retry succeeded",
                ))
                return True, attempts
            except Exception:
                attempts.append(RecoveryAttempt(
                    attempt_number=len(attempts) + 1,
                    strategy=RecoveryStrategy.RETRY_SAME,
                    success=False,
                    details="Retry failed",
                ))

        # Level 2: Alternate selectors
        for alt in alternate_selectors:
            try:
                await self._perform_click_action(action_type, alt)
                attempts.append(RecoveryAttempt(
                    attempt_number=len(attempts) + 1,
                    strategy=RecoveryStrategy.ALTERNATE_SELECTOR,
                    success=True,
                    details=f"Alternate selector '{alt}' worked",
                ))
                return True, attempts
            except Exception:
                attempts.append(RecoveryAttempt(
                    attempt_number=len(attempts) + 1,
                    strategy=RecoveryStrategy.ALTERNATE_SELECTOR,
                    success=False,
                ))

        # Level 3: Text-based fallback (try finding element by visible text)
        try:
            page = self._browser.page
            # Extract text hint from selector using multiple strategies
            text_hint = self._extract_text_hint(selector)
            if text_hint:
                text_el = page.get_by_text(text_hint, exact=False)
                await text_el.first.click(timeout=5000)
                attempts.append(RecoveryAttempt(
                    attempt_number=len(attempts) + 1,
                    strategy=RecoveryStrategy.AI_PATHFINDING,
                    success=True,
                    details=f"Text-based fallback succeeded with '{text_hint[:30]}'",
                ))
                return True, attempts
        except Exception:
            attempts.append(RecoveryAttempt(
                attempt_number=len(attempts) + 1,
                strategy=RecoveryStrategy.AI_PATHFINDING,
                success=False,
                details="Text-based fallback failed",
            ))

        # Level 4: Skip (non-critical only)
        if not is_critical:
            attempts.append(RecoveryAttempt(
                attempt_number=len(attempts) + 1,
                strategy=RecoveryStrategy.SKIP_STEP,
                success=True,
                details="Non-critical step skipped",
            ))
            return True, attempts

        return False, attempts

    async def _perform_click_action(self, action_type: str, selector: str) -> None:
        """Perform a click-like action (CLICK, HOVER, SELECT)."""
        match action_type:
            case "HOVER":
                await self._browser.hover(selector, timeout=8000)
            case "SELECT":
                await self._browser.select_option(selector, "")
            case _:
                await self._browser.click(selector, timeout=8000)

    @staticmethod
    def _extract_text_hint(selector: str) -> str:
        """Extract visible text from a CSS selector for text-based fallback.

        Handles patterns like:
        - a:has-text('Products')  → Products
        - text=Products           → Products
        - [aria-label="Sign in"]  → Sign in
        - a[href*="/bedrock"]     → bedrock
        - button.my-class         → (empty — no text hint)
        """
        import re

        # :has-text('...') or :has-text("...")
        m = re.search(r":has-text\(['\"](.+?)['\"]\)", selector)
        if m:
            return m.group(1)

        # text=... (Playwright text selector)
        m = re.search(r"^text=(.+)$", selector, re.IGNORECASE)
        if m:
            return m.group(1).strip("'\"")

        # [aria-label="..."]
        m = re.search(r'\[aria-label=["\'](.+?)["\']\]', selector)
        if m:
            return m.group(1)

        # Quoted strings inside selector (generic fallback)
        m = re.search(r"['\"]([^'\"]{2,})['\"]", selector)
        if m:
            return m.group(1)

        return ""

    async def _retry_action(self, action_type: str, selector: str) -> None:
        """Retry a non-click action."""
        match action_type:
            case "SCROLL":
                await self._browser.scroll("down", 500)
            case "WAIT":
                await asyncio.sleep(1)
            case "SCREENSHOT":
                await self._browser.screenshot()
            case "PRESS_KEY":
                await self._browser.page.keyboard.press("Enter")
            case _:
                await self._browser.click(selector, timeout=5000)
