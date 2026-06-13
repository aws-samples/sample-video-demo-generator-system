"""Video recording using Playwright screenshots + PyAV encoding.

Captures frames via Playwright ``page.screenshot()`` called explicitly
after each automation step, plus a background periodic capture task.
CDP screencast is attempted as a supplemental source but is unreliable
over remote AgentCore Browser connections.

Frames are encoded into an MP4 (H.264) video via PyAV.  H.264 software
encoding (libx264 ``ultrafast`` preset) is 3-5× faster than VP8 on ARM64
Fargate, and multi-threaded encoding + parallel JPEG decoding keep total
encode time under 15 s for ~850 frames at 1920×1080.

PyAV ships with bundled FFmpeg libraries — no system ffmpeg required.

After recording stops the MP4 file is uploaded to S3 for CloudFront
delivery.
"""

import asyncio
import base64
import io
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from aws_lambda_powertools import Logger

from .config import get_bucket_name

logger = Logger()
s3 = boto3.client("s3")

# Target ~2 FPS for periodic background capture
_PERIODIC_INTERVAL = 0.5

# Number of worker threads for parallel JPEG→RGB decoding
_DECODE_WORKERS = 4


class VideoRecorder:
    """Records browser activity via screenshots + optional CDP screencast."""

    def __init__(self, browser) -> None:
        self._browser = browser
        self._recording = False
        self._start_time: float = 0
        self._frames: list[bytes] = []          # JPEG bytes
        self._frame_timestamps: list[float] = []
        self._video_path: str = ""
        self._width: int = 1920
        self._height: int = 1080
        self._cdp_session = None
        self._periodic_task: asyncio.Task | None = None
        # Step-to-frame mapping: step_number → index of first frame for that step
        self._step_first_frame: dict[int, int] = {}
        # Populated after encoding: step_number → start time in video (ms)
        self._step_video_timing: dict[int, int] = {}
        # Populated after encoding: total video duration in ms
        self._video_duration_ms: int = 0

    async def start(self) -> None:
        """Start recording — periodic screenshots + optional CDP screencast."""
        self._recording = True
        self._start_time = time.time()
        self._frames = []
        self._frame_timestamps = []

        self._width = self._browser.viewport_width
        self._height = self._browser.viewport_height

        # Try CDP screencast as supplemental frame source
        await self._try_start_screencast()

        # Start periodic screenshot capture in background
        self._periodic_task = asyncio.create_task(self._periodic_capture())

        logger.info(
            "Video recording started",
            width=self._width,
            height=self._height,
        )

    async def _try_start_screencast(self) -> None:
        """Attempt CDP screencast — best-effort, not critical."""
        try:
            page = self._browser.page
            cdp = await page.context.new_cdp_session(page)
            self._cdp_session = cdp
            cdp.on("Page.screencastFrame", self._on_screencast_frame)
            await cdp.send("Page.startScreencast", {
                "format": "jpeg",
                "quality": 70,
                "maxWidth": self._width,
                "maxHeight": self._height,
                "everyNthFrame": 1,
            })
            logger.info("CDP screencast started (supplemental)")
        except Exception as e:
            logger.debug("CDP screencast unavailable", error=str(e))
            self._cdp_session = None

    def _on_screencast_frame(self, params: dict) -> None:
        """Handle incoming CDP screencast frame."""
        if not self._recording:
            return
        try:
            data = base64.b64decode(params.get("data", ""))
            if data:
                self._frames.append(data)
                self._frame_timestamps.append(time.time())
            session_id = params.get("sessionId", 0)
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._ack_frame(session_id))
            except RuntimeError:
                pass
        except Exception as exc:
            # Bad CDP frame — log at debug and continue receiving the next.
            logger.debug("CDP frame decode failed", error=str(exc)[:120])

    async def _ack_frame(self, session_id: int) -> None:
        """Acknowledge a CDP screencast frame."""
        try:
            if self._cdp_session:
                await self._cdp_session.send(
                    "Page.screencastFrameAck", {"sessionId": session_id}
                )
        except Exception as exc:
            logger.debug("CDP ack failed", error=str(exc)[:120])

    async def _periodic_capture(self) -> None:
        """Background task: take a screenshot every ~0.5s."""
        while self._recording:
            try:
                await self._take_screenshot()
            except Exception as exc:
                logger.debug("Periodic screenshot failed", error=str(exc)[:120])
            await asyncio.sleep(_PERIODIC_INTERVAL)

    async def _take_screenshot(self) -> None:
        """Capture a single screenshot frame via Playwright."""
        if not self._recording:
            return
        try:
            png_data = await self._browser.page.screenshot(
                type="jpeg", quality=80, full_page=False
            )
            if png_data:
                self._frames.append(png_data)
                self._frame_timestamps.append(time.time())
        except Exception as e:
            logger.debug("Screenshot capture failed", error=str(e))

    async def capture_frame(self) -> None:
        """Explicitly capture a frame (called after each step)."""
        await self._take_screenshot()

    def mark_step_start(self, step_number: int) -> None:
        """Record that a new step is starting at the current frame index.

        Called by the executor before each step's action so we know which
        frame in the video corresponds to the start of each step.
        """
        if step_number not in self._step_first_frame:
            self._step_first_frame[step_number] = len(self._frames)

    def get_step_video_timing(self) -> dict[int, int]:
        """Return step_number → start time in the encoded video (ms).

        Only valid after stop() has been called (encoding populates this).
        """
        return dict(self._step_video_timing)

    def get_video_duration_ms(self) -> int:
        """Return total duration of the encoded video in ms.

        Only valid after stop() has been called.
        """
        return self._video_duration_ms

    async def stop(self) -> float:
        """Stop recording and encode frames into WebM video."""
        self._recording = False
        duration = time.time() - self._start_time

        # Cancel periodic capture
        if self._periodic_task and not self._periodic_task.done():
            self._periodic_task.cancel()
            try:
                await self._periodic_task
            except asyncio.CancelledError:
                pass

        # Stop CDP screencast
        if self._cdp_session:
            try:
                await self._cdp_session.send("Page.stopScreencast")
                await self._cdp_session.detach()
            except Exception as exc:
                logger.debug("CDP screencast stop failed", error=str(exc)[:120])

        frame_count = len(self._frames)
        logger.info(
            "Recording stopped",
            frames_captured=frame_count,
            duration=f"{duration:.1f}s",
        )

        if frame_count == 0:
            logger.warning("No frames captured — video will be empty")
            return duration

        self._video_path = self._encode_video()
        return duration

    def _encode_video(self) -> str:
        """Encode captured JPEG frames into an MP4 (H.264) video using PyAV.

        Uses real capture timestamps for frame presentation times so the
        video timeline matches wall-clock execution — even after frame
        deduplication.  This is critical for narration sync: the narration
        handler uses ``step_video_timing`` (derived here) to align audio
        segments with the correct moments in the video.

        Performance optimisations:
        1. H.264 (libx264) ``ultrafast`` preset — 3-5× faster than VP8
        2. Multi-threaded encoder (``thread_count=0`` = use all cores)
        3. Parallel JPEG→RGB decoding via ThreadPoolExecutor
        """
        import av
        from PIL import Image

        if not self._frames:
            return ""

        output_path = os.path.join(
            tempfile.mkdtemp(prefix="avdg_video_"), "recording.mp4"
        )

        # Use a fixed output FPS for the video container.  Individual
        # frames get PTS values derived from their real timestamps, so
        # the actual display duration of each frame varies.
        fps = 30

        logger.info(
            "Encoding video (H.264 ultrafast, timestamp-aware)",
            frames=len(self._frames),
            fps=fps,
            output=output_path,
        )

        # --- Phase 1: Decode all JPEGs → RGB in parallel ---
        t0 = time.time()

        def _decode_jpeg(jpeg_data: bytes) -> "Image.Image | None":
            try:
                img = Image.open(io.BytesIO(jpeg_data))
                if img.size != (self._width, self._height):
                    img = img.resize((self._width, self._height), Image.LANCZOS)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                return img
            except Exception as exc:
                # Bad JPEG — drop the frame; encoding will skip Nones.
                logger.debug("JPEG decode failed", error=str(exc)[:120])
                return None

        with ThreadPoolExecutor(max_workers=_DECODE_WORKERS) as pool:
            decoded: list["Image.Image | None"] = list(pool.map(_decode_jpeg, self._frames))

        decode_time = time.time() - t0
        valid_count = sum(1 for d in decoded if d is not None)
        logger.info("JPEG decode complete", decode_secs=round(decode_time, 2), valid_frames=valid_count)

        # --- Phase 1b: Deduplicate consecutive identical frames ---
        # Keep track of the *original* index for each surviving frame so
        # we can look up its real capture timestamp.
        _THUMB_SIZE = (64, 64)
        deduped: list[tuple["Image.Image", int]] = []  # (image, original_index)
        prev_hash: bytes = b""
        for orig_idx, img in enumerate(decoded):
            if img is None:
                continue
            thumb = img.resize(_THUMB_SIZE, Image.NEAREST).tobytes()
            if thumb != prev_hash or not deduped:
                deduped.append((img, orig_idx))
            prev_hash = thumb

        logger.info("Frame dedup complete", before=valid_count, after=len(deduped))

        # --- Phase 1c: Build step → video time mapping ---
        # For each step, find the timestamp of its first frame in the
        # deduped set, then convert to milliseconds relative to recording
        # start.  This gives the narration handler the exact moment each
        # step appears in the encoded video.
        deduped_orig_indices = {orig_idx for _, orig_idx in deduped}
        for step_num, first_frame_idx in self._step_first_frame.items():
            # Find the nearest deduped frame at or after the step's first frame
            video_ts_ms = self._find_video_time_for_frame(
                first_frame_idx, deduped, fps,
            )
            self._step_video_timing[step_num] = video_ts_ms

        # --- Phase 2: Encode with timestamp-aware PTS ---
        t1 = time.time()

        container = av.open(output_path, mode="w")
        stream = container.add_stream("libx264", rate=fps)
        stream.width = self._width
        stream.height = self._height
        stream.pix_fmt = "yuv420p"
        stream.thread_count = 0
        stream.options = {
            "preset": "ultrafast",
            "tune": "stillimage",
            "crf": "28",
        }

        last_pts = -1
        for img, orig_idx in deduped:
            # Compute PTS from the real capture timestamp, in 1/fps ticks.
            # Force strict monotonic increase: PyAV / libavformat rejects
            # equal or out-of-order PTS values with EINVAL during mux,
            # which can happen here when two consecutive deduped frames
            # are captured <1/fps apart and round to the same tick.
            elapsed_s = self._frame_timestamps[orig_idx] - self._start_time
            pts_value = max(int(elapsed_s * fps), last_pts + 1)
            last_pts = pts_value

            frame = av.VideoFrame.from_image(img)
            frame.pts = pts_value
            for packet in stream.encode(frame):
                container.mux(packet)

        # Flush encoder
        for packet in stream.encode():
            container.mux(packet)
        container.close()

        # Compute actual video duration from the last frame's timestamp
        if deduped:
            last_orig_idx = deduped[-1][1]
            last_elapsed = self._frame_timestamps[last_orig_idx] - self._start_time
            # Add one frame duration so the last frame is visible
            self._video_duration_ms = int((last_elapsed + 1.0 / fps) * 1000)
        else:
            self._video_duration_ms = 0

        encode_time = time.time() - t1
        file_size = Path(output_path).stat().st_size
        logger.info(
            "Video encoded",
            path=output_path,
            size_mb=round(file_size / 1024 / 1024, 2),
            original_frames=valid_count,
            deduped_frames=len(deduped),
            fps=fps,
            video_duration_ms=self._video_duration_ms,
            step_timing_entries=len(self._step_video_timing),
            decode_secs=round(decode_time, 2),
            encode_secs=round(encode_time, 2),
            total_secs=round(decode_time + encode_time, 2),
        )
        return output_path

    def _find_video_time_for_frame(
        self,
        target_frame_idx: int,
        deduped: list[tuple["object", int]],
        fps: int,
    ) -> int:
        """Find the video time (ms) for a given original frame index.

        Searches the deduped frame list for the nearest frame at or after
        ``target_frame_idx`` and returns its timestamp-derived video time.
        """
        for _, orig_idx in deduped:
            if orig_idx >= target_frame_idx:
                elapsed_s = self._frame_timestamps[orig_idx] - self._start_time
                return int(elapsed_s * 1000)

        # If no frame found at or after target, use the last frame's time
        if deduped:
            last_orig_idx = deduped[-1][1]
            elapsed_s = self._frame_timestamps[last_orig_idx] - self._start_time
            return int(elapsed_s * 1000)

        return 0

    def upload_video(self, request_id: str) -> str:
        """Upload the encoded WebM video to S3."""
        bucket = get_bucket_name("videos")
        if not bucket:
            logger.error("Videos bucket not configured")
            return ""

        if not self._video_path or not Path(self._video_path).exists():
            logger.error("No video file to upload")
            return ""

        file_size = Path(self._video_path).stat().st_size
        if file_size == 0:
            logger.error("Video file is empty")
            return ""

        s3_key = f"videos/{request_id}.mp4"
        logger.info("Uploading video to S3", bucket=bucket, key=s3_key, size=file_size)

        s3.upload_file(
            self._video_path, bucket, s3_key,
            ExtraArgs={"ContentType": "video/mp4"},
        )
        self._cleanup()

        logger.info("Video uploaded", s3_key=s3_key, size_mb=round(file_size / 1024 / 1024, 2))
        return s3_key

    def upload_metadata(self, request_id: str, session_id: str) -> str:
        """Upload the video and metadata to S3. Returns the video S3 key."""
        video_key = self.upload_video(request_id)

        bucket = get_bucket_name("videos")
        if bucket:
            import json
            meta_key = f"recordings/{request_id}/metadata.json"
            metadata = {
                "requestId": request_id,
                "sessionId": session_id,
                "recordingType": "screenshot_h264",
                "videoS3Key": video_key,
                "framesRecorded": len(self._frames),
                "durationSeconds": round(time.time() - self._start_time, 2),
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            s3.put_object(
                Bucket=bucket, Key=meta_key,
                Body=json.dumps(metadata),
                ContentType="application/json",
            )
        return video_key

    def _cleanup(self) -> None:
        """Remove temporary video files."""
        try:
            if self._video_path:
                parent = Path(self._video_path).parent
                if parent.exists():
                    import shutil
                    shutil.rmtree(str(parent), ignore_errors=True)
        except OSError as exc:
            logger.debug("Video temp cleanup failed", error=str(exc)[:120])
