"""Tests for script executor — AgentCore Browser orchestration."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch


@patch("src.executor.ProgressReporter")
@patch("src.executor.BrowserManager")
def test_executor_init(mock_browser_cls, mock_reporter_cls):
    from src.executor import ScriptExecutor

    executor = ScriptExecutor("req-1", {"video_quality": "1080p"})
    assert executor._request_id == "req-1"


@patch("src.executor.ProgressReporter")
@patch("src.executor.BrowserManager")
def test_executor_execute_empty_steps(mock_browser_cls, mock_reporter_cls):
    from src.executor import ScriptExecutor

    mock_browser = MagicMock()
    mock_browser.start_session = AsyncMock(return_value="session-123")
    mock_browser.close = AsyncMock()
    mock_browser_cls.return_value = mock_browser

    executor = ScriptExecutor("req-1", {})
    # Patch internal recorder to avoid real S3 calls
    executor._recorder = MagicMock()
    executor._recorder.start = AsyncMock()
    executor._recorder.stop = AsyncMock(return_value=0.1)
    executor._recorder.capture_frame = AsyncMock()
    executor._recorder.upload_metadata = MagicMock(return_value="recordings/req-1/metadata.json")
    executor._recorder.get_step_video_timing = MagicMock(return_value={})
    executor._recorder.get_video_duration_ms = MagicMock(return_value=0)
    executor._recorder.mark_step_start = MagicMock()

    result = asyncio.run(executor.execute([], None))
    assert result.total_steps == 0
    assert result.completed_steps == 0
    assert result.success is True
    assert result.step_video_timing == {}
    mock_browser.close.assert_awaited_once()


@patch("src.executor.ProgressReporter")
@patch("src.executor.BrowserManager")
def test_executor_execute_single_step(mock_browser_cls, mock_reporter_cls):
    from src.executor import ScriptExecutor

    mock_browser = MagicMock()
    mock_browser.start_session = AsyncMock(return_value="session-456")
    mock_browser.close = AsyncMock()
    mock_browser_cls.return_value = mock_browser

    executor = ScriptExecutor("req-1", {})
    executor._recorder = MagicMock()
    executor._recorder.start = AsyncMock()
    executor._recorder.stop = AsyncMock(return_value=1.0)
    executor._recorder.capture_frame = AsyncMock()
    executor._recorder.upload_metadata = MagicMock(return_value="recordings/req-1/metadata.json")
    executor._recorder.get_step_video_timing = MagicMock(return_value={1: 0})
    executor._recorder.get_video_duration_ms = MagicMock(return_value=1000)
    executor._recorder.mark_step_start = MagicMock()
    executor._performer = MagicMock()
    executor._performer.perform = AsyncMock()

    steps = [{"step_number": 1, "action": {"type": "CLICK"}, "target": {"selector": "#btn"}, "is_critical": True}]
    result = asyncio.run(executor.execute(steps, None))
    assert result.total_steps == 1
    assert result.completed_steps == 1
    assert result.success is True
    assert result.step_video_timing == {1: 0}


@patch("src.executor.ProgressReporter")
@patch("src.executor.BrowserManager")
def test_executor_handles_step_failure(mock_browser_cls, mock_reporter_cls):
    from src.executor import ScriptExecutor

    mock_browser = MagicMock()
    mock_browser.start_session = AsyncMock(return_value="session-789")
    mock_browser.close = AsyncMock()
    mock_browser_cls.return_value = mock_browser

    executor = ScriptExecutor("req-1", {})
    executor._recorder = MagicMock()
    executor._recorder.start = AsyncMock()
    executor._recorder.stop = AsyncMock(return_value=1.0)
    executor._recorder.capture_frame = AsyncMock()
    executor._recorder.upload_metadata = MagicMock(return_value="")
    executor._recorder.get_step_video_timing = MagicMock(return_value={})
    executor._recorder.get_video_duration_ms = MagicMock(return_value=0)
    executor._recorder.mark_step_start = MagicMock()
    executor._performer = MagicMock()
    executor._performer.perform = AsyncMock(side_effect=Exception("element not found"))
    executor._recovery = MagicMock()
    executor._recovery.recover = AsyncMock(return_value=(False, []))

    steps = [{"step_number": 1, "action": {"type": "CLICK"}, "target": {"selector": "#missing"}, "is_critical": True}]
    result = asyncio.run(executor.execute(steps, None))
    assert result.total_steps == 1
    assert result.failed_steps == 1
    assert result.success is False


@patch("src.executor.ProgressReporter")
@patch("src.executor.BrowserManager")
def test_executor_with_auth(mock_browser_cls, mock_reporter_cls):
    from src.executor import ScriptExecutor

    mock_browser = MagicMock()
    mock_browser.start_session = AsyncMock(return_value="session-auth")
    mock_browser.close = AsyncMock()
    mock_browser_cls.return_value = mock_browser

    executor = ScriptExecutor("req-1", {})
    executor._recorder = MagicMock()
    executor._recorder.start = AsyncMock()
    executor._recorder.stop = AsyncMock(return_value=0.5)
    executor._recorder.capture_frame = AsyncMock()
    executor._recorder.upload_metadata = MagicMock(return_value="")
    executor._recorder.get_step_video_timing = MagicMock(return_value={1: 0})
    executor._recorder.get_video_duration_ms = MagicMock(return_value=500)
    executor._recorder.mark_step_start = MagicMock()
    executor._performer = MagicMock()
    executor._performer.perform = AsyncMock()

    with patch("src.executor.AuthHandler") as mock_auth_cls:
        mock_auth = MagicMock()
        mock_auth.authenticate = AsyncMock(return_value=True)
        mock_auth_cls.return_value = mock_auth

        steps = [{"step_number": 1, "action": {"type": "CLICK"}, "target": {"selector": "#btn"}}]
        auth_config = {"type": "CREDENTIALS", "credentials": {"secretArn": "arn:test"}}
        result = asyncio.run(executor.execute(steps, auth_config))
        mock_auth.authenticate.assert_awaited_once()
        assert result.success is True
