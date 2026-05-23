"""Tests for GET /api/demos/{id}/status handler."""

import json
from unittest.mock import MagicMock, patch


@patch("src.handlers.get_demo_status.dynamodb")
def test_get_status_success(mock_ddb, api_gateway_event):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {
        "Item": {
            "requestId": "demo-123",
            "status": "ANALYZING",
            "currentStage": "WEBSITE_ANALYSIS",
            "updatedAt": "2026-01-01T00:00:00Z",
        }
    }
    mock_ddb.Table.return_value = mock_table

    from src.handlers.get_demo_status import handler

    event = api_gateway_event(path="/api/demos/demo-123", path_params={"id": "demo-123"})
    result = handler(event, MagicMock())

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["status"] == "ANALYZING"
    assert body["demoId"] == "demo-123"


@patch("src.handlers.get_demo_status.dynamodb")
def test_get_status_not_found(mock_ddb, api_gateway_event):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {}
    mock_ddb.Table.return_value = mock_table

    from src.handlers.get_demo_status import handler

    event = api_gateway_event(path="/api/demos/missing", path_params={"id": "missing"})
    result = handler(event, MagicMock())
    assert result["statusCode"] == 404


def test_get_status_missing_id(api_gateway_event):
    from src.handlers.get_demo_status import handler

    event = api_gateway_event(path="/api/demos//status", path_params={})
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400
