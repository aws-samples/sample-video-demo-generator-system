"""Narration importance assignment (HIGH/MEDIUM/LOW/SKIP)."""

from .models import ActionType, NarrationImportance, ScriptStep

# Action type to default narration importance mapping
_IMPORTANCE_MAP: dict[ActionType, NarrationImportance] = {
    ActionType.NAVIGATE: NarrationImportance.HIGH,
    ActionType.CLICK: NarrationImportance.HIGH,
    ActionType.TYPE: NarrationImportance.MEDIUM,
    ActionType.SELECT: NarrationImportance.MEDIUM,
    ActionType.SCROLL: NarrationImportance.LOW,
    ActionType.WAIT: NarrationImportance.SKIP,
    ActionType.HOVER: NarrationImportance.LOW,
    ActionType.DRAG: NarrationImportance.MEDIUM,
    ActionType.SCREENSHOT: NarrationImportance.SKIP,
}


def assign_narration_importance(steps: list[ScriptStep]) -> list[ScriptStep]:
    """Assign narration importance and timing to steps that don't have it."""
    for step in steps:
        if not step.narration.text:
            continue

        # Use AI-assigned importance if already set, otherwise use defaults
        if step.narration.importance == NarrationImportance.MEDIUM:
            default = _IMPORTANCE_MAP.get(step.action.type, NarrationImportance.MEDIUM)
            step.narration.importance = default

        # Set timing based on importance
        if step.narration.importance == NarrationImportance.HIGH:
            step.narration.pause_before = 500
            step.narration.pause_after = 300
        elif step.narration.importance == NarrationImportance.MEDIUM:
            step.narration.pause_before = 200
            step.narration.pause_after = 100
        else:
            step.narration.pause_before = 0
            step.narration.pause_after = 0

    return steps
