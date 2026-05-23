"""Configuration loading via SSM Parameter Store."""

import os
from functools import lru_cache

from aws_lambda_powertools.utilities import parameters


def _env() -> str:
    return os.environ.get("ENVIRONMENT", "dev")


@lru_cache(maxsize=1)
def get_config() -> dict[str, str]:
    """Load configuration from SSM Parameter Store with caching."""
    prefix = f"/demo-gen/{_env()}"
    try:
        params: dict[str, str] = parameters.get_parameters(prefix, max_age=300)  # type: ignore[assignment]
        return params
    except Exception:
        return {}


def get_param(path: str, default: str = "") -> str:
    """Get a single parameter value."""
    config = get_config()
    return config.get(path, default)


def get_table_name(table: str) -> str:
    """Get DynamoDB table name with environment prefix."""
    env = _env()
    env_key = table.upper().replace("-", "_") + "_TABLE"
    return os.environ.get(env_key, f"demo-gen-{env}-{table}")


def get_bucket_name(bucket: str) -> str:
    """Get S3 bucket name from environment."""
    env_key = bucket.upper().replace("-", "_") + "_BUCKET"
    return os.environ.get(env_key, "")


def get_state_machine_arn() -> str:
    """Get Step Functions state machine ARN."""
    return os.environ.get("STATE_MACHINE_ARN", "")
