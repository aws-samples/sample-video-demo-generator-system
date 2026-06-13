"""API Router — dispatches API Gateway proxy requests to the correct handler."""
# Force CDK re-bundle: 2026-03-07

import json
import re

from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from ..utils.cors import cors_headers
from . import (
    health,
    submit_demo,
    list_demos,
    get_demo,
    get_demo_stats,
    get_demo_status,
    get_script,
    update_script,
    confirm_script,
    regenerate_script,
    delete_demo,
    update_retention,
    settings,
    flush_cache,
)

logger = Logger()

# Route table: (method, regex_pattern) → handler function
# Order matters — more specific patterns first
_ROUTES: list[tuple[str, re.Pattern, callable]] = [
    ("GET",    re.compile(r"^/api/health$"),                          health.handler),
    ("GET",    re.compile(r"^/api/demos/stats$"),                     get_demo_stats.handler),
    ("DELETE", re.compile(r"^/api/analysis/cache$"),                   flush_cache.handler),
    ("POST",   re.compile(r"^/api/demos$"),                           submit_demo.handler),
    ("GET",    re.compile(r"^/api/demos$"),                           list_demos.handler),
    ("GET",    re.compile(r"^/api/demos/([^/]+)/status$"),            get_demo_status.handler),
    ("GET",    re.compile(r"^/api/demos/([^/]+)/script$"),            get_script.handler),
    ("PUT",    re.compile(r"^/api/demos/([^/]+)/script$"),            update_script.handler),
    ("POST",   re.compile(r"^/api/demos/([^/]+)/script/confirm$"),    confirm_script.handler),
    ("POST",   re.compile(r"^/api/demos/([^/]+)/script/regenerate$"), regenerate_script.handler),
    ("DELETE", re.compile(r"^/api/demos/([^/]+)$"),                   delete_demo.handler),
    ("PUT",    re.compile(r"^/api/demos/([^/]+)/retention$"),         update_retention.handler),
    ("GET",    re.compile(r"^/api/demos/([^/]+)$"),                   get_demo.handler),
    ("GET",    re.compile(r"^/api/settings$"),                        settings.handler),
    ("PUT",    re.compile(r"^/api/settings$"),                        settings.handler),
]


@logger.inject_lambda_context(log_event=True)
def handler(event: dict, context: LambdaContext) -> dict:
    """Route incoming API Gateway proxy request to the appropriate handler."""
    # Handle direct Lambda invocations from Step Functions (storeTaskToken)
    if event.get("action") == "storeTaskToken":
        return _handle_store_task_token(event, context)

    method = event.get("httpMethod", "GET").upper()
    path = event.get("path", "/")

    logger.info("Routing request", method=method, path=path)

    for route_method, pattern, route_handler in _ROUTES:
        if method == route_method and pattern.match(path):
            # Extract path parameters from regex groups and inject into event
            match = pattern.match(path)
            if match and match.groups():
                params = event.get("pathParameters") or {}
                # First capture group is typically the resource ID
                params["id"] = match.group(1)
                event["pathParameters"] = params
            return route_handler(event, context)

    logger.warning("No route matched", method=method, path=path)
    return {
        "statusCode": 404,
        "headers": cors_headers(),
        "body": json.dumps({"error": "NOT_FOUND", "message": "Route not found"}),
    }


def _handle_store_task_token(event: dict, context: LambdaContext) -> dict:
    """Store task token from Step Functions waitForTaskToken callback."""
    import boto3
    from ..utils.config import get_table_name

    request_id = event.get("requestId", "")
    task_token = event.get("taskToken", "")

    if not request_id or not task_token:
        logger.error("Missing requestId or taskToken in storeTaskToken call")
        return {"statusCode": 400, "error": "Missing requestId or taskToken"}

    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(get_table_name("demo-requests"))
    table.update_item(
        Key={"requestId": request_id},
        UpdateExpression="SET taskToken = :t",
        ExpressionAttributeValues={":t": task_token},
    )
    logger.info("Task token stored", request_id=request_id)
    return {"statusCode": 200, "stored": True}
