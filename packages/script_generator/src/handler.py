"""Lambda handler entry point for script generation."""

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from .generator import generate_script

logger = Logger()
tracer = Tracer()
metrics = Metrics()


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Generate a demo script from website analysis and description."""
    request_id = event.get("requestId", "")
    description = event.get("description", "")
    analysis = event.get("analysisResult") or event.get("analysis", {})
    feedback = event.get("feedback", "")

    if not request_id or not description:
        raise ValueError("requestId and description are required")

    script = generate_script(request_id, description, analysis, feedback)
    metrics.add_metric(name="ScriptGenerated", unit=MetricUnit.Count, value=1)

    return script.model_dump()
