"""API Gateway Lambda authorizer — validates the x-api-key header and emits a
stable userId in the request context so downstream handlers can attribute
requests without trusting client-supplied identity.

Wired in CDK as a REQUEST authorizer keyed on the ``x-api-key`` header. Failure
returns a Deny policy (which API Gateway translates to 401/403), so the
"anonymous" fallback in the handlers can never apply to a request that reached
this authorizer.
"""

from __future__ import annotations

import os
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..services.api_key_auth import validate_api_key

logger = Logger()


def handler(event: dict, context: LambdaContext) -> dict[str, Any]:
    """REQUEST-type authorizer. Returns an IAM policy + userId context."""
    headers = event.get("headers") or {}
    # Header lookup is case-insensitive on the wire, but API Gateway passes
    # them through as-sent; check both common casings.
    api_key = (
        headers.get("x-api-key")
        or headers.get("X-Api-Key")
        or headers.get("X-API-Key")
        or ""
    )

    user_id = validate_api_key(api_key)

    method_arn = event.get("methodArn", "*")
    if user_id is None:
        logger.warning("Authorizer denied request")
        # Returning Deny is preferred over raising "Unauthorized" because it
        # produces a 403 with the correct CORS headers from API Gateway.
        return _policy("anonymous", "Deny", method_arn, user_id="")

    return _policy(user_id, "Allow", method_arn, user_id=user_id)


def _policy(principal_id: str, effect: str, resource: str, *, user_id: str) -> dict[str, Any]:
    # Return the wildcard for the API stage so API Gateway can cache the policy
    # across all routes for this caller (when authorizer caching is enabled).
    wildcard_resource = _stage_wildcard(resource)
    return {
        "principalId": principal_id,
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Action": "execute-api:Invoke",
                    "Effect": effect,
                    "Resource": wildcard_resource,
                }
            ],
        },
        "context": {
            "userId": user_id,
        },
    }


def _stage_wildcard(method_arn: str) -> str:
    """Convert a specific method ARN into a stage-wide wildcard.

    API Gateway authorizer ARN format:
      arn:aws:execute-api:<region>:<account>:<api-id>/<stage>/<method>/<path>
    We replace the trailing ``<method>/<path>`` with ``*/*`` so caching works
    across all routes and methods authorized for the same caller.
    """
    if not method_arn or method_arn == "*":
        return method_arn
    parts = method_arn.split("/")
    if len(parts) < 3:
        return method_arn
    return "/".join(parts[:2] + ["*", "*"])


# Ensure this module is importable in unit tests without aws-lambda-powertools
# being misconfigured.
__all__ = ["handler"]


# Optional warm-up hint: emit a single log line on cold start so operators
# can confirm the authorizer was wired.
if not os.environ.get("AVDG_AUTHORIZER_LOADED"):
    os.environ["AVDG_AUTHORIZER_LOADED"] = "1"
    logger.info("API key authorizer cold start")
