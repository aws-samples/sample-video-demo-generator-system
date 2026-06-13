"""Complexity-based Bedrock model selection (Claude 4.6 family)."""

from aws_lambda_powertools import Logger

from .models import ComplexityLevel

logger = Logger()

# Claude 4.6 models — geo cross-region inference profile IDs (us.)
# Opus 4.6: flagship model, best for agentic tasks and complex reasoning
# Sonnet 4.6: best coding model, strong agent planning with 1M context
_MODEL_MAP: dict[ComplexityLevel, str] = {
    ComplexityLevel.SIMPLE: "us.anthropic.claude-sonnet-4-6",
    ComplexityLevel.MODERATE: "us.anthropic.claude-sonnet-4-6",
    ComplexityLevel.COMPLEX: "us.anthropic.claude-opus-4-6-v1",
}


def assess_complexity(
    step_estimate: int,
    feasibility_score: float,
    has_auth: bool,
    is_multi_page: bool,
) -> ComplexityLevel:
    """Assess demo complexity based on multiple factors."""
    if step_estimate < 10 and feasibility_score > 80 and not has_auth:
        return ComplexityLevel.SIMPLE
    if step_estimate > 30 or feasibility_score < 50 or (has_auth and is_multi_page):
        return ComplexityLevel.COMPLEX
    return ComplexityLevel.MODERATE


def get_model_id(complexity: ComplexityLevel) -> str:
    """Get the Bedrock model ID for the given complexity level."""
    model_id = _MODEL_MAP[complexity]
    logger.info("Model selected", complexity=complexity, model_id=model_id)
    return model_id
