"""Tests for prompt builder."""

from src.prompt_builder import build_prompt


def test_build_prompt_includes_description(sample_analysis):
    messages = build_prompt("Show login flow", sample_analysis)
    content = str(messages)
    assert "login" in content.lower()


def test_build_prompt_includes_elements(sample_analysis):
    messages = build_prompt("Demo", sample_analysis)
    assert isinstance(messages, list)
    assert len(messages) >= 1  # at least user message


def test_build_prompt_with_feedback(sample_analysis):
    messages = build_prompt("Demo", sample_analysis, feedback="Add more detail on step 3")
    content = str(messages)
    assert "step 3" in content.lower()
