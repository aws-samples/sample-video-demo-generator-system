"""Idempotency support via AWS Lambda Powertools."""


from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)

from ..utils.config import get_table_name


def get_idempotency_config() -> IdempotencyConfig:
    """Create idempotency configuration."""
    return IdempotencyConfig(
        event_key_jmespath="body",
        expires_after_seconds=3600,
    )


def get_persistence_layer() -> DynamoDBPersistenceLayer:
    """Create DynamoDB persistence layer for idempotency."""
    return DynamoDBPersistenceLayer(
        table_name=get_table_name("idempotency"),
    )
