"""Lambda shim that invokes the AgentCore Runtime browser automation agent.

Step Functions calls this Lambda, which forwards the payload to the
AgentCore Runtime agent via the bedrock-agentcore data plane API.
The agent runs as an ECS Fargate task with no timeout constraints,
connects to AgentCore Browser via Playwright CDP, and returns the
execution result.
"""

import json
import os
import time
import uuid

import boto3
from botocore.config import Config
from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

logger = Logger()
tracer = Tracer()
metrics = Metrics()

REGION = os.environ.get("AWS_REGION", "us-east-1")
AGENT_RUNTIME_ARN = os.environ.get("AGENTCORE_RUNTIME_ARN", "")

# AgentCore Runtime browser automation takes 90-300s.  The default boto3
# read timeout (~60s) causes ReadTimeoutError which triggers Step Functions
# retries, spawning duplicate browser sessions.  Use a generous 15-min
# read timeout and disable boto3-level retries (Step Functions handles retries).
_AGENTCORE_CLIENT_CONFIG = Config(
    read_timeout=900,
    connect_timeout=10,
    retries={"max_attempts": 0},
)


def _extract_region_from_arn(arn: str) -> str | None:
    """Extract the region from an ARN like arn:aws:bedrock-agentcore:us-east-1:..."""
    parts = arn.split(":")
    if len(parts) >= 4 and parts[3]:
        return parts[3]
    return None


