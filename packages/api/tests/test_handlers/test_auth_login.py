"""Tests for POST /api/auth/login handler."""

import hashlib
import json
import os
from unittest.mock import MagicMock, patch

TEST_API_KEY = "test-api-key-12345"
TEST_API_KEY_HASH = hashlib.sha256(TEST_API_KEY.encode()).hexdigest()


@patch.dict(os.environ, {
    "API_KEY_HASH": TEST_API_KEY_HASH,
    "VIDEO_DISTRIBUTION_DOMAIN": "",
    "CF_KEY_PAIR_ID": "",
    "CF_PRIVATE_KEY_SECRET": "",
})
def test_login_success(api_gateway_event):
    from src.handlers.auth_login import handler

    event = api_gateway_event(
        method="POST",
        path="/api/auth/login",
        body=json.dumps({"api_key": TEST_API_KEY}),
    )
    result = handler(event, MagicMock())

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["authenticated"] is True
    assert "userId" in body


@patch.dict(os.environ, {"API_KEY_HASH": TEST_API_KEY_HASH})
def test_login_invalid_key(api_gateway_event):
    from src.handlers.auth_login import handler

    event = api_gateway_event(
        method="POST",
        body=json.dumps({"api_key": "wrong-key"}),
    )
    result = handler(event, MagicMock())
    assert result["statusCode"] == 401


def test_login_missing_body(api_gateway_event):
    from src.handlers.auth_login import handler

    event = api_gateway_event(method="POST", body="{}")
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400
