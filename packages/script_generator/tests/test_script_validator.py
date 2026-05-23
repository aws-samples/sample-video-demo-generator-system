"""Tests for script validator."""

from src.models import AutomationAction, ElementTarget, NarrationSegment, ScriptStep
from src.script_validator import validate_script


def _step(num: int, action_type: str, selector: str = "", value: str | None = None) -> ScriptStep:
    return ScriptStep(
        step_number=num,
        action=AutomationAction(type=action_type, value=value),
        target=ElementTarget(selector=selector, alternate_selectors=[], description=""),
        narration=NarrationSegment(),
        is_critical=False,
    )


def test_valid_script():
    steps = [
        _step(1, "NAVIGATE", value="https://example.com"),
        _step(2, "CLICK", selector="#btn"),
    ]
    result = validate_script(steps, {"elements": [{"selector": "#btn"}]})
    assert result.valid is True
    assert len(result.errors) == 0


def test_empty_steps():
    result = validate_script([], {})
    assert result.valid is False
    assert len(result.errors) > 0
