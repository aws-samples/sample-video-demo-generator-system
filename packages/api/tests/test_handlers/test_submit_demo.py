"""Tests for POST /api/demos handler."""

import json
from unittest.mock import MagicMock, patch

import pytest


def _with_auth(event: dict) -> dict:
    """Inject an authorizer context so the handler can resolve a userId."""
    event = dict(event)
    rc = dict(event.get("requestContext") or {})
    rc["authorizer"] = {"userId": "user-test123abc"}
    event["requestContext"] = rc
    return event


@pytest.fixture
def submit_event(api_gateway_event):
    return _with_auth(api_gateway_event(
        method="POST",
        path="/api/demos",
        body=json.dumps({
            "target_url": "https://example.com",
            "description": "Test demo for video generation",
            "options": {"voice_id": "Joanna", "quality": "STANDARD"},
        }),
    ))


@patch("src.handlers.submit_demo.sfn")
@patch("src.handlers.submit_demo.dynamodb")
def test_submit_demo_success(mock_ddb, mock_sfn, submit_event):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table
    mock_sfn.start_execution.return_value = {"executionArn": "arn:aws:states:us-east-1:123:exec"}

    from src.handlers.submit_demo import handler

    result = handler(submit_event, MagicMock())

    assert result["statusCode"] == 202
    body = json.loads(result["body"])
    assert "demoId" in body
    assert body["status"] == "SUBMITTED"
    mock_table.put_item.assert_called_once()
    mock_sfn.start_execution.assert_called_once()


@patch("src.handlers.submit_demo.sfn")
@patch("src.handlers.submit_demo.dynamodb")
def test_submit_demo_invalid_body(mock_ddb, mock_sfn, api_gateway_event):
    from src.handlers.submit_demo import handler

    event = _with_auth(api_gateway_event(method="POST", body="not json{"))
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400


@patch("src.handlers.submit_demo.sfn")
@patch("src.handlers.submit_demo.dynamodb")
def test_submit_demo_missing_url(mock_ddb, mock_sfn, api_gateway_event):
    from src.handlers.submit_demo import handler

    event = _with_auth(api_gateway_event(method="POST", body=json.dumps({"description": "test description"})))
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400


def test_submit_demo_unauthorized_when_no_authorizer_context(api_gateway_event):
    """Without an authorizer context the handler must fail closed (401)."""
    from src.handlers.submit_demo import handler

    event = api_gateway_event(
        method="POST",
        body=json.dumps({
            "target_url": "https://example.com",
            "description": "Test demo for video generation",
        }),
    )
    # Note: no authorizer context injected
    result = handler(event, MagicMock())
    assert result["statusCode"] == 401


@patch("src.handlers.submit_demo.sfn")
@patch("src.handlers.submit_demo.dynamodb")
def test_submit_demo_rejects_private_target_url(mock_ddb, mock_sfn, api_gateway_event):
    """target_url that resolves to a private/IMDS address must be rejected."""
    from src.handlers.submit_demo import handler

    event = _with_auth(api_gateway_event(
        method="POST",
        body=json.dumps({
            "target_url": "http://169.254.169.254/latest/meta-data/",
            "description": "Should be rejected — IMDS endpoint",
        }),
    ))
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400
    body = json.loads(result["body"])
    assert body["error"] == "VALIDATION_ERROR"
