"""SNS-triggered WebSocket notifier — Push status updates to connected clients."""

import json
import os

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext
from boto3.dynamodb.conditions import Attr

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


def handler(event: dict, context: LambdaContext) -> dict:
    """Process SNS notification and push to subscribed WebSocket clients."""
    ws_endpoint = os.environ.get("WEBSOCKET_ENDPOINT", "")
    if not ws_endpoint:
        logger.error("WEBSOCKET_ENDPOINT not configured")
        return {"statusCode": 500}

    apigw = boto3.client("apigatewaymanagementapi", endpoint_url=ws_endpoint)
    table = dynamodb.Table(get_table_name("ws-connections"))

    for record in event.get("Records", []):
        try:
            message = json.loads(record["Sns"]["Message"])
        except (KeyError, json.JSONDecodeError):
            logger.warning("Invalid SNS record", record=record)
            continue

        demo_id = message.get("demoId") or message.get("requestId")
        if not demo_id:
            continue

        # Find all connections subscribed to this demo
        result = table.scan(
            FilterExpression=Attr("subscribedDemoId").eq(demo_id),
        )

        for conn in result.get("Items", []):
            connection_id = conn["connectionId"]
            try:
                apigw.post_to_connection(
                    ConnectionId=connection_id,
                    Data=json.dumps(message).encode(),
                )
            except apigw.exceptions.GoneException:
                # Connection is stale, clean up
                table.delete_item(Key={"connectionId": connection_id})
                logger.info("Removed stale connection", connection_id=connection_id)
            except Exception as e:
                logger.warning("Failed to notify", connection_id=connection_id, error=str(e))

    return {"statusCode": 200}
