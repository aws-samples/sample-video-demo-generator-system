"""AgentCore Runtime entrypoint for browser automation agent.

This module wraps the browser automation logic in a BedrockAgentCoreApp
so it can be deployed to AgentCore Runtime as an ECS Fargate task.
The agent receives invocations from Step Functions (via a Lambda shim)
and executes browser automation scripts using AgentCore Browser + Playwright.
"""

import asyncio
import json
import os
import sys
import traceback

# Ensure /var/task is on sys.path so absolute imports from src.* work
_task_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _task_dir not in sys.path:
    sys.path.insert(0, _task_dir)

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload: dict, context: dict) -> dict:
    """Execute browser automation script.

    Expected payload:
    {
        "requestId": "req-xxx",
        "steps": [...],
        "options": {"video_quality": "1080p"},
        "authConfig": {...} | null
    }

    A short-circuit warmup path is exposed for the EventBridge pre-warmer:

    {
        "warmup": true
    }

    Warmup invocations return immediately *before* any heavy imports or
    boto3 client construction so they finish well within the AgentCore
    Runtime's 30 s ``invoke_agent_runtime`` initialization ceiling. Their
    only purpose is to keep the runtime container hot — the EventBridge
    schedule fires every few minutes so a real user-driven invocation
    never lands on a cold container.
    """
    # Fast path: warm-up ping. Return BEFORE importing executor (which
    # pulls in Playwright, PyAV, AWS SDKs, etc.). The container stays warm
    # because the next user invocation will land on the same Fargate task
    # with all imports already resolved.
    if payload.get("warmup") is True or payload.get("ping") is True:
        return {"warm": True, "request_id": payload.get("requestId", "warmup")}

    # Propagate env vars from the invoker payload into the runtime environment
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

    # Ensure AWS region is set for boto3 clients
    if "AWS_DEFAULT_REGION" not in os.environ:
        region = os.environ.get("AWS_REGION", "us-east-1")
        os.environ["AWS_DEFAULT_REGION"] = region
        os.environ["AWS_REGION"] = region

    from src.executor import ScriptExecutor

    request_id = payload.get("requestId", "")
    steps = (
        payload.get("confirmation", {}).get("steps", [])
        or payload.get("scriptResult", {}).get("steps", [])
        or payload.get("steps", [])
    )
    options = payload.get("options", {})
    auth_config = payload.get("authConfig")

    if not request_id or not steps:
        return {
            "success": False,
            "error": f"requestId and steps are required (got requestId={request_id!r}, steps={len(steps)})",
        }

    print(f"Starting browser automation: request_id={request_id}, steps={len(steps)}")

    executor = ScriptExecutor(request_id, options)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(executor.execute(steps, auth_config))
    except Exception as e:
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e),
            "request_id": request_id,
        }
    finally:
        loop.close()

    return result.model_dump()


if __name__ == "__main__":
    app.run()
