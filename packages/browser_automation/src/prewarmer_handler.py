"""EventBridge-triggered Lambda that keeps the AgentCore Runtime hot.

The AgentCore Runtime data plane (`InvokeAgentRuntime`) enforces a hard
30-second ceiling on container initialization. Our agent ships heavy
dependencies (Playwright, PyAV, the AWS SDK, the bedrock-agentcore SDK,
imageio-ffmpeg) and routinely exceeds that budget on a cold start —
producing ``RuntimeClientError: Runtime initialization time exceeded``
on the first user-driven invocation after the container falls cold.

This Lambda fires on a short EventBridge schedule (default: every
8 minutes) and sends a tiny ``{"warmup": true}`` payload to the
runtime. The agent's ``invoke`` entrypoint short-circuits warmup
payloads and returns immediately — well within the 30 s ceiling — so
the container stays hot without doing any real work.

Failures during warm-up are intentionally non-fatal: if a warmup call
hits the cold-start window itself, that's the failure mode we're trying
to mitigate in the first place. We log and move on; the next scheduled
invocation will land on the now-warming container and complete in
milliseconds.
"""

from __future__ import annotations

import json
import os
import time
import uuid

import boto3
from botocore.config import Config
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

logger = Logger()

REGION = os.environ.get("AWS_REGION", "us-east-1")
RUNTIME_ARN = os.environ.get("AGENTCORE_RUNTIME_ARN", "")

# Short read timeout — a warmup invocation should return within seconds.
# If it doesn't, the runtime is in the cold-start window and we want to
# fail fast and let the next schedule pick up the warm container.
_WARMUP_CLIENT_CONFIG = Config(
    read_timeout=60,
    connect_timeout=5,
    retries={"max_attempts": 0},
)


def _extract_region_from_arn(arn: str) -> str:
    parts = arn.split(":")
    if len(parts) >= 4 and parts[3]:
        return parts[3]
    return REGION


@logger.inject_lambda_context
def handler(event: dict, context: LambdaContext) -> dict:
    """Send a warmup ping to the AgentCore Runtime.

    Returns:
        Dict with ``warm`` (bool), ``elapsed_ms`` (int), and ``error``
        (string when the call failed). Never raises — failures are
        observable via CloudWatch metrics and the returned payload but
        do not produce Lambda Errors metric noise.
    """
    if not RUNTIME_ARN:
        logger.warning("AGENTCORE_RUNTIME_ARN not set — pre-warmer is a no-op")
        return {"warm": False, "skipped": True, "reason": "no_runtime_arn"}

    agentcore_region = _extract_region_from_arn(RUNTIME_ARN)
    client = boto3.client(
        "bedrock-agentcore",
        region_name=agentcore_region,
        config=_WARMUP_CLIENT_CONFIG,
    )

    payload = json.dumps({"warmup": True}).encode("utf-8")
    start = time.time()
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=RUNTIME_ARN,
            runtimeSessionId=str(uuid.uuid4()),
            payload=payload,
            qualifier="DEFAULT",
        )
        body = response.get("response")
        if body is not None:
            # Drain the stream so the connection can be reused.
            body.read()

        elapsed_ms = int((time.time() - start) * 1000)
        logger.info(
            "Runtime warmup succeeded",
            elapsed_ms=elapsed_ms,
            runtime_arn=RUNTIME_ARN,
        )
        return {"warm": True, "elapsed_ms": elapsed_ms}

    except Exception as exc:  # noqa: BLE001 — we intentionally swallow all
        elapsed_ms = int((time.time() - start) * 1000)
        err_str = str(exc)[:300]
        is_init_timeout = "initialization time exceeded" in err_str.lower()
        logger.warning(
            "Runtime warmup failed (non-fatal)",
            elapsed_ms=elapsed_ms,
            cold_start=is_init_timeout,
            error=err_str,
        )
        return {
            "warm": False,
            "elapsed_ms": elapsed_ms,
            "cold_start": is_init_timeout,
            "error": err_str,
        }
