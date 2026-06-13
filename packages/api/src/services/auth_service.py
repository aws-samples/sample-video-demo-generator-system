"""Authentication service — API key validation and signed cookie generation."""

import os

import boto3
from aws_lambda_powertools import Logger

from ..utils.presigned_url import generate_cloudfront_signed_url
from .api_key_auth import validate_api_key

logger = Logger()

secrets = boto3.client("secretsmanager")


class AuthService:
    """Handles API key authentication and CloudFront signed cookies."""

    def validate_api_key(self, api_key: str) -> str | None:
        """Validate API key and return user_id if valid, None otherwise.

        Delegates to :func:`api_key_auth.validate_api_key` so the comparison
        is timing-safe and the user_id is non-reversible.
        """
        return validate_api_key(api_key)

    def generate_signed_cookie(self) -> str:
        """Generate CloudFront signed cookie URL for video access."""
        video_domain = os.environ.get("VIDEO_DISTRIBUTION_DOMAIN", "")
        key_pair_id = os.environ.get("CF_KEY_PAIR_ID", "")
        secret_id = os.environ.get("CF_PRIVATE_KEY_SECRET", "")

        if not all([video_domain, key_pair_id, secret_id]):
            return ""

        try:
            secret = secrets.get_secret_value(SecretId=secret_id)
            private_key = secret["SecretString"]
            return generate_cloudfront_signed_url(
                f"https://{video_domain}/*", key_pair_id, private_key
            )
        except Exception as e:
            logger.warning("Signed cookie generation failed", error=str(e))
            return ""
