"""Tests for action performer — Playwright-based actions via BrowserManager."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from src.action_performer import ActionPerformer


def _make_performer():
    browser = MagicMock()
    browser.navigate = AsyncMock()
    browser.click = AsyncMock()
    browser.type_text = AsyncMock()
    browser.select_option = AsyncMock()
    browser.scroll = AsyncMock()
    browser.hover = AsyncMock()
    browser.screenshot = AsyncMock(return_value=b"img")
    browser.wait_for_selector = AsyncMock()

    # Mock the page property for PRESS_KEY and post-action waits
    mock_page = MagicMock()
    mock_page.keyboard = MagicMock()
    mock_page.keyboard.press = AsyncMock()
    mock_page.wait_for_load_state = AsyncMock()
    mock_page.url = "https://example.com"
    type(browser).page = PropertyMock(return_value=mock_page)

    return ActionPerformer(browser), browser


def test_perform_navigate():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("NAVIGATE", "", "https://example.com"))
    browser.navigate.assert_awaited_once_with("https://example.com")


def test_perform_navigate_adds_https():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("NAVIGATE", "", "example.com"))
    browser.navigate.assert_awaited_once_with("https://example.com")


def test_perform_click():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("CLICK", "#btn"))
    browser.wait_for_selector.assert_awaited_once_with("#btn", timeout=8000)
    browser.click.assert_awaited_once_with("#btn", timeout=8000)


def test_perform_type():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("TYPE", "#input", "hello"))
    browser.wait_for_selector.assert_awaited_once_with("#input", timeout=10000)
    browser.type_text.assert_awaited_once_with("#input", "hello")


def test_perform_select():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("SELECT", "#dropdown", "option1"))
    browser.wait_for_selector.assert_awaited_once()
    browser.select_option.assert_awaited_once_with("#dropdown", "option1")


def test_perform_scroll():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("SCROLL", "", "down,300"))
    browser.scroll.assert_awaited_once_with("down", 300)


def test_perform_hover():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("HOVER", "#menu"))
    browser.wait_for_selector.assert_awaited_once_with("#menu", timeout=5000)
    browser.hover.assert_awaited_once_with("#menu", timeout=5000)


def test_perform_screenshot():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("SCREENSHOT", ""))
    browser.screenshot.assert_awaited_once()


def test_perform_wait():
    """WAIT should not raise."""
    performer, _ = _make_performer()
    asyncio.run(performer.perform("WAIT", "", "100"))


def test_perform_press_key():
    performer, browser = _make_performer()
    asyncio.run(performer.perform("PRESS_KEY", "", "Enter"))
    browser.page.keyboard.press.assert_awaited_once_with("Enter")


def test_perform_unknown_action():
    """Unknown action type should not raise."""
    performer, _ = _make_performer()
    asyncio.run(performer.perform("UNKNOWN_ACTION", "#x"))
