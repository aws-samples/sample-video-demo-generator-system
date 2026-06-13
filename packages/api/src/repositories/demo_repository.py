"""DynamoDB operations for demo-requests table."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger
from boto3.dynamodb.conditions import Key

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class DemoRepository:
    """CRUD operations for the demo-requests DynamoDB table."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("demo-requests"))

    def put(self, item: dict) -> None:
        self._table.put_item(Item=item)

    def get(self, request_id: str) -> dict | None:
        result = self._table.get_item(Key={"requestId": request_id})
        return result.get("Item")

    def update_status(self, request_id: str, status: str, **extra: str) -> None:
        now = datetime.now(UTC).isoformat()
        expr = ["#s = :s", "updatedAt = :u"]
        names: dict = {"#s": "status"}
        values: dict = {":s": status, ":u": now}
        for k, v in extra.items():
            expr.append(f"{k} = :{k}")
            values[f":{k}"] = v
        self._table.update_item(
            Key={"requestId": request_id},
            UpdateExpression="SET " + ", ".join(expr),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    def delete(self, request_id: str) -> None:
        self._table.delete_item(Key={"requestId": request_id})

    def list_by_user(self, user_id: str, limit: int = 20) -> list[dict]:
        result = self._table.query(
            IndexName="userId-createdAt-index",
            KeyConditionExpression=Key("userId").eq(user_id),
            ScanIndexForward=False,
            Limit=limit,
        )
        return result.get("Items", [])
