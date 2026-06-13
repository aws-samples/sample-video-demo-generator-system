"""Tests for video recorder — AgentCore built-in recording metadata."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from src.video_recorder import VideoRecorder


def _make_recorder():
    browser = MagicMock()
    browser.viewport_width = 1920
    browser.viewport_height = 1080

    # Mock page for screenshot and CDP
    mock_page = MagicMock()
    mock_page.screenshot = AsyncMock(return_value=b"fake-jpeg-data")
    mock_context = MagicMock()
    mock_context.new_cdp_session = AsyncMock(side_effect=Exception("no CDP"))
    mock_page.context = mock_context
    type(browser).page = PropertyMock(return_value=mock_page)

    return VideoRecorder(browser), browser


def test_recorder_init():
    recorder, _ = _make_recorder()
    assert recorder._recording is False
    assert len(recorder._frames) == 0


def test_start_recording():
    recorder, _ = _make_recorder()

    async def _start_and_check():
        await recorder.start()
        # start() sets _recording and clears frames
        assert recorder._recording is True
        # Stop immediately to prevent periodic capture from accumulating
        recorder._recording = False
        if recorder._periodic_task:
            recorder._periodic_task.cancel()
            try:
                await recorder._periodic_task
            except asyncio.CancelledError:
                pass

    asyncio.run(_start_and_check())


def test_capture_frame_when_recording():
    recorder, _ = _make_recorder()

    async def _run():
        await recorder.start()
        # Cancel periodic capture so only our explicit capture counts
        if recorder._periodic_task:
            recorder._periodic_task.cancel()
            try:
                await recorder._periodic_task
            except asyncio.CancelledError:
                pass
        initial = len(recorder._frames)
        await recorder.capture_frame()
        return len(recorder._frames) - initial

    new_frames = asyncio.run(_run())
    assert new_frames >= 1


def test_capture_frame_when_not_recording():
    recorder, _ = _make_recorder()
    asyncio.run(recorder.capture_frame())
    assert len(recorder._frames) == 0


def test_stop_returns_duration():
    recorder, _ = _make_recorder()

    async def _start_stop():
        await recorder.start()
        # Cancel periodic capture immediately so no frames accumulate
        recorder._recording = False
        if recorder._periodic_task:
            recorder._periodic_task.cancel()
            try:
                await recorder._periodic_task
            except asyncio.CancelledError:
                pass
        recorder._recording = True
        return await recorder.stop()

    duration = asyncio.run(_start_stop())
    assert isinstance(duration, float)
    assert recorder._recording is False


@patch("src.video_recorder.s3")
@patch("src.video_recorder.get_bucket_name", return_value="test-bucket")
def test_upload_metadata(mock_bucket, mock_s3):
    recorder, _ = _make_recorder()
    # Simulate a recorded video by setting _video_path to a real temp file
    import tempfile, os
    tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    tmp.write(b"fake video content")
    tmp.close()
    recorder._video_path = tmp.name
    recorder._recording = False
    recorder._start_time = 100.0
    recorder._frames = [b"f"] * 5

    key = recorder.upload_metadata("req-1", "session-abc")
    mock_s3.put_object.assert_called_once()
    assert "req-1" in key

    # Cleanup
    try:
        os.unlink(tmp.name)
    except OSError:
        pass


@patch("src.video_recorder.get_bucket_name", return_value="")
def test_upload_metadata_no_bucket(mock_bucket):
    recorder, _ = _make_recorder()
    key = recorder.upload_metadata("req-1", "session-abc")
    assert key == ""
