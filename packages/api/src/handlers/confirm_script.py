"""POST /api/demos/{id}/script/confirm — Confirm script and resume workflow."""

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
sfn = boto3.client("stepfunctions")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Confirm the script and send task token callback to resume Step Functions."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    # Get the script (requestId is the partition key)
    scripts_table = dynamodb.Table(get_table_name("demo-scripts"))
    result = scripts_table.get_item(Key={"requestId": demo_id})
    script = result.get("Item")
    if not script:
        return _response(404, {"error": "SCRIPT_NOT_FOUND"})

    if script.get("status") not in ("DRAFT", "AWAITING_CONFIRMATION", "CONFIRMED"):
        return _response(409, {"error": "SCRIPT_NOT_CONFIRMABLE"})

    now = datetime.now(UTC).isoformat()

    # Update script status to CONFIRMED
    scripts_table.update_item(
        Key={"requestId": demo_id},
        UpdateExpression="SET #s = :s, confirmedAt = :c, updatedAt = :u",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "CONFIRMED", ":c": now, ":u": now},
    )

    # Get task token from demo request to resume Step Functions
    demos_table = dynamodb.Table(get_table_name("demo-requests"))
    demo_result = demos_table.get_item(Key={"requestId": demo_id})
    demo = demo_result.get("Item", {})
    task_token = demo.get("taskToken")

    if task_token:
        try:
            sfn.send_task_success(
                taskToken=task_token,
                output=json.dumps({
                    "scriptId": script.get("scriptId", ""),
                    "requestId": demo_id,
                    "confirmed": True,
                    "steps": script.get("steps", []),
                }, default=str),
            )
            logger.info("Task token callback sent", demo_id=demo_id)
        except Exception as e:
            logger.error("Failed to send task token callback", error=str(e))
            return _response(500, {"error": "CALLBACK_FAILED", "message": str(e)})
    else:
        logger.warning("No task token found for demo", demo_id=demo_id)
        return _response(409, {"error": "NO_TASK_TOKEN", "message": "Workflow not ready for confirmation yet. Please wait a moment and try again."})

    return _response(200, {"scriptId": script["scriptId"], "status": "CONFIRMED"})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
