"""Tests for element extractor."""

from src.element_extractor import extract_elements


def test_extract_buttons(sample_html):
    elements = extract_elements(sample_html)
    buttons = [e for e in elements if e.type.value == "BUTTON"]
    assert len(buttons) >= 1


def test_extract_inputs(sample_html):
    elements = extract_elements(sample_html)
    inputs = [e for e in elements if e.type.value == "INPUT"]
    assert len(inputs) >= 2


def test_extract_links(sample_html):
    elements = extract_elements(sample_html)
    links = [e for e in elements if e.type.value == "LINK"]
    assert len(links) >= 2


def test_extract_empty_html():
    elements = extract_elements("<html><body></body></html>")
    assert elements == []
