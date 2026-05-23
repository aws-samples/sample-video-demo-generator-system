"""WebSocket statusUpdate — Subscribe to demo status updates."""

import json

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


def handler(event: dict, context: LambdaContext) -> dict:
    """Handle statusUpdate action — associate connection with a demo ID."""
    connection_id = event["requestContext"]["connectionId"]

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return {"statusCode": 400}

    demo_id = body.get("demoId")
    if not demo_id:
        return {"statusCode": 400}

    # Update connection record with subscribed demo ID
    table = dynamodb.Table(get_table_name("ws-connections"))
    table.update_item(
        Key={"connectionId": connection_id},
        UpdateExpression="SET subscribedDemoId = :d",
        ExpressionAttributeValues={":d": demo_id},
    )

    logger.info("WebSocket subscribed", connection_id=connection_id, demo_id=demo_id)
    return {"statusCode": 200}
