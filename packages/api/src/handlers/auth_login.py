"""POST /api/auth/login — Authenticate with API key and return signed cookies."""

import json
import os
from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..models.auth_types import LoginRequest
from ..services.api_key_auth import validate_api_key
from ..utils.cors import cors_headers
from ..utils.presigned_url import generate_cloudfront_signed_url

logger = Logger()
tracer = Tracer()

secrets = boto3.client("secretsmanager")


@tracer.capture_lambda_handler
@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Validate API key and return authentication tokens."""
    try:
        body = json.loads(event.get("body") or "{}")
        request = LoginRequest(**body)
    except Exception as e:
        return _response(400, {"error": "INVALID_REQUEST", "message": str(e)})

    user_id = validate_api_key(request.api_key)
    if user_id is None:
        logger.warning("Invalid API key attempt")
        return _response(401, {"error": "UNAUTHORIZED", "message": "Invalid API key"})

    now = datetime.now(UTC).isoformat()

    # Generate CloudFront signed cookie for video access
    video_domain = os.environ.get("VIDEO_DISTRIBUTION_DOMAIN", "")
    key_pair_id = os.environ.get("CF_KEY_PAIR_ID", "")
    private_key_param = os.environ.get("CF_PRIVATE_KEY_SECRET", "")

    signed_cookie_url = ""
    if video_domain and key_pair_id and private_key_param:
        try:
            secret = secrets.get_secret_value(SecretId=private_key_param)
            private_key = secret["SecretString"]
            signed_cookie_url = generate_cloudfront_signed_url(
                f"https://{video_domain}/*", key_pair_id, private_key
            )
        except Exception as e:
            logger.warning("Failed to generate signed cookie", error=str(e))

    return _response(200, {
        "userId": user_id,
        "authenticated": True,
        "loginAt": now,
        "signedCookieUrl": signed_cookie_url,
    })


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
