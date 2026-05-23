"""AgentCore Browser session management via bedrock_agentcore SDK + Playwright.

Connects to a remote Chrome instance managed by AgentCore Browser
over CDP.  Video recording is handled separately by VideoRecorder
using CDP screencast — no Playwright video recording needed.
"""

import os

from aws_lambda_powertools import Logger
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

logger = Logger()

REGION = os.environ.get("AWS_REGION", "us-east-1")
BROWSER_IDENTIFIER = os.environ.get("AGENTCORE_BROWSER_ID", "")


class BrowserManager:
    """Manages an AgentCore Browser session connected via Playwright CDP."""

    def __init__(self, viewport_width: int = 1920, viewport_height: int = 1080) -> None:
        self.viewport_width = viewport_width
        self.viewport_height = viewport_height
        self._client = None  # BrowserClient from bedrock_agentcore
        self._playwright = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._session_id: str | None = None

    async def start_session(self) -> str:
        """Start an AgentCore Browser session and connect Playwright over CDP."""
        from bedrock_agentcore.tools import browser_session

        identifier = BROWSER_IDENTIFIER or None
        logger.info(
            "Starting AgentCore Browser session",
            region=REGION,
            identifier=identifier,
            width=self.viewport_width,
            height=self.viewport_height,
        )

        # browser_session is a context manager that yields a BrowserClient
        self._client = browser_session(
            region=REGION,
            viewport={"width": self.viewport_width, "height": self.viewport_height},
            identifier=identifier,
        )
        client = self._client.__enter__()

        # Get CDP WebSocket URL and auth headers
        ws_url, headers = client.generate_ws_headers()
        self._session_id = client.session_id
        logger.info("AgentCore session started", session_id=self._session_id)

        # Connect Playwright over CDP
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.connect_over_cdp(
            ws_url, headers=headers
        )

        # Create a BrowserContext — no video recording here;
        # VideoRecorder uses CDP screencast for real-time capture.
        self._context = await self._browser.new_context(
            viewport={"width": self.viewport_width, "height": self.viewport_height},
            ignore_https_errors=True,
        )

        self._page = await self._context.new_page()

        logger.info("Playwright connected to AgentCore Browser")
        return self._session_id or ""

    @property
    def page(self) -> Page:
        """Return the active Playwright page."""
        if not self._page:
            raise RuntimeError("Browser session not started")
        return self._page

    async def navigate(self, url: str, wait_until: str = "networkidle") -> None:
        """Navigate to a URL.

        Uses ``networkidle`` by default so heavy SPA pages are fully rendered
        before the next step executes.  Falls back to ``domcontentloaded`` if
        ``networkidle`` times out (some pages keep long-polling connections
        open that prevent idle detection).
        """
        logger.info("Navigating", url=url, wait_until=wait_until)
        try:
            await self.page.goto(url, wait_until=wait_until, timeout=20000)
        except Exception as e:
            if "networkidle" in wait_until:
                logger.warning("networkidle timed out, falling back to domcontentloaded", url=url, error=str(e)[:120])
                await self.page.goto(url, wait_until="domcontentloaded", timeout=15000)
            else:
                raise

    async def click(self, selector: str, timeout: int = 5000) -> None:
        """Click an element by CSS selector."""
        await self.page.click(selector, timeout=timeout)

    async def type_text(self, selector: str, text: str, delay: int = 50) -> None:
        """Type text into an element with realistic keystroke delay."""
        await self.page.fill(selector, "")
        await self.page.type(selector, text, delay=delay)

    async def scroll(self, direction: str = "down", amount: int = 500) -> None:
        """Scroll the page."""
        delta = amount if direction == "down" else -amount
        await self.page.mouse.wheel(0, delta)

    async def hover(self, selector: str, timeout: int = 5000) -> None:
        """Hover over an element."""
        await self.page.hover(selector, timeout=timeout)

    async def select_option(self, selector: str, value: str) -> None:
        """Select a dropdown option."""
        await self.page.select_option(selector, value)

    async def wait_for_selector(self, selector: str, timeout: int = 10000) -> None:
        """Wait for an element to appear."""
        await self.page.wait_for_selector(selector, timeout=timeout)

    async def screenshot(self) -> bytes:
        """Take a full-page screenshot."""
        return await self.page.screenshot(full_page=False)

    async def evaluate(self, expression: str) -> object:
        """Evaluate JavaScript in the page context."""
        return await self.page.evaluate(expression)

    async def close(self) -> None:
        """Close Playwright and the AgentCore session.

        Each step is a best-effort cleanup — if one teardown fails we still
        want subsequent ones to run, otherwise leaked browser resources
        accumulate. Failures are logged at debug level rather than swallowed
        silently so operators retain visibility.
        """
        try:
            if self._page:
                await self._page.close()
        except Exception as exc:
            logger.debug("Error closing page", error=str(exc)[:120])
        try:
            if self._context:
                await self._context.close()
        except Exception as e:
            logger.warning("Error closing context", error=str(e))
        try:
            if self._browser:
                await self._browser.close()
        except Exception as exc:
            logger.debug("Error closing browser", error=str(exc)[:120])
        try:
            if self._playwright:
                await self._playwright.stop()
        except Exception as exc:
            logger.debug("Error stopping playwright", error=str(exc)[:120])
        try:
            if self._client:
                self._client.__exit__(None, None, None)
                logger.info("AgentCore Browser session closed", session_id=self._session_id)
        except Exception as e:
            logger.warning("Error closing AgentCore session", error=str(e))
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None
        self._client = None
