"""Tests for DemoService."""

from unittest.mock import MagicMock, patch


@patch("src.services.demo_service.sfn")
@patch("src.services.demo_service.dynamodb")
def test_create_demo(mock_ddb, mock_sfn):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table
    mock_sfn.start_execution.return_value = {"executionArn": "arn:test"}

    from src.models.demo_request import CreateDemoRequest
    from src.services.demo_service import DemoService

    svc = DemoService()
    request = CreateDemoRequest(
        target_url="https://example.com",
        description="Test demo description for validation",
    )
    result = svc.create_demo(request, "user-1")

    assert "demoId" in result
    assert result["status"] == "SUBMITTED"
    mock_table.put_item.assert_called_once()
    mock_sfn.start_execution.assert_called_once()


@patch("src.services.demo_service.dynamodb")
def test_get_demo(mock_ddb):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {"Item": {"requestId": "d-1", "status": "COMPLETED"}}
    mock_ddb.Table.return_value = mock_table

    from src.services.demo_service import DemoService

    svc = DemoService()
    item = svc.get_demo("d-1")
    assert item["requestId"] == "d-1"


@patch("src.services.demo_service.dynamodb")
def test_get_demo_not_found(mock_ddb):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {}
    mock_ddb.Table.return_value = mock_table

    from src.services.demo_service import DemoService

    svc = DemoService()
    assert svc.get_demo("missing") is None


@patch("src.services.demo_service.dynamodb")
def test_delete_demo(mock_ddb):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    from src.services.demo_service import DemoService

    svc = DemoService()
    assert svc.delete_demo("d-1") is True
    mock_table.delete_item.assert_called_once()
