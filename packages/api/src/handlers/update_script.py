"""PUT /api/demos/{id}/script — Update a demo script before confirmation."""

import json
from datetime import UTC, datetime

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
    """Update script steps. Only allowed when status is DRAFT."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "INVALID_JSON"})

    steps = body.get("steps")
    if not steps or not isinstance(steps, list):
        return _response(400, {"error": "MISSING_STEPS"})

    table = dynamodb.Table(get_table_name("demo-scripts"))

    # requestId is the partition key — direct get_item
    result = table.get_item(Key={"requestId": demo_id})
    script = result.get("Item")
    if not script:
        return _response(404, {"error": "SCRIPT_NOT_FOUND"})

    if script.get("status") not in ("DRAFT", "AWAITING_CONFIRMATION"):
        return _response(409, {"error": "SCRIPT_NOT_EDITABLE", "message": "Script is not editable"})

    now = datetime.now(UTC).isoformat()
    table.update_item(
        Key={"requestId": demo_id},
        UpdateExpression="SET steps = :s, updatedAt = :u",
        ExpressionAttributeValues={
            ":s": steps,
            ":u": now,
        },
    )

    logger.info("Script updated", demo_id=demo_id, step_count=len(steps))
    return _response(200, {"scriptId": script.get("scriptId", ""), "status": "DRAFT", "stepsCount": len(steps)})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
