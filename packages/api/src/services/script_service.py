"""Script retrieval, update, and confirmation with task token callback."""

import json
from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger

from ..utils.config import get_table_name

logger = Logger()

dynamodb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")


class ScriptService:
    """Manages demo script lifecycle."""

    def __init__(self) -> None:
        self._scripts = dynamodb.Table(get_table_name("demo-scripts"))
        self._demos = dynamodb.Table(get_table_name("demo-requests"))

    def get_script(self, request_id: str) -> dict | None:
        """Get script by requestId (partition key)."""
        result = self._scripts.get_item(Key={"requestId": request_id})
        return result.get("Item")

    def update_steps(self, request_id: str, steps: list[dict]) -> bool:
        """Update script steps (only if DRAFT or AWAITING_CONFIRMATION)."""
        now = datetime.now(UTC).isoformat()
        self._scripts.update_item(
            Key={"requestId": request_id},
            UpdateExpression="SET steps = :s, updatedAt = :u",
            ConditionExpression="#st IN (:draft, :awaiting)",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={":s": steps, ":u": now, ":draft": "DRAFT", ":awaiting": "AWAITING_CONFIRMATION"},
        )
        return True

    def confirm_script(self, request_id: str) -> dict:
        """Confirm script and send task token callback to resume workflow."""
        script = self.get_script(request_id)
        if not script:
            raise ValueError("Script not found")

        now = datetime.now(UTC).isoformat()
        self._scripts.update_item(
            Key={"requestId": request_id},
            UpdateExpression="SET #s = :s, confirmedAt = :c, updatedAt = :u",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "CONFIRMED", ":c": now, ":u": now},
        )

        # Resume Step Functions via task token
        demo = self._demos.get_item(Key={"requestId": request_id}).get("Item", {})
        task_token = demo.get("taskToken")
        if task_token:
            sfn.send_task_success(
                taskToken=task_token,
                output=json.dumps({
                    "scriptId": script.get("scriptId", ""),
                    "requestId": request_id,
                    "confirmed": True,
                    "steps": script.get("steps", []),
                }, default=str),
            )
            logger.info("Task token callback sent", request_id=request_id)

        return {"scriptId": script.get("scriptId", ""), "status": "CONFIRMED"}
