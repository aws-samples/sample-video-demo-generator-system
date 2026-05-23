"""GET /api/demos/{id} — Get full demo details including video URL."""

import json

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.config import get_bucket_name, get_table_name
from ..utils.cors import cors_headers
from ..utils.presigned_url import generate_s3_presigned_url, get_video_distribution_url

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Return full demo details with video URLs if completed."""
    demo_id = event.get("pathParameters", {}).get("id", "")
    if not demo_id:
        return _response(400, {"error": "MISSING_ID"})

    table = dynamodb.Table(get_table_name("demo-requests"))
    result = table.get_item(Key={"requestId": demo_id})
    item = result.get("Item")
    if not item:
        return _response(404, {"error": "NOT_FOUND"})

    response_body: dict = {
        "demoId": item.get("requestId", demo_id),
        "userId": item.get("userId", ""),
        "targetUrl": item.get("targetUrl", ""),
        "description": item.get("description", ""),
        "status": item.get("status", "UNKNOWN"),
        "options": item.get("options"),
        "createdAt": item.get("createdAt", ""),
        "updatedAt": item.get("updatedAt", ""),
    }

    # Attach video URLs if completed
    video_id = item.get("videoId")
    if item.get("status") == "COMPLETED" and video_id:
        bucket = get_bucket_name("videos")
        # Use stored S3 key if available, otherwise derive from videoId
        s3_key = item.get("videoS3Key") or f"videos/{video_id}.mp4"
        response_body["videoUrl"] = generate_s3_presigned_url(bucket, s3_key)
        response_body["cdnUrl"] = get_video_distribution_url(s3_key)

    if item.get("errorDetails"):
        response_body["error"] = item.get("errorDetails")

    return _response(200, response_body)


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body, default=str),
    }
