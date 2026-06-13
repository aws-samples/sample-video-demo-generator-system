"""WebSocket $disconnect — Remove connection record."""

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.config import get_table_name

logger = Logger()
dynamodb = boto3.resource("dynamodb")


def handler(event: dict, context: LambdaContext) -> dict:
    """Handle WebSocket $disconnect. Remove connection from DynamoDB."""
    connection_id = event["requestContext"]["connectionId"]

    table = dynamodb.Table(get_table_name("ws-connections"))
    table.delete_item(Key={"connectionId": connection_id})

    logger.info("WebSocket disconnected", connection_id=connection_id)
    return {"statusCode": 200}
