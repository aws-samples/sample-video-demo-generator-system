"""DynamoDB operations for ws-connections table."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger
from boto3.dynamodb.conditions import Attr

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class ConnectionRepository:
    """CRUD operations for the ws-connections DynamoDB table."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("ws-connections"))

    def put(self, connection_id: str, user_id: str) -> None:
        now = datetime.now(UTC)
        self._table.put_item(Item={
            "connectionId": connection_id,
            "userId": user_id,
            "connectedAt": now.isoformat(),
            "ttl": int(now.timestamp()) + 86400,
        })

    def delete(self, connection_id: str) -> None:
        self._table.delete_item(Key={"connectionId": connection_id})

    def subscribe(self, connection_id: str, demo_id: str) -> None:
        self._table.update_item(
            Key={"connectionId": connection_id},
            UpdateExpression="SET subscribedDemoId = :d",
            ExpressionAttributeValues={":d": demo_id},
        )

    def get_by_demo(self, demo_id: str) -> list[dict]:
        result = self._table.scan(
            FilterExpression=Attr("subscribedDemoId").eq(demo_id),
        )
        return result.get("Items", [])
