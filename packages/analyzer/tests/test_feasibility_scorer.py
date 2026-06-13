"""Tests for feasibility scorer."""

from src.feasibility_scorer import calculate_feasibility
from src.models import ElementType, InteractiveElement


def test_high_feasibility():
    elements = [
        InteractiveElement(
            element_id="e1", type=ElementType.BUTTON, selector="#btn1",
            alternate_selectors=[], text="Click", aria_label="Click me",
            is_visible=True, is_enabled=True,
        ),
        InteractiveElement(
            element_id="e2", type=ElementType.INPUT, selector="#input1",
            alternate_selectors=[], text="", aria_label="Username",
            is_visible=True, is_enabled=True,
        ),
    ]
    dom_info = {
        "sections": [{"tag": "nav"}],
        "headings": [{"level": 1, "text": "H1"}, {"level": 2, "text": "H2"}, {"level": 3, "text": "H3"}],
        "forms": [],
        "depth": 5,
    }
    score = calculate_feasibility(elements, dom_info, [])
    assert 60 <= score.overall <= 100


def test_low_feasibility_empty():
    score = calculate_feasibility([], {"sections": [], "headings": [], "forms": [], "depth": 30}, [])
    assert score.overall < 80


def test_score_bounds():
    score = calculate_feasibility([], {}, [])
    assert 0 <= score.overall <= 100
