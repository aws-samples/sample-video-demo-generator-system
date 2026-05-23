"""Script validation — selectors, URLs, sequence logic."""

from aws_lambda_powertools import Logger

from .models import ScriptStep

logger = Logger()


class ValidationResult:
    def __init__(self) -> None:
        self.valid = True
        self.warnings: list[str] = []
        self.errors: list[str] = []


def validate_script(steps: list[ScriptStep], analysis: dict) -> ValidationResult:
    """Validate a generated script against the website analysis."""
    result = ValidationResult()

    if not steps:
        result.valid = False
        result.errors.append("Script has no steps")
        return result

    known_selectors = {
        el.get("selector", "") for el in analysis.get("elements", [])
    }

    for step in steps:
        # Check selector exists in analysis
        if (
            step.target.selector
            and step.target.selector not in known_selectors
            and not step.target.alternate_selectors
        ):
            result.warnings.append(
                f"Step {step.step_number}: selector '{step.target.selector}' not found in analysis"
            )

        # Validate NAVIGATE actions have URLs
        if step.action.type == "NAVIGATE" and not step.action.value:
            result.errors.append(f"Step {step.step_number}: NAVIGATE action missing URL")
            result.valid = False

        # Validate TYPE actions have values
        if step.action.type == "TYPE" and not step.action.value:
            result.warnings.append(f"Step {step.step_number}: TYPE action has no value")

    # Check for logical sequence
    if steps[0].action.type != "NAVIGATE":
        result.warnings.append("First step should be a NAVIGATE action")

    logger.info(
        "Validation complete",
        valid=result.valid,
        warnings=len(result.warnings),
        errors=len(result.errors),
    )
    return result
