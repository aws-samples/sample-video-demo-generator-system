"""Tests for error recovery cascade — Playwright-based recovery."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, PropertyMock

from src.error_recovery import ErrorRecovery
from src.models import RecoveryStrategy


def _make_recovery():
    browser = MagicMock()
    browser.click = AsyncMock(side_effect=Exception("not found"))
    browser.screenshot = AsyncMock(return_value=b"img")
    browser.navigate = AsyncMock()
    browser.hover = AsyncMock(side_effect=Exception("not found"))

    # Mock page property for text-based fallback and page refresh
    mock_page = MagicMock()
    mock_page.reload = AsyncMock()
    mock_text_el = MagicMock()
    mock_text_el.first = MagicMock()
    mock_text_el.first.click = AsyncMock(side_effect=Exception("text not found"))
    mock_page.get_by_text = MagicMock(return_value=mock_text_el)
    type(browser).page = PropertyMock(return_value=mock_page)

    return ErrorRecovery(browser), browser


def test_recover_succeeds_on_retry():
    """Recovery succeeds when the Level 1 retry with same selector works."""
    recovery, browser = _make_recovery()
    # Level 1 retry succeeds — _perform_click_action calls click(selector, timeout=8000)
    browser.click = AsyncMock(return_value=None)
    success, attempts = asyncio.run(
        recovery.recover(1, "#btn", [], "CLICK", True)
    )
    assert success is True
    assert len(attempts) >= 1
    assert any(a.strategy == RecoveryStrategy.RETRY_SAME and a.success for a in attempts)


def test_recover_uses_alternate_selectors():
    """Recovery tries alternate selectors after retries fail."""
    recovery, browser = _make_recovery()

    async def click_side_effect(selector, timeout=10000):
        if selector == "#alt-btn":
            return None
        raise Exception("not found")

    browser.click = AsyncMock(side_effect=click_side_effect)
    success, attempts = asyncio.run(
        recovery.recover(1, "#btn", ["#alt-btn"], "CLICK", True)
    )
    assert success is True
    assert any(a.strategy == RecoveryStrategy.ALTERNATE_SELECTOR and a.success for a in attempts)


def test_recover_skips_non_critical():
    """Non-critical steps can be skipped after all recovery fails."""
    recovery, _ = _make_recovery()
    success, attempts = asyncio.run(
        recovery.recover(1, "#btn", [], "CLICK", False)
    )
    assert success is True
    assert any(a.strategy == RecoveryStrategy.SKIP_STEP for a in attempts)


def test_recover_fails_critical():
    """Critical steps fail after all recovery exhausted."""
    recovery, _ = _make_recovery()
    success, attempts = asyncio.run(
        recovery.recover(1, "#btn", [], "CLICK", True)
    )
    assert success is False
    assert len(attempts) > 0
