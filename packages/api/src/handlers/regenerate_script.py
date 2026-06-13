"""POST /api/demos/{id}/script/regenerate — Regenerate the demo script."""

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
lambda_client = boto3.client("lambda")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Trigger script regeneration with optional user feedback."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    body = json.loads(event.get("body") or "{}")
    feedback = body.get("feedback", "")

    # Verify demo exists and is in SCRIPT_REVIEW status
    demos_table = dynamodb.Table(get_table_name("demo-requests"))
    result = demos_table.get_item(Key={"requestId": demo_id})
    demo = result.get("Item")
    if not demo:
        return _response(404, {"error": "NOT_FOUND"})

    if demo.get("status") not in ("AWAITING_CONFIRMATION", "GENERATING_SCRIPT"):
        return _response(409, {"error": "INVALID_STATE", "message": "Demo is not in script review"})

    # Update status
    now = datetime.now(UTC).isoformat()
    demos_table.update_item(
        Key={"requestId": demo_id},
        UpdateExpression="SET #s = :s, updatedAt = :u",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "GENERATING_SCRIPT", ":u": now},
    )

    # Invoke script generator Lambda asynchronously
    import os
    try:
        lambda_client.invoke(
            FunctionName=os.environ.get("SCRIPT_GENERATOR_FUNCTION", "avdg-script-generator"),
            InvocationType="Event",
            Payload=json.dumps({
                "requestId": demo_id,
                "description": demo.get("description", ""),
                "analysis": demo.get("analysisResult", {}),
                "feedback": feedback,
            }),
        )
    except Exception as e:
        logger.error("Failed to invoke script generator", error=str(e))
        return _response(500, {"error": "INVOKE_FAILED", "message": str(e)})

    logger.info("Script regeneration triggered", demo_id=demo_id)
    return _response(202, {"demoId": demo_id, "status": "GENERATING_SCRIPT"})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
