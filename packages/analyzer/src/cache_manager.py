"""DynamoDB index + S3 payload hybrid cache for analysis results."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import boto3
from aws_lambda_powertools import Logger

from .config import get_bucket_name, get_table_name
from .models import WebsiteAnalysis

logger = Logger()

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")

CACHE_TTL_HOURS = 24


class CacheManager:
    """Hybrid cache: DynamoDB for index, S3 for full payload."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("analysis-cache"))
        self._bucket = get_bucket_name("analysis-cache")

    def get(self, url: str) -> WebsiteAnalysis | None:
        """Check cache for existing analysis."""
        cache_key = self._key(url)

        if not self._bucket:
            return None

        try:
            result = self._table.get_item(Key={"urlHash": cache_key})
            item = result.get("Item")
            if not item:
                return None

            expires = item.get("expiresAt", "")
            if expires and expires < datetime.now(UTC).isoformat():
                return None

            # Fetch full payload from S3
            s3_key = f"analysis-cache/{cache_key}.json"
            obj = s3.get_object(Bucket=self._bucket, Key=s3_key)
            data = json.loads(obj["Body"].read().decode())
            return WebsiteAnalysis(**data)
        except Exception as e:
            logger.warning("Cache miss", url=url, error=str(e))
            return None

    def put(self, url: str, analysis: WebsiteAnalysis) -> None:
        """Store analysis in cache."""
        cache_key = self._key(url)

        if not self._bucket:
            return

        try:
            now = datetime.now(UTC)
            expires = now + timedelta(hours=CACHE_TTL_HOURS)

            # Store full payload in S3
            s3_key = f"analysis-cache/{cache_key}.json"
            s3.put_object(
                Bucket=self._bucket,
                Key=s3_key,
                Body=analysis.model_dump_json(),
                ContentType="application/json",
            )

            # Store index in DynamoDB
            self._table.put_item(Item={
                "urlHash": cache_key,
                "url": url,
                "analysisId": analysis.analysis_id,
                "cachedAt": now.isoformat(),
                "expiresAt": expires.isoformat(),
                "ttl": int(expires.timestamp()),
            })
        except Exception as e:
            logger.warning("Cache write failed", url=url, error=str(e))

    def delete(self, url: str) -> bool:
        """Delete cached analysis for a URL. Returns True if deleted."""
        cache_key = self._key(url)

        if not self._bucket:
            return False

        try:
            # Delete from DynamoDB
            self._table.delete_item(Key={"urlHash": cache_key})

            # Delete from S3
            s3_key = f"analysis-cache/{cache_key}.json"
            s3.delete_object(Bucket=self._bucket, Key=s3_key)

            logger.info("Cache entry deleted", url=url, cache_key=cache_key)
            return True
        except Exception as e:
            logger.warning("Cache delete failed", url=url, error=str(e))
            return False

    @staticmethod
    def _key(url: str) -> str:
        return hashlib.sha256(url.encode()).hexdigest()
