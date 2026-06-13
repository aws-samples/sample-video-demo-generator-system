"""Shared test fixtures for API package."""

import os
from unittest.mock import patch

import boto3
import pytest
from moto import mock_aws


@pytest.fixture(autouse=True)
def _env_vars():
    """Set required environment variables for all tests."""
    env = {
        "DEMO_REQUESTS_TABLE": "test-demo-requests",
        "VIDEO_METADATA_TABLE": "test-video-metadata",
        "DEMO_SCRIPTS_TABLE": "test-demo-scripts",
        "USER_SETTINGS_TABLE": "test-user-settings",
        "WS_CONNECTIONS_TABLE": "test-ws-connections",
        "ANALYSIS_CACHE_TABLE": "test-analysis-cache",
        "IDEMPOTENCY_TABLE": "test-idempotency",
        "VIDEOS_BUCKET": "test-videos",
        "NARRATION_BUCKET": "test-narration",
        "ANALYSIS_CACHE_BUCKET": "test-analysis-cache",
        "STATUS_TOPIC_ARN": "arn:aws:sns:us-east-1:123456789012:test-status",
        "STATE_MACHINE_ARN": "arn:aws:states:us-east-1:123456789012:stateMachine:test",
        "POWERTOOLS_SERVICE_NAME": "test-api",
        "POWERTOOLS_LOG_LEVEL": "DEBUG",
        "POWERTOOLS_METRICS_NAMESPACE": "test-namespace",
        "AWS_DEFAULT_REGION": "us-east-1",
    }
    with patch.dict(os.environ, env):
        yield


@pytest.fixture
def aws_credentials():
    """Mock AWS credentials."""
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"


@pytest.fixture
def dynamodb(aws_credentials):
    """Create mocked DynamoDB resource."""
    with mock_aws():
        client = boto3.resource("dynamodb", region_name="us-east-1")
        yield client


@pytest.fixture
def demo_requests_table(dynamodb):
    """Create mocked demo-requests table."""
    table = dynamodb.create_table(
        TableName="test-demo-requests",
        KeySchema=[{"AttributeName": "requestId", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "requestId", "AttributeType": "S"},
            {"AttributeName": "status", "AttributeType": "S"},
            {"AttributeName": "createdAt", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "status-index",
                "KeySchema": [
                    {"AttributeName": "status", "KeyType": "HASH"},
                    {"AttributeName": "createdAt", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    table.wait_until_exists()
    return table


@pytest.fixture
def s3_client(aws_credentials):
    """Create mocked S3 client."""
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="test-videos")
        client.create_bucket(Bucket="test-narration")
        yield client


@pytest.fixture
def api_gateway_event():
    """Factory for API Gateway proxy events."""
    def _make(method="GET", path="/api/demos", body=None, path_params=None, query_params=None, headers=None):
        return {
            "httpMethod": method,
            "path": path,
            "body": body,
            "pathParameters": path_params or {},
            "queryStringParameters": query_params or {},
            "headers": headers or {"x-api-key": "test-key"},
            "requestContext": {
                "requestId": "test-request-id",
                "identity": {"sourceIp": "127.0.0.1"},
            },
        }
    return _make
