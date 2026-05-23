"""Tests for DemoRepository with moto DynamoDB mocks."""

from unittest.mock import MagicMock, patch


@patch("src.repositories.demo_repository.dynamodb")
def test_put_item(mock_ddb):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    from src.repositories.demo_repository import DemoRepository

    repo = DemoRepository()
    repo.put({"requestId": "d-1", "status": "SUBMITTED"})
    mock_table.put_item.assert_called_once_with(Item={"requestId": "d-1", "status": "SUBMITTED"})


@patch("src.repositories.demo_repository.dynamodb")
def test_get_item(mock_ddb):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {"Item": {"requestId": "d-1"}}
    mock_ddb.Table.return_value = mock_table

    from src.repositories.demo_repository import DemoRepository

    repo = DemoRepository()
    assert repo.get("d-1") == {"requestId": "d-1"}


@patch("src.repositories.demo_repository.dynamodb")
def test_get_item_not_found(mock_ddb):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {}
    mock_ddb.Table.return_value = mock_table

    from src.repositories.demo_repository import DemoRepository

    repo = DemoRepository()
    assert repo.get("missing") is None


@patch("src.repositories.demo_repository.dynamodb")
def test_delete_item(mock_ddb):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    from src.repositories.demo_repository import DemoRepository

    repo = DemoRepository()
    repo.delete("d-1")
    mock_table.delete_item.assert_called_once_with(Key={"requestId": "d-1"})


@patch("src.repositories.demo_repository.dynamodb")
def test_update_status(mock_ddb):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    from src.repositories.demo_repository import DemoRepository

    repo = DemoRepository()
    repo.update_status("d-1", "COMPLETED")
    mock_table.update_item.assert_called_once()
