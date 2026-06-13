"""Lambda handler entry point for website analysis."""

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from .analyzer import analyze_website

logger = Logger()
tracer = Tracer()
metrics = Metrics()


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Analyze a website and return structured analysis."""
    url = event.get("targetUrl") or event.get("url", "")
    request_id = event.get("requestId", "")

    if not url:
        raise ValueError("targetUrl is required")

    logger.info("Starting analysis", url=url, request_id=request_id)

    result = analyze_website(url, request_id)
    metrics.add_metric(name="WebsiteAnalyzed", unit=MetricUnit.Count, value=1)

    return result.model_dump()
