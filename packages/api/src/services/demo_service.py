"""Demo CRUD operations and Step Functions invocation."""

import json
import uuid
from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger

from ..models.demo_request import CreateDemoRequest, DemoStatus
from ..utils.config import get_state_machine_arn, get_table_name

logger = Logger()

dynamodb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")


class DemoService:
    """Service for demo lifecycle management."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("demo-requests"))

    def create_demo(self, request: CreateDemoRequest, user_id: str) -> dict:
        """Create a new demo request and start the workflow."""
        demo_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()

        item = {
            "requestId": demo_id,
            "userId": user_id,
            "targetUrl": str(request.target_url),
            "description": request.description,
            "status": DemoStatus.SUBMITTED,
            "options": request.options.model_dump(),
            "createdAt": now,
            "updatedAt": now,
        }
        self._table.put_item(Item=item)

        sfn.start_execution(
            stateMachineArn=get_state_machine_arn(),
            name=f"demo-{demo_id}",
            input=json.dumps({
                "requestId": demo_id,
                "userId": user_id,
                "targetUrl": str(request.target_url),
                "description": request.description,
                "options": request.options.model_dump(),
            }),
        )
        return {"demoId": demo_id, "status": DemoStatus.SUBMITTED}

    def get_demo(self, demo_id: str) -> dict | None:
        """Fetch a demo by ID."""
        result = self._table.get_item(Key={"requestId": demo_id})
        return result.get("Item")

    def update_status(self, demo_id: str, status: DemoStatus, **kwargs: str) -> None:
        """Update demo status and optional fields."""
        now = datetime.now(UTC).isoformat()
        expr_parts = ["#s = :s", "updatedAt = :u"]
        names: dict = {"#s": "status"}
        values: dict = {":s": status, ":u": now}

        for key, val in kwargs.items():
            expr_parts.append(f"{key} = :{key}")
            values[f":{key}"] = val

        self._table.update_item(
            Key={"requestId": demo_id},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    def delete_demo(self, demo_id: str) -> bool:
        """Delete a demo request."""
        self._table.delete_item(Key={"requestId": demo_id})
        return True

    def list_demos(self, user_id: str, limit: int = 20) -> list[dict]:
        """List demos for a user, sorted by creation date descending."""
        from boto3.dynamodb.conditions import Key

        result = self._table.query(
            IndexName="userId-createdAt-index",
            KeyConditionExpression=Key("userId").eq(user_id),
            ScanIndexForward=False,
            Limit=limit,
        )
        return result.get("Items", [])
