"""DynamoDB operations for user-settings table."""

import boto3
from aws_lambda_powertools import Logger

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class SettingsRepository:
    """CRUD operations for the user-settings DynamoDB table."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("user-settings"))

    def get(self, user_id: str) -> dict | None:
        result = self._table.get_item(Key={"userId": user_id})
        return result.get("Item")

    def put(self, item: dict) -> None:
        self._table.put_item(Item=item)
