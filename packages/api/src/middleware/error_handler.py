"""Structured error response middleware."""

import json
import traceback
from collections.abc import Callable
from functools import wraps
from typing import Any

from aws_lambda_powertools import Logger

from ..utils.cors import cors_headers

logger = Logger()


def handle_errors(func: Callable) -> Callable:
    """Decorator that catches exceptions and returns structured error responses."""

    @wraps(func)
    def wrapper(event: dict, context: Any) -> dict:
        try:
            return func(event, context)
        except ValueError as e:
            logger.warning("Validation error", error=str(e))
            return _error_response(400, "VALIDATION_ERROR", str(e))
        except PermissionError as e:
            logger.warning("Permission denied", error=str(e))
            return _error_response(403, "FORBIDDEN", str(e))
        except LookupError as e:
            logger.warning("Resource not found", error=str(e))
            return _error_response(404, "NOT_FOUND", str(e))
        except Exception as e:
            logger.error("Unhandled error", error=str(e), traceback=traceback.format_exc())
            return _error_response(500, "INTERNAL_ERROR", "An unexpected error occurred")

    return wrapper


def _error_response(status: int, code: str, message: str) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps({"error": code, "message": message}),
    }
