"""WebSocket $connect — Validate API key and store connection."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..services.api_key_auth import validate_api_key
from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


def handler(event: dict, context: LambdaContext) -> dict:
    """Handle WebSocket $connect. Validate API key from query string."""
    connection_id = event["requestContext"]["connectionId"]
    params = event.get("queryStringParameters") or {}
    api_key = params.get("apiKey", "")

    user_id = validate_api_key(api_key)
    if user_id is None:
        logger.warning("WebSocket auth failed", connection_id=connection_id)
        return {"statusCode": 401}

    now = datetime.now(UTC).isoformat()

    table = dynamodb.Table(get_table_name("ws-connections"))
    table.put_item(Item={
        "connectionId": connection_id,
        "userId": user_id,
        "connectedAt": now,
        "ttl": int(datetime.now(UTC).timestamp()) + 86400,  # 24h TTL
    })

    logger.info("WebSocket connected", connection_id=connection_id, user_id=user_id)
    return {"statusCode": 200}
