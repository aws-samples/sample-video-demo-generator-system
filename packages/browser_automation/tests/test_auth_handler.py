"""Tests for authentication handler — Playwright-based auth via BrowserManager."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from src.auth_handler import AuthHandler


def _make_browser():
    browser = MagicMock()
    browser.navigate = AsyncMock()
    browser.type_text = AsyncMock()
    browser.click = AsyncMock()
    # Mock page.context for session auth
    mock_context = MagicMock()
    mock_context.add_cookies = AsyncMock()
    mock_page = MagicMock()
    mock_page.context = mock_context
    type(browser).page = PropertyMock(return_value=mock_page)
    return browser


def test_authenticate_none_type():
    handler = AuthHandler()
    browser = _make_browser()
    result = asyncio.run(handler.authenticate(browser, {"type": "NONE"}))
    assert result is True


def test_authenticate_unknown_type():
    handler = AuthHandler()
    browser = _make_browser()
    result = asyncio.run(handler.authenticate(browser, {"type": "UNKNOWN"}))
    assert result is False


def test_authenticate_session_type():
    handler = AuthHandler()
    browser = _make_browser()
    result = asyncio.run(handler.authenticate(browser, {"type": "SESSION", "cookies": [{"name": "sid", "value": "abc", "url": "https://example.com"}]}))
    assert result is True
    browser.page.context.add_cookies.assert_awaited_once()


def test_authenticate_session_no_cookies():
    handler = AuthHandler()
    browser = _make_browser()
    result = asyncio.run(handler.authenticate(browser, {"type": "SESSION"}))
    assert result is True


@patch("src.auth_handler.secrets")
def test_credential_auth_success(mock_secrets):
    mock_secrets.get_secret_value.return_value = {
        "SecretString": '{"username": "demo", "password": "pass123"}'
    }
    handler = AuthHandler()
    browser = _make_browser()

    config = {
        "type": "CREDENTIALS",
        "credentials": {
            "secretArn": "arn:aws:secretsmanager:us-east-1:123:secret:test",
            "loginUrl": "https://example.com/login",
            "usernameField": "username",
            "passwordField": "password",
        },
    }
    result = asyncio.run(handler.authenticate(browser, config))
    assert result is True
    browser.navigate.assert_awaited_once()
    assert browser.type_text.await_count == 2
    browser.click.assert_awaited_once()


@patch("src.auth_handler.secrets")
def test_credential_auth_missing_config(mock_secrets):
    handler = AuthHandler()
    browser = _make_browser()
    config = {"type": "CREDENTIALS", "credentials": {}}
    result = asyncio.run(handler.authenticate(browser, config))
    assert result is False
