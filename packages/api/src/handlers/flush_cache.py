"""DELETE /api/analysis/cache — Flush analyzer cache for a specific URL."""

import hashlib
import json
import os

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.cors import cors_headers

logger = Logger()

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")


def handler(event: dict, context: LambdaContext) -> dict:
    """Delete cached analysis for a given URL."""
    url = ""
    qs = event.get("queryStringParameters") or {}
    url = qs.get("url", "")

    if not url:
        try:
            body = json.loads(event.get("body", "{}") or "{}")
            url = body.get("url", "")
        except (json.JSONDecodeError, TypeError):
            pass

    if not url:
        return {
            "statusCode": 400,
            "headers": cors_headers(),
            "body": json.dumps({"error": "MISSING_URL", "message": "url parameter is required"}),
        }

    table_name = os.environ.get("ANALYSIS_CACHE_TABLE", "")
    bucket_name = os.environ.get("ANALYSIS_CACHE_BUCKET", "")

    if not table_name or not bucket_name:
        return {
            "statusCode": 500,
            "headers": cors_headers(),
            "body": json.dumps({"error": "CONFIG_ERROR", "message": "Cache table/bucket not configured"}),
        }

    cache_key = hashlib.sha256(url.encode()).hexdigest()
    deleted = False

    try:
        table = dynamodb.Table(table_name)
        table.delete_item(Key={"urlHash": cache_key})

        s3_key = f"analysis-cache/{cache_key}.json"
        s3.delete_object(Bucket=bucket_name, Key=s3_key)

        deleted = True
        logger.info("Cache flushed", url=url, cache_key=cache_key)
    except Exception as e:
        logger.warning("Cache flush failed", url=url, error=str(e))

    return {
        "statusCode": 200 if deleted else 500,
        "headers": cors_headers(),
        "body": json.dumps({
            "url": url,
            "deleted": deleted,
            "message": "Cache entry deleted" if deleted else "Failed to delete cache entry",
        }),
    }
