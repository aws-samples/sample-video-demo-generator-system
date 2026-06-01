"""Tests for validation middleware."""

import json
from unittest.mock import MagicMock

from pydantic import BaseModel
from src.middleware.validation import validate_body


class SampleModel(BaseModel):
    name: str
    count: int = 0


def test_valid_body():
    @validate_body(SampleModel)
    def handler(event, context):
        return {"statusCode": 200, "body": json.dumps({"ok": True})}

    event = {"body": json.dumps({"name": "test", "count": 5})}
    result = handler(event, MagicMock())
    assert result["statusCode"] == 200
    assert event["_validated_body"].name == "test"


def test_invalid_json():
    @validate_body(SampleModel)
    def handler(event, context):
        return {"statusCode": 200}

    event = {"body": "not-json{"}
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400
    body = json.loads(result["body"])
    assert body["error"] == "INVALID_JSON"


def test_validation_error():
    @validate_body(SampleModel)
    def handler(event, context):
        return {"statusCode": 200}

    event = {"body": json.dumps({"count": "not-a-number"})}
    result = handler(event, MagicMock())
    assert result["statusCode"] == 400
    body = json.loads(result["body"])
    assert body["error"] == "VALIDATION_ERROR"


def test_empty_body_uses_defaults():
    @validate_body(SampleModel)
    def handler(event, context):
        return {"statusCode": 200}

    event = {"body": json.dumps({"name": "test"})}
    result = handler(event, MagicMock())
    assert result["statusCode"] == 200
    assert event["_validated_body"].count == 0


def test_oversized_body_rejected():
    @validate_body(SampleModel)
    def handler(event, context):
        return {"statusCode": 200}

    # Construct a syntactically valid JSON body that exceeds the 1 MiB guard.
    oversized_name = "a" * (1024 * 1024 + 1)
    event = {"body": json.dumps({"name": oversized_name})}
    result = handler(event, MagicMock())
    assert result["statusCode"] == 413
    body = json.loads(result["body"])
    assert body["error"] == "PAYLOAD_TOO_LARGE"
    # Handler must not have run / populated the validated body.
    assert "_validated_body" not in event
