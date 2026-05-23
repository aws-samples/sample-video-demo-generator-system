"""Pydantic-based request validation middleware."""

import json
from collections.abc import Callable
from functools import wraps
from typing import Any

from pydantic import BaseModel, ValidationError


def validate_body(model: type[BaseModel]) -> Callable:
    """Decorator that validates the Lambda event body against a Pydantic model."""

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(event: dict, context: Any) -> dict:
            try:
                body = json.loads(event.get("body", "{}"))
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
