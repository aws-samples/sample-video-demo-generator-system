"""S3 presigned URL and CloudFront signed URL generation."""

import os
from datetime import UTC, datetime, timedelta

import boto3
from botocore.signers import CloudFrontSigner
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding


def generate_s3_presigned_url(bucket: str, key: str, expiration: int = 3600) -> str:
    """Generate an S3 presigned URL for video download."""
    s3 = boto3.client("s3")
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expiration,
    )


def generate_cloudfront_signed_url(url: str, key_pair_id: str, private_key_pem: str, expiration_hours: int = 8) -> str:
    """Generate a CloudFront signed URL."""
    expire_date = datetime.now(UTC) + timedelta(hours=expiration_hours)
    private_key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)

    def rsa_signer(message: bytes) -> bytes:
        # SHA1 is required by the CloudFront signing spec; not a security weakness here.
        return private_key.sign(message, padding.PKCS1v15(), hashes.SHA1())  # type: ignore[union-attr]  # nosec B303

    cf_signer = CloudFrontSigner(key_pair_id, rsa_signer)
    return cf_signer.generate_presigned_url(url, date_less_than=expire_date)


def get_video_distribution_url(s3_key: str) -> str:
    """Build CloudFront video distribution URL."""
    domain = os.environ.get("VIDEO_DISTRIBUTION_DOMAIN", "")
    return f"https://{domain}/{s3_key}" if domain else ""
