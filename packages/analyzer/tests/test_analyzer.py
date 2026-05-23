"""Tests for main analyzer orchestration."""

from unittest.mock import patch

from src.models import FeasibilityScore, WebsiteAnalysis


@patch("src.analyzer.cache")
def test_analyze_website_cached(mock_cache):
    mock_cache.get.return_value = WebsiteAnalysis(
        analysis_id="a1", url="https://example.com", title="Test",
        elements=[], frameworks=[], total_elements=10, dom_depth=3,
        feasibility=FeasibilityScore(
            overall=90, element_accessibility=90, navigation_clarity=90,
            dynamic_content=90, auth_complexity=90, challenges=[], recommendations=[],
        ),
    )

    from src.analyzer import analyze_website

    result = analyze_website("https://example.com", "req-1")
    assert result.feasibility.overall == 90
    assert result.cached is True


@patch("src.analyzer._fetch_page_with_browser")
@patch("src.analyzer.cache")
def test_analyze_website_fresh(mock_cache, mock_fetch):
    mock_cache.get.return_value = None
    mock_fetch.return_value = "<html><body><button id='btn'>Click</button></body></html>"

    from src.analyzer import analyze_website

    result = analyze_website("https://example.com", "req-2")
    assert result.url == "https://example.com"
    mock_cache.put.assert_called_once()
