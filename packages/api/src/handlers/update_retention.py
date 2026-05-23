"""PUT /api/demos/{id}/retention — Update video retention period."""

import json
from datetime import UTC, datetime, timedelta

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
    """Extend or reduce video retention period."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    try:
        body = json.loads(event.get("body") or "{}")
        retention_days = int(body.get("retentionDays", 90))
    except (json.JSONDecodeError, ValueError):
        return _response(400, {"error": "INVALID_REQUEST"})

    if retention_days < 1 or retention_days > 365:
        return _response(400, {"error": "INVALID_RETENTION", "message": "Must be 1-365 days"})

    # Update demo request TTL
    now = datetime.now(UTC)
    new_ttl = int((now + timedelta(days=retention_days)).timestamp())

    table = dynamodb.Table(get_table_name("demo-requests"))
    result = table.get_item(Key={"requestId": demo_id})
    if not result.get("Item"):
        return _response(404, {"error": "NOT_FOUND"})

    table.update_item(
        Key={"requestId": demo_id},
        UpdateExpression="SET #ttl = :t, retentionDays = :r, updatedAt = :u",
        ExpressionAttributeNames={"#ttl": "ttl"},
        ExpressionAttributeValues={":t": new_ttl, ":r": retention_days, ":u": now.isoformat()},
    )

    # Also update video metadata TTL if a video has been generated.
    # Both `demo-requests` and `video-metadata` share the same partition key
    # (`requestId`); see infra/lib/stacks/storage-stack.ts.
    if result["Item"].get("videoId"):
        video_table = dynamodb.Table(get_table_name("video-metadata"))
        video_table.update_item(
            Key={"requestId": demo_id},
            UpdateExpression="SET #ttl = :t, expiresAt = :e",
            ExpressionAttributeNames={"#ttl": "ttl"},
            ExpressionAttributeValues={
                ":t": new_ttl,
                ":e": (now + timedelta(days=retention_days)).isoformat(),
            },
        )

    logger.info("Retention updated", demo_id=demo_id, days=retention_days)
    expires_at = (now + timedelta(days=retention_days)).isoformat()
    return _response(200, {"demoId": demo_id, "retentionDays": retention_days, "expiresAt": expires_at})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
