"""GET /api/demos/{id}/script — Get the generated demo script."""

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
    """Return the demo script for review/editing."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    # Fetch script from scripts table (requestId is the partition key)
    table = dynamodb.Table(get_table_name("demo-scripts"))
    result = table.get_item(Key={"requestId": demo_id})
    item = result.get("Item")
    if not item:
        return _response(404, {"error": "SCRIPT_NOT_FOUND"})

    return _response(200, {
        "scriptId": item.get("scriptId", ""),
        "requestId": item.get("requestId", demo_id),
        "steps": item.get("steps", []),
        "metadata": item.get("metadata"),
        "status": item.get("status"),
        "createdAt": item.get("createdAt"),
    })


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body, default=str),
    }
