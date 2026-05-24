"""GET /api/demos/stats — Get demo generation statistics."""

import json
from datetime import datetime, timedelta, timezone

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext
from boto3.dynamodb.conditions import Key

from ..utils.auth_context import UnauthorizedError, get_user_id
from ..utils.config import get_table_name
from ..utils.cors import cors_headers

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")



@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Return aggregated stats for the authenticated user."""
    try:
        user_id = get_user_id(event)
    except UnauthorizedError as e:
        logger.warning("Unauthorized stats call", reason=str(e))
        return _response(401, {"error": "UNAUTHORIZED", "message": "Authentication required"})

    table = dynamodb.Table(get_table_name("demo-requests"))

    # Paginate through all items — DynamoDB returns at most 1 MB per Query.
    # Without this loop, users with many demos see truncated stats
    # (only the first page would count toward totalDemos /
    # statusBreakdown / completedToday / failedRecent).
    items: list[dict] = []
    query_kwargs: dict = {
        "IndexName": "userId-createdAt-index",
        "KeyConditionExpression": Key("userId").eq(user_id),
    }
    while True:
        result = table.query(**query_kwargs)
        items.extend(result.get("Items", []))
        last_key = result.get("LastEvaluatedKey")
        if not last_key:
            break
        query_kwargs["ExclusiveStartKey"] = last_key

    now = datetime.now(timezone.utc)
    twenty_four_hours_ago = (now - timedelta(hours=24)).isoformat()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()

    status_counts: dict[str, int] = {}
    completed_today = 0
    failed_recent = 0

    for item in items:
        s = item.get("status", "UNKNOWN")
        status_counts[s] = status_counts.get(s, 0) + 1

        completed_at = item.get("completedAt", "") or item.get("updatedAt", "")

        if s == "COMPLETED" and completed_at >= start_of_today:
            completed_today += 1
        if s == "FAILED" and completed_at >= twenty_four_hours_ago:
            failed_recent += 1

    in_progress = sum(
        v for k, v in status_counts.items()
        if k not in ("COMPLETED", "FAILED", "CANCELLED")
    )

    return _response(200, {
        "totalDemos": len(items),
        "completedToday": completed_today,
        "inProgress": in_progress,
        "failedRecent": failed_recent,
        "statusBreakdown": status_counts,
    })



def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
