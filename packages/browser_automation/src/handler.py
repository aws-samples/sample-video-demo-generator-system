"""Lambda handler entry point for browser automation via AgentCore Browser."""

import asyncio

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from .executor import ScriptExecutor

logger = Logger()
tracer = Tracer()
metrics = Metrics()


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Execute browser automation script via AgentCore Browser.

    Input comes from Step Functions with the full workflow state:
    - requestId: demo request ID
    - scriptResult or confirmation.steps: the confirmed script steps
    - options: video quality, etc.
    - authConfig: optional authentication configuration
    """
    request_id = event.get("requestId", "")

    # Steps can come from multiple places in the Step Functions payload
    steps = (
        event.get("confirmation", {}).get("steps", [])
        or event.get("scriptResult", {}).get("steps", [])
        or event.get("steps", [])
    )
    options = event.get("options", {})
    auth_config = event.get("authConfig")

    if not request_id or not steps:
        raise ValueError(f"requestId and steps are required (got requestId={request_id!r}, steps count={len(steps)})")

    logger.info("Starting browser automation", request_id=request_id, steps=len(steps))

    executor = ScriptExecutor(request_id, options)

    # Run the async executor
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(executor.execute(steps, auth_config))
    finally:
        loop.close()

    metrics.add_metric(name="BrowserExecutionCompleted", unit=MetricUnit.Count, value=1)
    if not result.success:
        metrics.add_metric(name="BrowserExecutionFailed", unit=MetricUnit.Count, value=1)
        raise RuntimeError(
            f"Browser execution failed: {result.failed_steps}/{result.total_steps} steps failed"
        )

    return result.model_dump()
