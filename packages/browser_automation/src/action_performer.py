"""Individual action execution using Playwright via AgentCore Browser."""

import asyncio

from aws_lambda_powertools import Logger

from .browser_manager import BrowserManager

logger = Logger()


class ActionPerformer:
    """Executes individual browser actions through Playwright."""

    def __init__(self, browser: BrowserManager) -> None:
        self._browser = browser

    async def perform(self, action_type: str, selector: str, value: str | None = None) -> None:
        """Execute a single browser action."""
        logger.info("Performing action", action_type=action_type, selector=selector[:80] if selector else "")

        match action_type:
            case "NAVIGATE":
                url = value or ""
                if not url.startswith(("http://", "https://")):
                    url = f"https://{url}"
                await self._browser.navigate(url)
                # Brief settle time for SPA routers to kick in
                await asyncio.sleep(0.5)
                # Wait for network to quiet down (best-effort, short timeout)
                try:
                    await self._browser.page.wait_for_load_state("networkidle", timeout=5000)
                except (asyncio.TimeoutError, Exception) as exc:
                    # Page may keep connections open — log at debug level so
                    # operators have visibility while keeping log noise low.
                    logger.debug("networkidle wait skipped", error=str(exc)[:120])

            case "CLICK":
                # Wait for element, then click
                await self._browser.wait_for_selector(selector, timeout=8000)
                await self._browser.click(selector, timeout=8000)
                # Brief settle for any page transition triggered by the click
                await asyncio.sleep(0.3)
                try:
                    await self._browser.page.wait_for_load_state("domcontentloaded", timeout=3000)
                except (asyncio.TimeoutError, Exception) as exc:
                    logger.debug("domcontentloaded wait skipped", error=str(exc)[:120])

            case "TYPE":
                await self._browser.wait_for_selector(selector, timeout=10000)
                await self._browser.type_text(selector, value or "")

            case "SELECT":
                await self._browser.wait_for_selector(selector, timeout=10000)
                await self._browser.select_option(selector, value or "")

            case "SCROLL":
                direction = "down"
                amount = 500
                if value:
                    parts = value.split(",")
                    direction = parts[0].strip().lower() if parts else "down"
                    amount = int(parts[1].strip()) if len(parts) > 1 and parts[1].strip().isdigit() else 500
                await self._browser.scroll(direction, amount)
                await asyncio.sleep(0.2)

            case "WAIT":
                wait_ms = int(value) if value and value.isdigit() else 1000
                # For longer waits (page transitions), capture intermediate
                # frames so the loaded page appears in the video recording.
                if wait_ms >= 2000:
                    intervals = max(2, wait_ms // 1000)
                    per_interval = wait_ms / intervals / 1000
                    for _ in range(intervals):
                        await asyncio.sleep(per_interval)
                else:
                    await asyncio.sleep(wait_ms / 1000)

            case "HOVER":
                await self._browser.wait_for_selector(selector, timeout=5000)
                await self._browser.hover(selector, timeout=5000)
                await asyncio.sleep(0.2)

            case "SCREENSHOT":
                await self._browser.screenshot()

            case "PRESS_KEY":
                await self._browser.page.keyboard.press(value or "Enter")

            case _:
                logger.warning("Unknown action type, skipping", action_type=action_type)
