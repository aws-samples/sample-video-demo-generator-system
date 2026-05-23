"""Tests for enhancement engine."""

from src.enhancement_engine import EnhancementEngine


def test_engine_default_config():
    engine = EnhancementEngine()
    assert engine.cursor_highlight is True
    assert engine.click_animation is True
    assert engine.smooth_scrolling is True


def test_engine_disabled_cursor():
    engine = EnhancementEngine({"cursorHighlight": False})
    css = engine.get_cursor_highlight_css()
    assert css == ""


def test_engine_enabled_cursor():
    engine = EnhancementEngine({"cursorHighlight": True})
    css = engine.get_cursor_highlight_css()
    assert "demo-cursor-highlight" in css


def test_engine_disabled_click_animation():
    engine = EnhancementEngine({"clickAnimation": False})
    css = engine.get_click_animation_css()
    assert css == ""


def test_engine_enabled_click_animation():
    engine = EnhancementEngine({"clickAnimation": True})
    css = engine.get_click_animation_css()
    assert "demo-click-ripple" in css
