"""Tests for GET /api/demos/stats handler."""

import json
from unittest.mock import MagicMock, patch


def _with_auth(event: dict) -> dict:
    """Inject an authorizer context so the handler can resolve a userId."""
    event = dict(event)
    rc = dict(event.get("requestContext") or {})
    rc["authorizer"] = {"userId": "user-test123abc"}
    event["requestContext"] = rc
    return event


@patch("src.handlers.get_demo_stats.dynamodb")
def test_stats_returns_aggregates(mock_ddb, api_gateway_event):
    """Single page response feeds the status counters."""
    mock_table = MagicMock()
    mock_table.query.return_value = {
        "Items": [
            {"status": "COMPLETED", "completedAt": "2099-01-01T00:00:00Z"},
            {"status": "FAILED", "updatedAt": "2099-01-01T00:00:00Z"},
            {"status": "EXECUTING"},
        ],
        # No LastEvaluatedKey — single page.
    }
    mock_ddb.Table.return_value = mock_table

    from src.handlers.get_demo_stats import handler

    event = _with_auth(api_gateway_event(path="/api/demos/stats"))
    result = handler(event, MagicMock())

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["totalDemos"] == 3
    assert body["statusBreakdown"]["EXECUTING"] == 1
    assert body["inProgress"] == 1


@patch("src.handlers.get_demo_stats.dynamodb")
def test_stats_paginates_query(mock_ddb, api_gateway_event):
    """When DynamoDB returns LastEvaluatedKey, the handler must keep
    paging until it's gone — otherwise the stats undercount.
    """
    mock_table = MagicMock()

    page1 = {
        "Items": [{"status": "COMPLETED", "completedAt": "2099-01-01T00:00:00Z"}] * 50,
        "LastEvaluatedKey": {"requestId": "page1-last", "userId": "user-test123abc"},
    }
    page2 = {
        "Items": [{"status": "FAILED", "updatedAt": "2099-01-01T00:00:00Z"}] * 30,
        # No LastEvaluatedKey on the second page → stop.
    }
    mock_table.query.side_effect = [page1, page2]
    mock_ddb.Table.return_value = mock_table

    from src.handlers.get_demo_stats import handler

    event = _with_auth(api_gateway_event(path="/api/demos/stats"))
    result = handler(event, MagicMock())

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    # 50 from page 1 + 30 from page 2 — without pagination this would be 50.
    assert body["totalDemos"] == 80
    # The handler must have invoked query twice (once per page) and the
    # second call must carry ExclusiveStartKey.
    assert mock_table.query.call_count == 2
    second_call_kwargs = mock_table.query.call_args_list[1].kwargs
    assert second_call_kwargs.get("ExclusiveStartKey") == page1["LastEvaluatedKey"]


def test_stats_unauthorized_when_no_authorizer_context(api_gateway_event):
    from src.handlers.get_demo_stats import handler

    event = api_gateway_event(path="/api/demos/stats")  # no authorizer context
    result = handler(event, MagicMock())
    assert result["statusCode"] == 401
