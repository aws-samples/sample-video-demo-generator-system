"""GET/PUT /api/settings — User settings management."""

import json
from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.auth_context import UnauthorizedError, get_user_id
from ..utils.config import get_table_name
from ..utils.cors import cors_headers

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")

DEFAULT_SETTINGS = {
    "defaultVoice": "Joanna",
    "defaultQuality": "1080p",
    "enableNarration": True,
    "enableEnhancements": True,
    "retentionDays": 90,
    "notificationsEnabled": True,
}


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Handle GET and PUT for user settings."""
    method = event.get("httpMethod", "GET")
    try:
        user_id = get_user_id(event)
    except UnauthorizedError as e:
        logger.warning("Unauthorized settings call", reason=str(e))
        return _response(401, {"error": "UNAUTHORIZED", "message": "Authentication required"})

    table = dynamodb.Table(get_table_name("user-settings"))

    if method == "GET":
        result = table.get_item(Key={"userId": user_id})
        settings = result.get("Item", {"userId": user_id, **DEFAULT_SETTINGS})
        return _response(200, settings)

    if method == "PUT":
        try:
            body = json.loads(event.get("body") or "{}")
        except json.JSONDecodeError:
            return _response(400, {"error": "INVALID_JSON"})

        # Merge with defaults, only allow known keys
        allowed_keys = set(DEFAULT_SETTINGS.keys())
        updates = {k: v for k, v in body.items() if k in allowed_keys}

        now = datetime.now(UTC).isoformat()
        item = {"userId": user_id, **DEFAULT_SETTINGS, **updates, "updatedAt": now}
        table.put_item(Item=item)

        return _response(200, item)

    return _response(405, {"error": "METHOD_NOT_ALLOWED"})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body, default=str),
    }