def _get_runtime_arn() -> str:
    """Get the AgentCore Runtime ARN from env var or by listing runtimes."""
    if AGENT_RUNTIME_ARN:
        return AGENT_RUNTIME_ARN

    # Fallback: list runtimes and find ours by name
    agent_name = os.environ.get("AGENTCORE_AGENT_NAME", "avdg-browser-agent")
    # Use the Lambda region for discovery — the agent should be in the same region
    client = boto3.client("bedrock-agentcore", region_name=REGION, config=_AGENTCORE_CLIENT_CONFIG)
    try:
        resp = client.list_agent_runtimes(maxResults=50)
        for rt in resp.get("agentRuntimeSummaries", []):
            if agent_name in rt.get("agentRuntimeName", ""):
                arn = rt.get("agentRuntimeArn", "")
                logger.info("Found runtime ARN by name", agent_name=agent_name, arn=arn)
                return arn
    except Exception as e:
        logger.warning("Failed to list runtimes", error=str(e))

    raise RuntimeError(
        f"AGENTCORE_RUNTIME_ARN not set and could not find runtime '{agent_name}'. "
        "Deploy with: agentcore deploy"
    )


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Invoke AgentCore Runtime agent for browser automation.

    Receives the full Step Functions state, forwards it to the agent,
    and returns the result.
    """
    request_id = event.get("requestId", "")

    steps = (
        event.get("confirmation", {}).get("steps", [])
        or event.get("scriptResult", {}).get("steps", [])
        or event.get("steps", [])
    )

    if not request_id or not steps:
        raise ValueError(
            f"requestId and steps required (got requestId={request_id!r}, steps={len(steps)}). "
            "The script generator may have produced an empty script — check the script in DynamoDB."
        )

    logger.info("Invoking AgentCore Runtime agent", request_id=request_id, steps=len(steps))

    runtime_arn = _get_runtime_arn()
    # The AgentCore Runtime may be in a different region than the Lambda.
    # Extract the region from the ARN to ensure we call the right endpoint.
    agentcore_region = _extract_region_from_arn(runtime_arn) or REGION
    logger.info("Using runtime ARN", arn=runtime_arn, agentcore_region=agentcore_region)

    client = boto3.client("bedrock-agentcore", region_name=agentcore_region, config=_AGENTCORE_CLIENT_CONFIG)

    try:
        # Enrich payload with env vars the agent needs
        enriched = dict(event)
        enriched["AGENTCORE_BROWSER_ID"] = os.environ.get("AGENTCORE_BROWSER_ID", "")
        enriched["VIDEOS_BUCKET"] = os.environ.get("VIDEOS_BUCKET", "")
        enriched["DEMO_REQUESTS_TABLE"] = os.environ.get("DEMO_REQUESTS_TABLE", "")
        enriched["VIDEO_METADATA_TABLE"] = os.environ.get("VIDEO_METADATA_TABLE", "")
        payload = json.dumps(enriched).encode("utf-8")

        # Retry on RuntimeClientError (cold-start initialization timeout).
        # AgentCore Runtime containers can take 30-90s to cold-start.
        # Three retries with exponential backoff (45s, 60s) cover the
        # worst-case cold-start while leaving ~10 min of the 15-min
        # Lambda budget for actual agent execution.
        MAX_RETRIES = 3
        RETRY_WAITS = [45, 60]  # seconds between retries
        last_error = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = client.invoke_agent_runtime(
                    agentRuntimeArn=runtime_arn,
                    runtimeSessionId=str(uuid.uuid4()),
                    payload=payload,
                    qualifier="DEFAULT",
                )
                last_error = None
                break
            except Exception as invoke_err:
                err_msg = str(invoke_err)
                is_init_timeout = (
                    "initialization time exceeded" in err_msg.lower()
                    or "runtimeclienterror" in err_msg.lower()
                )
                if is_init_timeout and attempt < MAX_RETRIES:
                    wait_secs = RETRY_WAITS[attempt - 1] if attempt - 1 < len(RETRY_WAITS) else 60
                    logger.warning(
                        "Runtime init timeout — retrying",
                        attempt=attempt,
                        max_retries=MAX_RETRIES,
                        wait_secs=wait_secs,
                        error=err_msg[:200],
                    )
                    time.sleep(wait_secs)
                    last_error = invoke_err
                    continue
                raise

        if last_error:
            raise last_error

        # The response body is a StreamingBody — read it fully
        streaming_body = response.get("response")
        if streaming_body is None:
            raise RuntimeError("No response body from AgentCore Runtime")

        raw_body = streaming_body.read().decode("utf-8")
        result = json.loads(raw_body) if raw_body else {}

        completed = result.get("completed_steps", 0)
        failed = result.get("failed_steps", 0)
        total = result.get("total_steps", 0)
        video_key = result.get("video_s3_key", "")
        agent_success = result.get("success", True)

        logger.info(
            "Agent execution completed",
            request_id=request_id,
            agent_success=agent_success,
            completed_steps=completed,
            failed_steps=failed,
            total_steps=total,
            video_s3_key=video_key,
        )
        metrics.add_metric(name="AgentCoreInvocationCompleted", unit=MetricUnit.Count, value=1)

        # Treat as a failure if the agent runtime returned ``success: false``
        # (the AgentCore Runtime wrapper sets this when an exception
        # propagates up from the script executor — e.g. video encoder
        # crash). Without this check the Lambda would normalize success
        # to True (a few lines below) and the Step Functions workflow
        # would proceed to narration / completion as if a usable
        # recording had been produced.
        if not agent_success:
            error_msg = result.get("error") or "Agent runtime returned success=false with no error message"
            metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
            raise RuntimeError(f"Browser automation failed: {error_msg}")

        # Treat as successful if the agent completed at least one step.
        # Some steps may fail due to dynamic page elements (selector
        # timeouts, etc.) but the recording is still usable.  Only
        # raise if *nothing* was accomplished.
        if completed == 0 and total > 0:
            error_msg = result.get("error", f"All {total} steps failed — no usable recording")
            metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
            raise RuntimeError(f"Browser automation failed: {error_msg}")

        # Defensive guard: if the agent claims success but produced
        # no video at all, still surface this as a failure so SFN
        # does not advance to narration / completion with a
        # non-existent S3 object.
        if not video_key:
            metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
            raise RuntimeError(
                "Browser automation reported success but produced no video_s3_key. "
                "Check the runtime logs for encoder or upload errors."
            )

        if failed > 0:
            logger.warning(
                "Partial step failures (non-fatal)",
                completed=completed,
                failed=failed,
                skipped=result.get("skipped_steps", 0),
            )

        # Normalize success to True for downstream Step Functions states
        # so the workflow continues to narration/video assembly.
        result["success"] = True
        return result

    except client.exceptions.ResourceNotFoundException as e:
        logger.error("AgentCore runtime not found", arn=runtime_arn)
        raise RuntimeError(
            f"AgentCore runtime not found: {runtime_arn}. Deploy with: agentcore deploy"
        ) from e
    except client.exceptions.ThrottlingException as e:
        logger.error("AgentCore invocation throttled")
        raise RuntimeError("AgentCore invocation throttled — retry later") from e
    except json.JSONDecodeError as e:
        logger.error("Failed to parse agent response", error=str(e), raw=raw_body[:500])
        raise RuntimeError(f"Invalid JSON from agent: {e}") from e
    except Exception as e:
        if "invoke_agent_runtime" in str(e).lower() or "ResourceNotFoundException" in type(e).__name__:
            raise
        logger.error("AgentCore invocation failed", error=str(e), error_type=type(e).__name__)
        metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
        raise
