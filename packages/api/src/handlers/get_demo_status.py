"""GET /api/demos/{id}/status — Get demo generation status."""

import json

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.config import get_table_name
from ..utils.cors import cors_headers

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Return current status and progress for a demo."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    table = dynamodb.Table(get_table_name("demo-requests"))
    result = table.get_item(Key={"requestId": demo_id})
    item = result.get("Item")
    if not item:
        return _response(404, {"error": "NOT_FOUND", "message": f"Demo {demo_id} not found"})

    return _response(200, {
        "demoId": item.get("requestId", demo_id),
        "status": item.get("status", "UNKNOWN"),
        "currentStage": item.get("currentStage"),
        "progress": item.get("progress"),
        "updatedAt": item.get("updatedAt"),
        "error": item.get("errorDetails"),
    })


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body, default=str),
    }
