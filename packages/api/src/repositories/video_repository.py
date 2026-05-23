"""DynamoDB operations for video-metadata table."""

import boto3
from aws_lambda_powertools import Logger

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class VideoRepository:
    """CRUD operations for the video-metadata DynamoDB table."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("video-metadata"))

    def put(self, item: dict) -> None:
        self._table.put_item(Item=item)

    def get(self, request_id: str) -> dict | None:
        """Get video metadata by requestId (partition key)."""
        result = self._table.get_item(Key={"requestId": request_id})
        return result.get("Item")

    def get_by_request(self, request_id: str) -> dict | None:
        """Alias for get() — requestId is the partition key."""
        return self.get(request_id)

    def delete(self, request_id: str) -> None:
        self._table.delete_item(Key={"requestId": request_id})
