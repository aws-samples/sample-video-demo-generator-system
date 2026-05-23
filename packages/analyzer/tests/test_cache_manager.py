"""Tests for cache manager."""

from unittest.mock import MagicMock, patch

from src.cache_manager import CacheManager
from src.models import FeasibilityScore, WebsiteAnalysis


@patch("src.cache_manager.s3")
@patch("src.cache_manager.dynamodb")
def test_cache_miss(mock_ddb, mock_s3):
    mock_table = MagicMock()
    mock_table.get_item.return_value = {}
    mock_ddb.Table.return_value = mock_table

    mgr = CacheManager()
    result = mgr.get("https://example.com")
    assert result is None


@patch("src.cache_manager.s3")
@patch("src.cache_manager.dynamodb")
def test_cache_put(mock_ddb, mock_s3):
    mock_table = MagicMock()
    mock_ddb.Table.return_value = mock_table

    analysis = WebsiteAnalysis(
        analysis_id="a1", url="https://example.com", title="Test",
        elements=[], frameworks=[], total_elements=5, dom_depth=3,
        feasibility=FeasibilityScore(
            overall=85, element_accessibility=80, navigation_clarity=90,
            dynamic_content=80, auth_complexity=90, challenges=[], recommendations=[],
        ),
    )

    mgr = CacheManager()
    mgr.put("https://example.com", analysis)
    mock_s3.put_object.assert_called_once()
    mock_table.put_item.assert_called_once()
