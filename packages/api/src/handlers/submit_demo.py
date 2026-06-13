"""POST /api/demos — Submit a new demo generation request."""

import json
import uuid
from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..models.demo_request import CreateDemoRequest, DemoStatus
from ..utils.auth_context import UnauthorizedError, get_user_id
from ..utils.config import get_state_machine_arn, get_table_name
from ..utils.cors import cors_headers

logger = Logger()
tracer = Tracer()
metrics = Metrics()

dynamodb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")


@tracer.capture_lambda_handler
@logger.inject_lambda_context(log_event=True)
@metrics.log_metrics(capture_cold_start_metric=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Handle demo submission."""
    try:
        user_id = get_user_id(event)
    except UnauthorizedError as e:
        logger.warning("Unauthorized submit_demo call", reason=str(e))
        return _response(401, {"error": "UNAUTHORIZED", "message": "Authentication required"})

    try:
        body = json.loads(event.get("body") or "{}")
        request = CreateDemoRequest(**body)
    except Exception as e:
        logger.warning("Invalid request", error=str(e))
        return _response(400, {"error": "VALIDATION_ERROR", "message": str(e)})

    demo_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()

    item = {
        "requestId": demo_id,
        "userId": user_id,
        "targetUrl": str(request.target_url),
        "description": request.description,
        "status": DemoStatus.SUBMITTED,
        "options": request.options.model_dump(),
        "createdAt": now,
        "updatedAt": now,
    }
    if request.idempotency_key:
        item["idempotencyKey"] = request.idempotency_key

    table = dynamodb.Table(get_table_name("demo-requests"))
    table.put_item(Item=item)
    logger.info("Demo request created", demo_id=demo_id)

    # Start Step Functions workflow
    sfn.start_execution(
        stateMachineArn=get_state_machine_arn(),
        name=f"demo-{demo_id}",
        input=json.dumps({
            "requestId": demo_id,
            "userId": user_id,
            "targetUrl": str(request.target_url),
            "description": request.description,
            "options": request.options.model_dump(),
        }),
    )
    metrics.add_metric(name="DemoSubmitted", unit=MetricUnit.Count, value=1)

    return _response(202, {"demoId": demo_id, "status": DemoStatus.SUBMITTED})


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": cors_headers(),
        "body": json.dumps(body),
    }
