"""GET /api/demos — List demos for the authenticated user."""

import json

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext
from boto3.dynamodb.conditions import Key

from ..utils.auth_context import UnauthorizedError, get_user_id
from ..utils.config import get_table_name
from ..utils.cors import cors_headers
from ..utils.presigned_url import get_video_distribution_url

logger = Logger()
tracer = Tracer()

dynamodb = boto3.resource("dynamodb")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """List demos for the current user, sorted by creation date descending."""
    try:
        user_id = get_user_id(event)
    except UnauthorizedError as e:
        logger.warning("Unauthorized list_demos call", reason=str(e))
        return _response(401, {"error": "UNAUTHORIZED", "message": "Authentication required"})

    params = event.get("queryStringParameters") or {}
    limit = min(int(params.get("limit", "20")), 100)
    status_filter = params.get("status")

    table = dynamodb.Table(get_table_name("demo-requests"))

    query_kwargs: dict = {
        "IndexName": "userId-createdAt-index",
        "KeyConditionExpression": Key("userId").eq(user_id),
        "ScanIndexForward": False,
        "Limit": limit,
    }

    if status_filter:
        from boto3.dynamodb.conditions import Attr
        query_kwargs["FilterExpression"] = Attr("status").eq(status_filter)

    last_key = params.get("nextToken")
    if last_key:
        try:
            query_kwargs["ExclusiveStartKey"] = json.loads(last_key)
        except (json.JSONDecodeError, TypeError):
            return _response(400, {"error": "INVALID_TOKEN", "message": "Invalid nextToken parameter"})

    result = table.query(**query_kwargs)
    items = result.get("Items", [])

    body: dict = {
        "demos": [_format_demo(i) for i in items],
        "count": len(items),
    }
    if "LastEvaluatedKey" in result:
        body["nextToken"] = json.dumps(result["LastEvaluatedKey"], default=str)

    return _response(200, body)


def _format_demo(i: dict) -> dict:
    """Format a single demo item, adding video CDN URL for completed demos."""
    demo: dict = {
        "demoId": i["requestId"],
        "requestId": i["requestId"],
        "targetUrl": i.get("targetUrl", ""),
        "description": i.get("description", ""),
        "status": i.get("status", "UNKNOWN"),
        "createdAt": i.get("createdAt", ""),
        "updatedAt": i.get("updatedAt", ""),
        "thumbnailUrl": i.get("thumbnailUrl", ""),
        "duration": i.get("duration"),
    }
    video_id = i.get("videoId")
    if i.get("status") == "COMPLETED" and video_id:
        # Use stored S3 key if available, otherwise derive from videoId
        s3_key = i.get("videoS3Key") or f"videos/{video_id}.mp4"
        cdn_url = get_video_distribution_url(s3_key)
        if cdn_url:
            demo["videoUrl"] = cdn_url
        else:
            from ..utils.config import get_bucket_name
            bucket = get_bucket_name("videos")
            if bucket:
                from ..utils.presigned_url import generate_s3_presigned_url
                demo["videoUrl"] = generate_s3_presigned_url(bucket, s3_key)
    if i.get("errorDetails"):
        demo["error"] = i.get("errorDetails")
    return demo


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body, default=str),
    }
