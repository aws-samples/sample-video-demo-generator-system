"""CORS header construction for Lambda integration responses.

API Gateway already injects CORS for preflight (OPTIONS) requests via the
stack-level ``defaultCorsPreflightOptions``. Lambda integration responses
must echo ``Access-Control-Allow-Origin`` themselves; we restrict it to the
configured app origin (CloudFront distribution URL) instead of the wildcard
that previous handlers used.
"""

from __future__ import annotations

import os


def _allowed_origin() -> str:
    """Return the configured app origin.

    ``CORS_ALLOWED_ORIGIN`` is set by the CDK ApiStack to the CloudFront
    distribution URL. Falls back to the empty string in unit tests where the
    variable is unset; an empty value tells browsers to disallow cross-origin
    requests, which is the safest default.
    """
    return os.environ.get("CORS_ALLOWED_ORIGIN", "")


def cors_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build the standard response headers for an API handler.

    Always returns ``Content-Type: application/json`` and the configured
    ``Access-Control-Allow-Origin``. Pass ``extra`` to add response-specific
    headers (e.g. ``Cache-Control``).
    """
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": _allowed_origin(),
        "Vary": "Origin",
    }
    if extra:
        headers.update(extra)
    return headers
