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


def test_recover_skips_l1_retry_on_visibility_timeout():
    """When the primary attempt already exhausted wait_for_selector,
    Level 1 (same-selector retry) is short-circuited as a no-op so we
    don't burn another 8 s timeout. The remaining levels still run."""
    recovery, browser = _make_recovery()

    # Browser click would succeed if it ran — but Level 1 should
    # NOT run because the primary error indicates a visibility timeout.
    # We expect the cascade to fall through to L2/L3/L4.
    browser.click = AsyncMock(return_value=None)

    visibility_err = (
        'Page.wait_for_selector: Timeout 8000ms exceeded.\n'
        'Call log:\n  - waiting for locator("#btn") to be visible'
    )

    success, attempts = asyncio.run(
        recovery.recover(1, "#btn", [], "CLICK", False, last_error=visibility_err)
    )

    # The first attempt should be a SKIPPED Level 1 (success=False with
    # the "Skipped" marker), not an actual click invocation.
    assert attempts, "expected at least one recorded attempt"
    first = attempts[0]
    assert first.strategy == RecoveryStrategy.RETRY_SAME
    assert first.success is False
    assert "Skipped" in (first.details or "")

    # browser.click must NOT have been invoked for Level 1 retry.
    # (It may be invoked at L3 text-based fallback, which is fine —
    # but L1 must not have called it.)
    # We can't assert browser.click.call_count == 0 because L3 may
    # still invoke it via _perform_click_action. So instead, we
    # assert the Level-1 attempt was the "Skipped" placeholder.
    # The non-critical skip path should still ultimately succeed.
    assert success is True


def test_recover_runs_l1_retry_on_non_visibility_error():
    """When the primary error is NOT a visibility timeout, the Level 1
    same-selector retry still runs (legacy behavior)."""
    recovery, browser = _make_recovery()
    browser.click = AsyncMock(return_value=None)

    success, attempts = asyncio.run(
        recovery.recover(
            1, "#btn", [], "CLICK", True,
            last_error="some other transient error",
        )
    )

    assert success is True
    assert any(
        a.strategy == RecoveryStrategy.RETRY_SAME and a.success
        for a in attempts
    ), "Level 1 same-selector retry should have run and succeeded"
