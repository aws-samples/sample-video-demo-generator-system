"""Correlation ID generation and propagation via Powertools."""

import uuid
from collections.abc import Callable
from functools import wraps
from typing import Any

from aws_lambda_powertools import Logger

logger = Logger()


def inject_correlation_id(func: Callable) -> Callable:
    """Extract or generate a correlation ID and inject into logger context."""

    @wraps(func)
    def wrapper(event: dict, context: Any) -> dict:
        headers = event.get("headers") or {}
        correlation_id = (
            headers.get("x-correlation-id")
            or headers.get("X-Correlation-Id")
            or str(uuid.uuid4())
        )
        logger.append_keys(correlation_id=correlation_id)

        response = func(event, context)

        # Add correlation ID to response headers
        if isinstance(response, dict) and "headers" in response:
            response["headers"]["x-correlation-id"] = correlation_id

        return response

    return wrapper
