"""Progress reporting to orchestrator via DynamoDB state updates."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger

from .config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


class ProgressReporter:
    """Reports execution progress to DynamoDB for real-time tracking."""

    def __init__(self, request_id: str) -> None:
        self._request_id = request_id
        self._table = dynamodb.Table(get_table_name("demo-requests"))

    def report(self, current_step: int, total_steps: int, stage: str = "EXECUTING") -> None:
        """Update progress in DynamoDB."""
        now = datetime.now(UTC).isoformat()
        progress = {
            "currentStep": current_step,
            "totalSteps": total_steps,
            "percentage": round((current_step / total_steps) * 100) if total_steps else 0,
            "stage": stage,
            "updatedAt": now,
        }

        self._table.update_item(
            Key={"requestId": self._request_id},
            UpdateExpression="SET progress = :p, updatedAt = :u",
            ExpressionAttributeValues={":p": progress, ":u": now},
        )

    def report_error(self, step: int, error: str) -> None:
        """Report an error during execution."""
        now = datetime.now(UTC).isoformat()
        self._table.update_item(
            Key={"requestId": self._request_id},
            UpdateExpression="SET errorDetails = :e, updatedAt = :u",
            ExpressionAttributeValues={
                ":e": {"step": step, "message": error, "timestamp": now},
                ":u": now,
            },
        )
