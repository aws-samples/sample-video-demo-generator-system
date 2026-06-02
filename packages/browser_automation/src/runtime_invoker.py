"""Lambda shim that starts a browser-automation demo on AgentCore Runtime
and polls DynamoDB for completion.

Architecture: start + DDB-poll
==============================

Step Functions calls this Lambda. Two earlier designs (synchronous
``InvokeAgentRuntime`` and start + runtime-poll) both broke for
real-world demos:

* The data plane has an empirical ~5-minute ceiling on a synchronous
  invocation, so a long demo would surface the misleading
  ``RuntimeClientError: Runtime initialization time exceeded`` while
  the agent's container kept running.
* Polling the runtime via repeated short ``InvokeAgentRuntime`` calls
  was vulnerable to GIL starvation in the agent's HTTP server during
  heavy CPU work (PyAV encoding) and to container churn that wiped the
  in-process task registry.

The current design eliminates both:

1. Issue a single short ``start`` call to the agent. The agent writes
   ``browserTaskStatus = "RUNNING"`` to the existing
   ``avdg-demo-requests`` DDB table, kicks off the demo on a daemon
   thread, and returns immediately.
2. Poll DDB directly with ``GetItem`` until the agent writes
   ``COMPLETED`` or ``ERROR`` plus the executor result. The agent
   container is never asked for status.

DDB polls cost ~$0 at our volume and never time out from GIL
starvation, so the Lambda is robust to whatever the runtime does
during the demo.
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
DEMO_REQUESTS_TABLE = os.environ.get("DEMO_REQUESTS_TABLE", "")

# The ``start`` call is short (the agent kicks off a thread and
# returns), so we use a tight read timeout. boto3-level retries are
# disabled — start is idempotent enough that we surface a real error
# rather than spawn duplicate executions.
_AGENTCORE_CLIENT_CONFIG = Config(
    read_timeout=30,
    connect_timeout=10,
    retries={"max_attempts": 0},
)

# DDB poll cadence. A demo finishes in 90 s – 7 min, so we poll every
# 5 s (≈170 polls in the worst case) and cap total wait at 14 minutes —
# leaving ~1 min of the 15-min Lambda budget for cleanup.
_POLL_INTERVAL_SECONDS = 5
_POLL_MAX_WAIT_SECONDS = 840

_TERMINAL_STATUSES = {"COMPLETED", "ERROR"}

# AgentCore Runtime browser automation typically takes 90 s – 7 min.
# We no longer issue a single synchronous InvokeAgentRuntime call —
# the data plane has an empirical ~5-minute ceiling on synchronous
# responses, so a long demo would routinely exceed it and surface
# the misleading ``RuntimeClientError: Runtime initialization time
# exceeded`` while the agent's container kept running. Instead we
# follow the AgentCore async-task pattern (see the agent-side
# ``agentcore_app.py``): one short ``start`` call, and the agent
# writes status to DDB which the Lambda polls directly.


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

    # Fallback: list runtimes and find ours by name.
    # ListAgentRuntimes is a CONTROL-plane API, so it must be called on the
    # ``bedrock-agentcore-control`` client — the data-plane
    # ``bedrock-agentcore`` client (used for InvokeAgentRuntime below) does not
    # expose it. The control-plane response returns the list under
    # ``agentRuntimes`` (each item has ``agentRuntimeName``/``agentRuntimeArn``).
    agent_name = os.environ.get("AGENTCORE_AGENT_NAME", "avdg-browser-agent")
    # Use the Lambda region for discovery — the agent should be in the same region
    client = boto3.client("bedrock-agentcore-control", region_name=REGION, config=_AGENTCORE_CLIENT_CONFIG)
    try:
        resp = client.list_agent_runtimes(maxResults=50)
        for rt in resp.get("agentRuntimes", []):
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

    if not DEMO_REQUESTS_TABLE:
        raise RuntimeError(
            "DEMO_REQUESTS_TABLE env var not set on the Lambda. "
            "The DDB-backed poll loop cannot run without it."
        )
    ddb_table = boto3.resource("dynamodb", region_name=REGION).Table(DEMO_REQUESTS_TABLE)
    client = boto3.client("bedrock-agentcore", region_name=agentcore_region, config=_AGENTCORE_CLIENT_CONFIG)

    try:
        # ---- Build the start payload --------------------------------------
        # Enrich with env vars the agent needs (the agent reads these
        # from os.environ via _propagate_env in agentcore_app.py).
        enriched = dict(event)
        enriched["AGENTCORE_BROWSER_ID"] = os.environ.get("AGENTCORE_BROWSER_ID", "")
        enriched["VIDEOS_BUCKET"] = os.environ.get("VIDEOS_BUCKET", "")
        enriched["DEMO_REQUESTS_TABLE"] = DEMO_REQUESTS_TABLE
        enriched["VIDEO_METADATA_TABLE"] = os.environ.get("VIDEO_METADATA_TABLE", "")

        start_payload = json.dumps({**enriched, "action": "start"}).encode("utf-8")
        session_id = str(uuid.uuid4())

        # ---- 1. Start --------------------------------------------------------
        # Returns immediately (<1 s). The agent writes
        # ``browserTaskStatus = "RUNNING"`` to DDB and kicks off the
        # demo on a daemon thread.
        try:
            start_response = client.invoke_agent_runtime(
                agentRuntimeArn=runtime_arn,
                runtimeSessionId=session_id,
                payload=start_payload,
                qualifier="DEFAULT",
            )
        except Exception as invoke_err:
            err_msg = str(invoke_err)
            is_init_timeout = (
                "initialization time exceeded" in err_msg.lower()
                or "runtimeclienterror" in err_msg.lower()
            )
            if is_init_timeout:
                # With the start-only design the call should be fast.
                # If we still time out, the container is genuinely
                # cold and the prewarmer Lambda hasn't kept it hot.
                logger.error(
                    "Cold-start exceeded data-plane ceiling on START call. "
                    "Pre-warmer may not be running.",
                    error=err_msg[:300],
                )
                metrics.add_metric(
                    name="AgentCoreRuntimeInitTimeout",
                    unit=MetricUnit.Count,
                    value=1,
                )
            raise

        start_body = start_response.get("response")
        if start_body is None:
            raise RuntimeError("No response body from AgentCore Runtime START")
        start_raw = start_body.read().decode("utf-8")
        start_result = json.loads(start_raw) if start_raw else {}

        if start_result.get("status") != "RUNNING":
            # Defensive: if the agent rejects the payload it returns
            # ``{success: false, error: ...}`` without a status field.
            raise RuntimeError(
                f"Agent rejected START call: {start_result.get('error', start_raw[:300])}"
            )

        logger.info(
            "AgentCore Runtime task started",
            request_id=request_id,
            session_id=session_id,
        )

        # ---- 2. Poll DDB until the agent reports terminal status ------------
        deadline = time.monotonic() + _POLL_MAX_WAIT_SECONDS
        poll_count = 0
        loop_start = time.monotonic()
        terminal_status: str = ""
        result: dict = {}

        while time.monotonic() < deadline:
            time.sleep(_POLL_INTERVAL_SECONDS)
            poll_count += 1

            try:
                ddb_resp = ddb_table.get_item(
                    Key={"requestId": request_id},
                    ConsistentRead=True,
                    ProjectionExpression=(
                        "#s, browserTaskFinishedAt, browserTaskResult"
                    ),
                    ExpressionAttributeNames={"#s": "browserTaskStatus"},
                )
            except Exception as ddb_err:
                # DDB hiccups are rare and typically transient. Log
                # and try again on the next tick — the deadline still
                # bounds us.
                logger.warning(
                    "DDB get_item failed — retrying on next tick",
                    request_id=request_id,
                    poll_count=poll_count,
                    error=str(ddb_err)[:200],
                )
                continue

            item = ddb_resp.get("Item") or {}
            ddb_status = item.get("browserTaskStatus")

            if ddb_status in _TERMINAL_STATUSES:
                terminal_status = ddb_status
                raw_result = item.get("browserTaskResult")
                if isinstance(raw_result, str) and raw_result:
                    try:
                        result = json.loads(raw_result)
                    except json.JSONDecodeError as decode_err:
                        raise RuntimeError(
                            f"Agent wrote unparsable browserTaskResult: {decode_err}"
                        ) from decode_err
                else:
                    result = {}
                logger.info(
                    "Agent task reached terminal status",
                    request_id=request_id,
                    status=ddb_status,
                    polls=poll_count,
                    elapsed_s=round(time.monotonic() - loop_start, 1),
                )
                break

            if ddb_status == "RUNNING":
                if poll_count % 6 == 0:
                    logger.info(
                        "Demo still running",
                        request_id=request_id,
                        poll_count=poll_count,
                        elapsed_s=round(time.monotonic() - loop_start, 1),
                    )
                continue

            # Status not yet written, or some other intermediate state.
            # Treat as RUNNING and keep polling — DDB is eventually
            # consistent across the agent's UpdateItem.
            if poll_count % 12 == 0:
                logger.info(
                    "Awaiting agent status write",
                    request_id=request_id,
                    poll_count=poll_count,
                    seen_status=ddb_status,
                )
        else:
            # Loop exited via the while-condition (deadline reached).
            raise RuntimeError(
                f"Browser automation did not finish within "
                f"{_POLL_MAX_WAIT_SECONDS}s ({poll_count} polls). "
                "Agent may still be running — check runtime logs."
            )

        # ---- 3. Interpret the result ----------------------------------------
        completed = result.get("completed_steps", 0)
        failed = result.get("failed_steps", 0)
        total = result.get("total_steps", 0)
        video_key = result.get("video_s3_key", "")
        agent_success = result.get("success", True)

        logger.info(
            "Agent execution completed",
            request_id=request_id,
            terminal_status=terminal_status,
            agent_success=agent_success,
            completed_steps=completed,
            failed_steps=failed,
            total_steps=total,
            video_s3_key=video_key,
        )
        metrics.add_metric(name="AgentCoreInvocationCompleted", unit=MetricUnit.Count, value=1)

        # Decide whether the run produced a usable recording. The agent
        # marks ``success: false`` whenever ANY step throws (e.g. a flaky
        # selector on a long demo) — but the recorder still uploads the
        # video for everything that did execute. Failing the whole run on
        # a single step crash would discard otherwise-usable footage.
        #
        # Treat the run as fatal only when the agent left us nothing to
        # work with downstream:
        #   - no video_s3_key (the encoder/upload itself crashed), OR
        #   - every step failed (no footage to narrate over).
        # In every other case we keep the partial recording and let the
        # Step Functions workflow continue to narration / assembly.
        no_usable_video = not video_key
        all_steps_failed = completed == 0 and total > 0

        if no_usable_video or all_steps_failed:
            if all_steps_failed:
                error_msg = result.get("error") or f"All {total} steps failed — no usable recording"
            elif not agent_success:
                error_msg = (
                    result.get("error")
                    or "Agent runtime returned success=false and produced no video_s3_key"
                )
            else:
                error_msg = (
                    "Browser automation reported success but produced no video_s3_key. "
                    "Check the runtime logs for encoder or upload errors."
                )
            metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
            raise RuntimeError(f"Browser automation failed: {error_msg}")

        # Soft failure: agent flagged success=false but we have a video
        # and at least one completed step. Log the partial nature so it
        # is visible in CloudWatch but proceed downstream.
        if not agent_success:
            logger.warning(
                "Agent reported success=false but produced a usable recording — proceeding",
                request_id=request_id,
                completed_steps=completed,
                failed_steps=failed,
                total_steps=total,
                video_s3_key=video_key,
                agent_error=result.get("error"),
            )
            metrics.add_metric(name="AgentCorePartialSuccess", unit=MetricUnit.Count, value=1)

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
        logger.error("Failed to parse agent response", error=str(e))
        raise RuntimeError(f"Invalid JSON from agent: {e}") from e
    except Exception as e:
        if "invoke_agent_runtime" in str(e).lower() or "ResourceNotFoundException" in type(e).__name__:
            raise
        logger.error("AgentCore invocation failed", error=str(e), error_type=type(e).__name__)
        metrics.add_metric(name="AgentCoreInvocationFailed", unit=MetricUnit.Count, value=1)
        raise
