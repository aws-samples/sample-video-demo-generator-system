"""Tests for post processor."""

import os
import tempfile
from unittest.mock import patch, MagicMock

from src.post_processor import PostProcessor


@patch("src.post_processor.s3")
@patch("src.post_processor.get_bucket_name")
def test_merge_audio_video(mock_bucket, mock_s3):
    """Merge with audio keys downloads files, muxes, and uploads result."""
    mock_bucket.side_effect = lambda name: "test-videos" if name == "videos" else "test-narration"

    # Create real temp files so download_file and the merge logic can work
    work_files = {}

    def fake_download(bucket, key, local_path):
        # Write fake content so the file exists
        with open(local_path, "wb") as f:
            f.write(b"\xff\xfb\x90\x00" + b"\x00" * 100)

    mock_s3.download_file = MagicMock(side_effect=fake_download)

    # Patch _mux_audio_video to avoid needing real ffmpeg
    with patch.object(PostProcessor, "_mux_audio_video") as mock_mux:
        def fake_mux(video_path, audio_path, output_path):
            with open(output_path, "wb") as f:
                f.write(b"fake muxed video")

        mock_mux.side_effect = fake_mux

        pp = PostProcessor()
        result = pp.merge_audio_video("req-1", "video.mp4", ["audio1.mp3", "audio2.mp3"])
        assert result != ""
        mock_s3.upload_file.assert_called_once()


@patch("src.post_processor.s3")
@patch("src.post_processor.get_bucket_name")
def test_merge_returns_output_key(mock_bucket, mock_s3):
    """Empty audio_keys triggers early return of the original video key."""
    mock_bucket.side_effect = lambda name: "test-videos" if name == "videos" else ""

    pp = PostProcessor()
    result = pp.merge_audio_video("req-1", "video.mp4", [])
    # With no audio keys, the method returns the original video_s3_key unchanged
    assert result == "video.mp4"
