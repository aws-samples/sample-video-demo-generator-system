"""GET /api/health — Health check endpoint."""

import json
from datetime import UTC, datetime

from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.cors import cors_headers


def handler(event: dict, context: LambdaContext) -> dict:
    """Return service health status."""
    return {
        "statusCode": 200,
        "headers": cors_headers(),
        "body": json.dumps({
            "status": "healthy",
            "service": "demo-generator-api",
            "timestamp": datetime.now(UTC).isoformat(),
            "version": "1.0.0",
        }),
    }
