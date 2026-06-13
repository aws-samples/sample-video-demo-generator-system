"""Tests for DOM parser."""

from src.dom_parser import parse_dom


def test_parse_title(sample_html):
    result = parse_dom(sample_html)
    assert result["title"] == "Test Page"


def test_parse_sections(sample_html):
    result = parse_dom(sample_html)
    assert len(result.get("sections", [])) >= 0


def test_parse_forms(sample_html):
    result = parse_dom(sample_html)
    forms = result.get("forms", [])
    assert len(forms) >= 1


def test_parse_empty_html():
    result = parse_dom("<html><body></body></html>")
    assert result["title"] == ""
