"""DynamoDB operations for demo-scripts table."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class ScriptRepository:
    """CRUD operations for the demo-scripts DynamoDB table."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("demo-scripts"))

    def put(self, item: dict) -> None:
        self._table.put_item(Item=item)

    def get(self, request_id: str) -> dict | None:
        """Get script by requestId (partition key)."""
        result = self._table.get_item(Key={"requestId": request_id})
        return result.get("Item")

    def get_by_request(self, request_id: str) -> dict | None:
        """Alias for get() — requestId is the partition key."""
        return self.get(request_id)

    def update_status(self, request_id: str, status: str) -> None:
        now = datetime.now(UTC).isoformat()
        self._table.update_item(
            Key={"requestId": request_id},
            UpdateExpression="SET #s = :s, updatedAt = :u",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": status, ":u": now},
        )
