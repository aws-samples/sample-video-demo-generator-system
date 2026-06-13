"""DELETE /api/demos/{id} — Delete a demo and its artifacts."""

import json

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.config import get_bucket_name, get_table_name
from ..utils.cors import cors_headers

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Delete a demo request and associated video from S3."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    table = dynamodb.Table(get_table_name("demo-requests"))
    result = table.get_item(Key={"requestId": demo_id})
    item = result.get("Item")
    if not item:
        return _response(404, {"error": "NOT_FOUND"})

    # Delete video from S3 if exists
    video_id = item.get("videoId")
    if video_id:
        bucket = get_bucket_name("videos")
        if bucket:
            try:
                s3.delete_object(Bucket=bucket, Key=f"videos/{video_id}.mp4")
            except Exception:
                logger.warning("Failed to delete video from S3", video_id=video_id)

    # Delete DynamoDB records
    table.delete_item(Key={"requestId": demo_id})

    # Delete video metadata record (requestId is the partition key)
    video_table = dynamodb.Table(get_table_name("video-metadata"))
    try:
        video_table.delete_item(Key={"requestId": demo_id})
    except Exception:
        logger.warning("Failed to delete video metadata", demo_id=demo_id)

    logger.info("Demo deleted", demo_id=demo_id)
    return _response(200, {"message": "Demo deleted", "demoId": demo_id})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
