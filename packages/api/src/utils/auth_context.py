"""Resolve the caller's userId from the API Gateway request context.

The Lambda authorizer (handlers/authorizer.py) populates
``requestContext.authorizer.userId`` for every authorized request. If this
value is missing, we fail closed instead of defaulting to a shared
``"anonymous"`` principal — that previous behaviour caused all callers to
share a single DynamoDB partition.
"""

from __future__ import annotations


class UnauthorizedError(Exception):
    """Raised when the request context does not contain a userId."""


def get_user_id(event: dict) -> str:
    """Return the userId from the authorizer context, or raise.

    Callers should let this propagate and surface a 401 response. The router
    has a top-level try/except that converts ``UnauthorizedError`` to a 401.
    """
    ctx = event.get("requestContext") or {}
    authorizer = ctx.get("authorizer") or {}

    # API Gateway REST exposes the authorizer context directly under
    # ``authorizer``. WebSocket connect events use the same shape.
    user_id = (
        authorizer.get("userId")
        or authorizer.get("principalId")
        or ""
    )
    if not user_id or user_id == "anonymous":
        raise UnauthorizedError("Missing or invalid authorizer context")
    return user_id
