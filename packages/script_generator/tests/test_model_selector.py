"""Tests for complexity-based model selection."""

from src.model_selector import assess_complexity, get_model_id
from src.models import ComplexityLevel


def test_simple_selects_sonnet():
    level = assess_complexity(step_estimate=3, feasibility_score=90, has_auth=False, is_multi_page=False)
    assert level == ComplexityLevel.SIMPLE
    model = get_model_id(level)
    assert "sonnet" in model.lower()


def test_complex_selects_opus():
    level = assess_complexity(step_estimate=35, feasibility_score=40, has_auth=True, is_multi_page=True)
    assert level == ComplexityLevel.COMPLEX
    model = get_model_id(level)
    assert "opus" in model.lower()


def test_all_models_use_us_prefix():
    for level in ComplexityLevel:
        model = get_model_id(level)
        assert model.startswith("us."), f"Model {model} missing us. prefix"
