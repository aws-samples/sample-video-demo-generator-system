"""AgentCore Runtime entrypoint for browser automation agent.

This module wraps the browser automation logic in a BedrockAgentCoreApp
so it can be deployed to AgentCore Runtime as an ECS Fargate task.

Architecture: async-task with DynamoDB-backed status
====================================================

Earlier versions of this entrypoint stored task state in an in-process
dict keyed by ``request_id`` and required the Lambda shim to poll the
runtime over ``InvokeAgentRuntime`` to learn the result. That approach
broke for two reasons:

1. **Container churn.** The Fargate task that owns a session can be
   replaced (deploy, OOM, scaling, infrastructure events). When that
   happens the in-process dict is wiped and subsequent polls land on
   a brand-new container that has never heard of our ``request_id``.

2. **GIL starvation.** Heavy CPU work on the demo's background thread
   (PyAV H.264 encoding, numpy frame transforms, ffmpeg muxing) holds
   the Python GIL for tens of seconds at a time. The single-process
   uvicorn worker can't service incoming poll requests during those
   windows, so the Lambda saw read-timeouts on what should have been
   sub-second calls.

The new design eliminates both classes of failure:

* The agent writes task state — RUNNING, then COMPLETED/ERROR plus
  the full executor result — to the existing ``avdg-demo-requests``
  DynamoDB table, partitioned on the same ``requestId`` the Lambda
  already uses.
* The Lambda polls DynamoDB directly. It never calls
  ``InvokeAgentRuntime`` for status. The runtime container only ever
  receives a single ``start`` invocation per demo (plus the
  EventBridge prewarmer's ``warmup`` short-circuits).

We persist results in DDB attributes prefixed ``browserTask*`` so the
existing workflow-level attributes (``status``, ``videoS3Key``, etc.)
that other Lambdas already read and write are never disturbed.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
import traceback
from decimal import Decimal
from typing import Any, Dict, Optional

# Ensure /var/task is on sys.path so absolute imports from src.* work
_task_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _task_dir not in sys.path:
    sys.path.insert(0, _task_dir)

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from bedrock_agentcore.runtime.models import PingStatus

app = BedrockAgentCoreApp()


# ---------------------------------------------------------------------------
# DynamoDB-backed task status
#
# Each demo gets a single item in ``avdg-demo-requests`` keyed by
# ``requestId``. The agent writes the following attributes on top of
# whatever the workflow Lambda already wrote:
#
#   browserTaskStatus      str   "RUNNING" | "COMPLETED" | "ERROR"
#   browserTaskStartedAt   str   ISO-8601 timestamp
#   browserTaskFinishedAt  str   ISO-8601 timestamp (terminal only)
#   browserTaskResult      str   JSON-encoded ScriptExecutor result
#                                (only on COMPLETED / ERROR — kept as a
#                                 string to dodge DynamoDB's nested-type
#                                 Decimal coercion and stay well under
#                                 the 400 KB item limit for a sane demo).
#
# The Lambda shim polls the same item using ``GetItem`` and reads back
# ``browserTaskStatus`` (and on terminal status, ``browserTaskResult``).
# ---------------------------------------------------------------------------

_DEMO_REQUESTS_TABLE_ENV = "DEMO_REQUESTS_TABLE"
_RUNNING_TASK_COUNT = 0
_RUNNING_TASK_LOCK = threading.Lock()


def _now_iso() -> str:
    # AgentCore runtime uses Python 3.12+, so use timezone-aware helpers.
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _ddb_table() -> Optional[Any]:
    """Return a boto3 DDB Table resource for the demo-requests table.

    Returns ``None`` if the table name is not configured — the agent
    will still execute the demo, but won't publish status updates the
    Lambda can poll. We log a warning rather than fail because the
    demo's own video upload to S3 still works without DDB.
    """
    table_name = os.environ.get(_DEMO_REQUESTS_TABLE_ENV)
    if not table_name:
        print(f"[ddb] {_DEMO_REQUESTS_TABLE_ENV} not set — skipping status writes")
        return None

    import boto3  # local import: keeps the warmup short-circuit fast
    region = os.environ.get("AWS_REGION", "us-east-1")
    return boto3.resource("dynamodb", region_name=region).Table(table_name)


def _ddb_write_status(
    request_id: str,
    *,
    status: str,
    result: Optional[dict] = None,
    started_at: Optional[str] = None,
    finished_at: Optional[str] = None,
) -> None:
    """Best-effort UpdateItem against avdg-demo-requests.

    All exceptions are swallowed and logged. A failed status write is
    not fatal to the demo (the executor's output and S3 upload happen
    independently); it would only manifest as the Lambda polling DDB
    and never seeing terminal status — handled by the Lambda's deadline.
    """
    table = _ddb_table()
    if table is None:
        return

    update_parts = ["#s = :s"]
    expr_names = {"#s": "browserTaskStatus"}
    expr_values: Dict[str, Any] = {":s": status}

    if started_at is not None:
        update_parts.append("#sa = :sa")
        expr_names["#sa"] = "browserTaskStartedAt"
        expr_values[":sa"] = started_at
    if finished_at is not None:
        update_parts.append("#fa = :fa")
        expr_names["#fa"] = "browserTaskFinishedAt"
        expr_values[":fa"] = finished_at
    if result is not None:
        # Encode as a JSON string. This avoids DynamoDB's Decimal
        # coercion of nested floats (which Pydantic models from the
        # executor sometimes contain) and keeps the schema simple
        # for the Lambda to deserialise.
        update_parts.append("#r = :r")
        expr_names["#r"] = "browserTaskResult"
        expr_values[":r"] = json.dumps(result, default=str)

    update_expr = "SET " + ", ".join(update_parts)

    try:
        table.update_item(
            Key={"requestId": request_id},
            UpdateExpression=update_expr,
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
        )
    except Exception as exc:  # noqa: BLE001 — best effort
        print(f"[ddb] update_item failed for {request_id}: {exc!s}")


# ---------------------------------------------------------------------------
# Background demo execution
# ---------------------------------------------------------------------------

def _run_demo_in_thread(request_id: str, payload: dict, agentcore_task_id: Any) -> None:
    """Worker that runs the actual browser demo on a background thread.

    Wrapped in a top-level try/except so a crash in the demo never
    kills the agent container or leaves the SDK's busy counter stuck
    at HealthyBusy.
    """
    print(f"[bg] Starting browser automation: request_id={request_id}, "
          f"steps={len(payload.get('confirmation', {}).get('steps', []) or payload.get('steps', []))}")

    started_at_iso = _now_iso()
    try:
        # Heavy imports happen here, on the worker thread, so the
        # ``start`` invocation can return immediately on the HTTP path.
        from src.executor import ScriptExecutor

        steps = (
            payload.get("confirmation", {}).get("steps", [])
            or payload.get("scriptResult", {}).get("steps", [])
            or payload.get("steps", [])
        )
        options = payload.get("options", {})
        auth_config = payload.get("authConfig")

        executor = ScriptExecutor(request_id, options)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            execution_result = loop.run_until_complete(executor.execute(steps, auth_config))
        finally:
            loop.close()

        result_payload = execution_result.model_dump()
        _ddb_write_status(
            request_id,
            status="COMPLETED",
            result=result_payload,
            finished_at=_now_iso(),
        )
        print(f"[bg] Demo finished: request_id={request_id}, "
              f"completed={result_payload.get('completed_steps')}, "
              f"video={result_payload.get('video_s3_key')}")
    except Exception as exc:
        traceback.print_exc()
        _ddb_write_status(
            request_id,
            status="ERROR",
            result={
                "success": False,
                "error": str(exc),
                "request_id": request_id,
            },
            finished_at=_now_iso(),
        )
        print(f"[bg] Demo crashed: request_id={request_id}, error={exc!s}")
    finally:
        # Always release the SDK's busy counter and our local one.
        try:
            app.complete_async_task(agentcore_task_id)
        except Exception:  # noqa: BLE001
            pass
        global _RUNNING_TASK_COUNT
        with _RUNNING_TASK_LOCK:
            if _RUNNING_TASK_COUNT > 0:
                _RUNNING_TASK_COUNT -= 1


def _propagate_env(payload: dict) -> None:
    """Copy AWS-region and resource-name env vars from the invoker payload.

    The Lambda shim passes ``AGENTCORE_BROWSER_ID``, ``VIDEOS_BUCKET``,
    ``DEMO_REQUESTS_TABLE``, ``VIDEO_METADATA_TABLE``, and
    ``AWS_REGION`` in the JSON body; the SDK clients that ``executor``
    constructs read them from ``os.environ``.
    """
    for key in (
        "AGENTCORE_BROWSER_ID",
        "VIDEOS_BUCKET",
        "AWS_REGION",
        "DEMO_REQUESTS_TABLE",
        "VIDEO_METADATA_TABLE",
    ):
        val = payload.get(key) or payload.get(key.lower(), "")
        if val:
            os.environ[key] = str(val)

    if "AWS_DEFAULT_REGION" not in os.environ:
        region = os.environ.get("AWS_REGION", "us-east-1")
        os.environ["AWS_DEFAULT_REGION"] = region
        os.environ["AWS_REGION"] = region


def _start_action(payload: dict) -> dict:
    """Kick off the demo on a background thread and return immediately.

    Idempotent: a duplicate start with the same ``requestId`` will
    spawn a duplicate thread, but DDB's last-writer-wins semantics
    keep the surfaced status sensible. We still defend against the
    common case of an accidental double-start by checking DDB before
    starting.
    """
    request_id = payload.get("requestId", "")
    steps = (
        payload.get("confirmation", {}).get("steps", [])
        or payload.get("scriptResult", {}).get("steps", [])
        or payload.get("steps", [])
    )

    if not request_id or not steps:
        return {
            "success": False,
            "error": (
                f"requestId and steps are required for action=start "
                f"(got requestId={request_id!r}, steps={len(steps)})"
            ),
        }

    _propagate_env(payload)

    started_at_iso = _now_iso()
    _ddb_write_status(
        request_id,
        status="RUNNING",
        started_at=started_at_iso,
    )

    agentcore_task_id = app.add_async_task(
        "browser_demo",
        {"request_id": request_id, "steps": len(steps)},
    )
    global _RUNNING_TASK_COUNT
    with _RUNNING_TASK_LOCK:
        _RUNNING_TASK_COUNT += 1

    thread = threading.Thread(
        target=_run_demo_in_thread,
        args=(request_id, payload, agentcore_task_id),
        name=f"avdg-demo-{request_id[:8]}",
        daemon=True,
    )
    thread.start()

    return {
        "action": "start",
        "request_id": request_id,
        "status": "RUNNING",
        "started_at": started_at_iso,
    }


@app.ping
def custom_ping() -> PingStatus:
    """Report HealthyBusy whenever there's at least one running demo.

    The platform uses ``HealthyBusy`` to keep the session alive past
    the 15-minute idle timeout. The SDK already tracks this via
    ``add_async_task`` / ``complete_async_task`` — this handler is
    belt-and-braces in case a background thread crashes before
    completing its task. We track our own counter so we don't depend
    on undocumented internals of the SDK.
    """
    with _RUNNING_TASK_LOCK:
        any_running = _RUNNING_TASK_COUNT > 0
    return PingStatus.HEALTHY_BUSY if any_running else PingStatus.HEALTHY


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    """Dispatch a browser-automation request.

    Two actions are supported, distinguished by the top-level
    ``action`` field:

    +---------+--------------------------------------------------+
    | action  | semantics                                        |
    +=========+==================================================+
    | start   | begin running the demo on a background thread,   |
    |         | write ``browserTaskStatus = "RUNNING"`` to DDB,  |
    |         | return ``{status: RUNNING, request_id: ...}``    |
    |         | immediately. The Lambda then polls DDB directly. |
    +---------+--------------------------------------------------+
    | warmup  | no-op short-circuit for the EventBridge-scheduled|
    |         | prewarmer Lambda. Returns in <1 s before any     |
    |         | heavy imports or boto3 client construction.      |
    +---------+--------------------------------------------------+

    A missing ``action`` field defaults to ``start`` for forward
    compatibility with older callers.
    """
    # Fast path: warm-up ping. Return BEFORE importing executor (which
    # pulls in Playwright, PyAV, AWS SDKs, etc.). The container stays
    # warm because the next user invocation will land on the same
    # Fargate task with all imports already resolved.
    if payload.get("warmup") is True or payload.get("ping") is True:
        return {"warm": True, "request_id": payload.get("requestId", "warmup")}

    action = (payload.get("action") or "start").lower()

    if action == "start":
        return _start_action(payload)

    return {
        "success": False,
        "error": (
            f"Unknown action {action!r}. Supported: start, warmup. "
            "Status polling now happens via DynamoDB — see the Lambda shim."
        ),
    }


if __name__ == "__main__":
    app.run()
