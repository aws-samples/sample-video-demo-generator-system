"""Configuration for the analyzer package."""

import os
from functools import lru_cache

from aws_lambda_powertools.utilities import parameters


def _env() -> str:
    return os.environ.get("ENVIRONMENT", "dev")


@lru_cache(maxsize=1)
def get_config() -> dict[str, str]:
    prefix = f"/demo-gen/{_env()}"
    try:
        return parameters.get_parameters(prefix, max_age=300)  # type: ignore[return-value]
    except Exception:
        return {}


def get_table_name(table: str) -> str:
    env = _env()
    key = table.upper().replace("-", "_") + "_TABLE"
    return os.environ.get(key, f"demo-gen-{env}-{table}")


def get_bucket_name(bucket: str) -> str:
    key = bucket.upper().replace("-", "_") + "_BUCKET"
    return os.environ.get(key, "")
