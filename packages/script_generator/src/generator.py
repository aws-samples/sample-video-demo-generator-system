"""Script generation orchestration — model select, prompt, parse."""

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import boto3
from aws_lambda_powertools import Logger

from .config import get_table_name
from .model_selector import assess_complexity, get_model_id
from .models import (
    AutomationAction,
    DemoScript,
    ElementTarget,
    NarrationSegment,
    ScriptMetadata,
    ScriptStep,
    StepTiming,
)
from .narration_assigner import assign_narration_importance
from .prompt_builder import SYSTEM_PROMPT, build_prompt
from .script_validator import validate_script

logger = Logger()

bedrock = boto3.client("bedrock-runtime")
dynamodb = boto3.resource("dynamodb")


def generate_script(
    request_id: str,
    description: str,
    analysis: dict,
    feedback: str = "",
) -> DemoScript:
    """Generate a demo script using Bedrock."""
    # Assess complexity
    feasibility = analysis.get("feasibility", {})
    complexity = assess_complexity(
        step_estimate=len(analysis.get("elements", [])),
        feasibility_score=feasibility.get("overall", 70),
        has_auth=any("password" in e.get("selector", "") for e in analysis.get("elements", [])),
        is_multi_page=True,
    )

    model_id = get_model_id(complexity)
    messages = build_prompt(description, analysis, feedback)

    # Invoke Bedrock
    logger.info("Invoking Bedrock", model_id=model_id, complexity=complexity)
    response = bedrock.converse(
        modelId=model_id,
        system=[{"text": SYSTEM_PROMPT}],
        messages=messages,
        inferenceConfig={"maxTokens": 8192, "temperature": 0.3},
    )

    # Parse response
    output_text = response["output"]["message"]["content"][0]["text"]
    steps = _parse_steps(output_text)
    if not steps:
        # Fail fast rather than store an empty DRAFT script and dump the
        # user on a blank confirmation screen. Step Functions catches the
        # raised error and marks the demo FAILED with a meaningful message,
        # which is more actionable than a silent zero-step demo.
        logger.error(
            "Script generation produced zero parseable steps",
            output_len=len(output_text),
            output_preview=output_text[:300],
        )
        raise RuntimeError(
            "Script generation produced zero parseable steps from the model output. "
            "The model response may have been truncated or malformed; consider "
            "regenerating the script."
        )
    steps = assign_narration_importance(steps)

    # Validate
    validation = validate_script(steps, analysis)
    if not validation.valid:
        logger.warning("Script validation failed", errors=validation.errors)

    script_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()

    script = DemoScript(
        script_id=script_id,
        request_id=request_id,
        steps=steps,
        metadata=ScriptMetadata(
            total_steps=len(steps),
            estimated_duration=sum(s.timing.estimated_duration for s in steps) // 1000,
            complexity=complexity,
        ),
        status="DRAFT",
    )

    # Store in DynamoDB (convert floats to Decimal for DynamoDB compatibility)
    table = dynamodb.Table(get_table_name("demo-scripts"))
    item_json = json.dumps({
        "scriptId": script_id,
        "requestId": request_id,
        "steps": [s.model_dump() for s in steps],
        "metadata": script.metadata.model_dump(),
        "status": "DRAFT",
        "createdAt": now,
        "updatedAt": now,
    })
    table.put_item(Item=json.loads(item_json, parse_float=Decimal))

    # Update demo-requests status to AWAITING_CONFIRMATION so the UI knows the script is ready
    demos_table = dynamodb.Table(get_table_name("demo-requests"))
    demos_table.update_item(
        Key={"requestId": request_id},
        UpdateExpression="SET #s = :s, updatedAt = :u",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "AWAITING_CONFIRMATION", ":u": now},
    )

    logger.info("Script generated", script_id=script_id, steps=len(steps))
    return script


def _parse_steps(text: str) -> list[ScriptStep]:
    """Parse Bedrock response into ScriptStep objects."""
    import re

    # Extract JSON from response (may be wrapped in markdown code blocks)
    cleaned = text.strip()

    # Strip markdown code fences — handle truncated responses where closing ``` may be missing
    fence_match = re.search(r"```(?:json)?\s*\n?", cleaned)
    if fence_match:
        cleaned = cleaned[fence_match.end():]
        # Remove closing fence if present
        close_idx = cleaned.rfind("```")
        if close_idx != -1:
            cleaned = cleaned[:close_idx]
    cleaned = cleaned.strip()

    # Try parsing as-is first
    raw_steps = None
    try:
        raw_steps = json.loads(cleaned)
    except json.JSONDecodeError:
        # If truncated, try to recover by closing open brackets
        logger.warning("Initial JSON parse failed, attempting recovery", text_len=len(cleaned))
        recovered = _recover_truncated_json(cleaned)
        if recovered:
            try:
                raw_steps = json.loads(recovered)
            except json.JSONDecodeError:
                pass

    if raw_steps is None:
        logger.error("Failed to parse script JSON after recovery", text=text[:500])
        return []

    steps: list[ScriptStep] = []
    for i, raw in enumerate(raw_steps, 1):
        action_data = raw.get("action", {})
        target_data = raw.get("target", {})
        narration_data = raw.get("narration", {})

        # Sanitize None values from LLM output
        if isinstance(target_data, dict):
            target_data = {k: v for k, v in target_data.items() if v is not None}
        if isinstance(action_data, dict):
            action_data = {k: v for k, v in action_data.items() if v is not None}
        if isinstance(narration_data, dict):
            narration_data = {k: v for k, v in narration_data.items() if v is not None}

        try:
            steps.append(ScriptStep(
                step_number=i,
                action=AutomationAction(**action_data) if isinstance(action_data, dict) else AutomationAction(type="CLICK"),
                target=ElementTarget(**target_data) if isinstance(target_data, dict) else ElementTarget(),
                narration=NarrationSegment(**narration_data) if isinstance(narration_data, dict) else NarrationSegment(),
                timing=StepTiming(),
                is_critical=raw.get("isCritical", True),
            ))
        except Exception as e:
            logger.warning("Skipping malformed step", step_index=i, error=str(e))
            continue

    return steps

def _recover_truncated_json(text: str) -> str | None:
    """Attempt to recover a truncated JSON array by closing open brackets.

    When the LLM hits maxTokens, the JSON may be cut off mid-object.
    We find the last complete object in the array and close it properly.
    """
    # Find the last complete object boundary ("},")
    last_complete = text.rfind("},")
    if last_complete == -1:
        # Try single complete object
        last_complete = text.rfind("}")
        if last_complete == -1:
            return None
        return text[: last_complete + 1] + "]"

    # Trim to last complete object and close the array
    trimmed = text[: last_complete + 1]  # include the "}"
    return trimmed + "\n]"

