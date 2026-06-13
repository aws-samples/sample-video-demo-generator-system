"""Pydantic-based request validation middleware."""

import json
from collections.abc import Callable
from functools import wraps
from typing import Any

from pydantic import BaseModel, ValidationError

# Maximum accepted request body size in bytes. This is a coarse DoS guard that
# rejects oversized payloads before they reach JSON parsing / Pydantic. It is
# set far above any legitimate request: the largest user-supplied field is the
# 2,000-character ``description``, so 1 MiB leaves several orders of magnitude
# of headroom while still bounding worst-case parse cost. API Gateway also caps
# request payloads at 10 MB; this guard is the tighter, application-level bound.
MAX_BODY_BYTES = 1024 * 1024


def validate_body(model: type[BaseModel]) -> Callable:
    """Decorator that validates the Lambda event body against a Pydantic model."""

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(event: dict, context: Any) -> dict:
            raw_body = event.get("body") or "{}"
            if len(raw_body.encode("utf-8")) > MAX_BODY_BYTES:
                return {
                    "statusCode": 413,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps(
                        {"error": "PAYLOAD_TOO_LARGE", "message": "Request body exceeds the maximum allowed size"}
                    ),
                }
            try:
                body = json.loads(raw_body)
                validated = model(**body)
                event["_validated_body"] = validated
            except json.JSONDecodeError:
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "INVALID_JSON", "message": "Request body is not valid JSON"}),
                }
            except ValidationError as e:
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "VALIDATION_ERROR", "message": str(e), "details": e.errors()}),
                }
            return func(event, context)

        return wrapper

    return decorator
