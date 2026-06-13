"""Automatic popup/overlay dismissal for common web patterns.

Detects and dismisses cookie consent banners, survey overlays, newsletter
modals, GDPR notices, and similar interruptions that block interaction
with the underlying page content.
"""

import asyncio

from aws_lambda_powertools import Logger

from .browser_manager import BrowserManager

logger = Logger()

# Common selectors for dismiss/accept/close buttons on overlays.
# Ordered by specificity — most common patterns first.
_DISMISS_SELECTORS = [
    # Cookie consent / GDPR banners
    "[id*='cookie'] button[id*='accept']",
    "[id*='cookie'] button[id*='agree']",
    "[id*='cookie'] button[id*='consent']",
    "[class*='cookie'] button[class*='accept']",
    "[class*='cookie'] button[class*='agree']",
    "[id*='consent'] button[id*='accept']",
    "[id*='consent'] button",
    "[class*='consent'] button[class*='accept']",
    "[id*='gdpr'] button[id*='accept']",
    "[class*='gdpr'] button",
    "[id*='privacy'] button[id*='accept']",
    # Generic overlay close buttons
    "[class*='overlay'] button[class*='close']",
    "[class*='modal'] button[class*='close']",
    "[class*='popup'] button[class*='close']",
    "[class*='banner'] button[class*='close']",
    "[class*='dialog'] button[class*='close']",
    # Aria-based close buttons
    "button[aria-label='Close']",
    "button[aria-label='close']",
    "button[aria-label='Dismiss']",
    "button[aria-label='dismiss']",
    "button[aria-label='Accept']",
    "button[aria-label='Accept all']",
    "button[aria-label='Accept All']",
    "button[aria-label='Accept cookies']",
    "button[aria-label='Accept all cookies']",
    # Survey / feedback overlays
    "[id*='survey'] button[class*='close']",
    "[id*='survey'] button[class*='dismiss']",
    "[id*='feedback'] button[class*='close']",
    "[class*='survey'] button[class*='close']",
    # Common CMP (Consent Management Platform) frameworks
    "#onetrust-accept-btn-handler",
    ".onetrust-close-btn-handler",
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
    "[data-testid='cookie-policy-manage-dialog-accept-button']",
    ".cc-btn.cc-dismiss",
    ".cc-compliance .cc-btn",
    # Generic "Accept" / "OK" / "Got it" / "No thanks" buttons
    "button:has-text('Accept all')",
    "button:has-text('Accept All')",
    "button:has-text('Accept cookies')",
    "button:has-text('I agree')",
    "button:has-text('Got it')",
    "button:has-text('OK')",
    "button:has-text('No thanks')",
    "button:has-text('No, thanks')",
    "button:has-text('Dismiss')",
    "button:has-text('Continue')",
    "button:has-text('Close')",
]

# JS snippet to remove common overlay elements by force
_JS_REMOVE_OVERLAYS = """
(() => {
    // Remove elements that look like overlays/modals
    const selectors = [
        '[class*="overlay"]', '[class*="modal"]', '[class*="popup"]',
        '[class*="cookie"]', '[class*="consent"]', '[class*="gdpr"]',
        '[class*="survey"]', '[class*="banner"][class*="cookie"]',
        '[id*="cookie"]', '[id*="consent"]', '[id*="survey"]',
        '[id*="onetrust"]', '[id*="CybotCookiebot"]',
        // BBC-specific backdrop that intercepts pointer events
        '[data-testid="backdrop"]',
        '[data-testid="cookie-banner"]',
        '[data-testid="consent-banner"]',
    ];
    let removed = 0;
    for (const sel of selectors) {
        for (const el of document.querySelectorAll(sel)) {
            const style = window.getComputedStyle(el);
            // Remove if it's a fixed/sticky/absolute overlay OR if it intercepts pointer events
            if (style.position === 'fixed' || style.position === 'sticky' ||
                style.position === 'absolute' || style.pointerEvents !== 'none') {
                el.remove();
                removed++;
            }
        }
    }
    // Also remove any backdrop/overlay that blocks pointer events
    for (const el of document.querySelectorAll('[class*="backdrop"], [class*="mask"], [data-testid*="backdrop"]')) {
        el.remove();
        removed++;
    }
    // Reset body overflow in case overlay locked scrolling
    document.body.style.overflow = 'auto';
    document.documentElement.style.overflow = 'auto';
    return removed;
})()
"""


class PopupDismisser:
    """Detects and dismisses popups/overlays that block page interaction."""

    def __init__(self, browser: BrowserManager) -> None:
        self._browser = browser

    async def dismiss_all(self) -> int:
        """Try to dismiss any visible popups/overlays. Returns count dismissed."""
        dismissed = 0

        # Phase 1: Try clicking known dismiss buttons (fast check — 150ms per selector)
        for selector in _DISMISS_SELECTORS:
            try:
                el = self._browser.page.locator(selector).first
                if await el.is_visible(timeout=150):
                    await el.click(timeout=1500)
                    dismissed += 1
                    logger.info("Dismissed popup via click", selector=selector)
                    await asyncio.sleep(0.2)
            except Exception as exc:
                # Selector miss is the common case (overlay not present); only
                # surface at debug to avoid log spam, then move on.
                logger.debug(
                    "Dismiss selector miss",
                    selector=selector,
                    error=str(exc)[:120],
                )
                continue

        # Phase 2: If no buttons worked, force-remove overlay elements via JS
        if dismissed == 0:
            try:
                removed = await self._browser.page.evaluate(_JS_REMOVE_OVERLAYS)
                if removed and removed > 0:
                    dismissed = removed
                    logger.info("Force-removed overlay elements via JS", count=removed)
            except Exception as e:
                logger.debug("JS overlay removal failed", error=str(e))

        # Phase 3: Press Escape as a last resort
        if dismissed == 0:
            try:
                await self._browser.page.keyboard.press("Escape")
                await asyncio.sleep(0.3)
                logger.debug("Pressed Escape to dismiss potential overlay")
            except Exception as exc:
                logger.debug("Escape press failed", error=str(exc)[:120])

        return dismissed
