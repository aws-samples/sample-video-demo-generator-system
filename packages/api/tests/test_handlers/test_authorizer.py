"""Tests for the API Gateway Lambda authorizer."""

import hashlib
import os
from unittest.mock import MagicMock, patch


_VALID_KEY = "the-real-key"
_VALID_HASH = hashlib.sha256(_VALID_KEY.encode()).hexdigest()
_METHOD_ARN = "arn:aws:execute-api:us-east-1:123:abcd/prod/POST/api/demos"


def _make_event(api_key: str | None) -> dict:
    headers = {}
    if api_key is not None:
        headers["x-api-key"] = api_key
    return {"headers": headers, "methodArn": _METHOD_ARN}


@patch.dict(os.environ, {"API_KEY_HASH": _VALID_HASH})
def test_authorizer_allows_valid_key():
    from src.handlers.authorizer import handler

    response = handler(_make_event(_VALID_KEY), MagicMock())

    assert response["principalId"].startswith("user-")
    statement = response["policyDocument"]["Statement"][0]
    assert statement["Effect"] == "Allow"
    # Resource must be the stage wildcard (not just the requested method)
    assert statement["Resource"].endswith("/*/*")
    assert response["context"]["userId"] == response["principalId"]


@patch.dict(os.environ, {"API_KEY_HASH": _VALID_HASH})
def test_authorizer_denies_wrong_key():
    from src.handlers.authorizer import handler

    response = handler(_make_event("wrong-key"), MagicMock())

    statement = response["policyDocument"]["Statement"][0]
    assert statement["Effect"] == "Deny"
    assert response["context"]["userId"] == ""


@patch.dict(os.environ, {"API_KEY_HASH": _VALID_HASH})
def test_authorizer_denies_missing_header():
    from src.handlers.authorizer import handler

    response = handler(_make_event(None), MagicMock())
    assert response["policyDocument"]["Statement"][0]["Effect"] == "Deny"


@patch.dict(os.environ, {"API_KEY_HASH": ""})
def test_authorizer_denies_when_no_stored_hash():
    """If the operator has not provisioned API_KEY_HASH, deny everything."""
    from src.handlers.authorizer import handler

    response = handler(_make_event(_VALID_KEY), MagicMock())
    assert response["policyDocument"]["Statement"][0]["Effect"] == "Deny"
