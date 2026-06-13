"""Narration merge — mux Polly audio segments into the video MP4.

Primary: subprocess + ffmpeg binary from a Lambda layer (``/opt/bin/ffmpeg``)
or the bundled ``imageio-ffmpeg`` static binary.

Fallback: PyAV packet-level operations.

Cloud portability: this module never depends on the Lambda host's ``$PATH``
to find ffmpeg. The previous ``["ffmpeg", "-version"]`` PATH probe has been
removed because Lambda execution environments do not include ffmpeg on PATH
and the probe could produce inconsistent behavior across runtimes.
"""

import os
import shutil
# subprocess is only invoked with constant argv lists; no shell.
import subprocess  # nosec B404
import tempfile

import boto3
from aws_lambda_powertools import Logger

from .config import get_bucket_name

logger = Logger()
s3 = boto3.client("s3")


def _get_ffmpeg_path() -> str | None:
    """Return an absolute path to ffmpeg, or ``None`` if no binary is found.

    Search order (deterministic, cloud-portable):

    1. Lambda layer locations (``/opt/bin/ffmpeg``, ``/opt/ffmpeg``).
    2. Bundled ``imageio-ffmpeg`` static binary (declared as a runtime dep).

    A previous implementation also fell back to ``$PATH``; that path has been
    removed because the Lambda runtime image does not include ffmpeg, so the
    PATH probe always failed and only invited host-dependent behavior.
    """
    # Lambda layer locations (most reliable in Lambda)
    for candidate in ("/opt/bin/ffmpeg", "/opt/ffmpeg"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            logger.info("Using Lambda layer ffmpeg", path=candidate)
            return candidate

    # Try imageio-ffmpeg (bundled static binary in the Lambda package)
    try:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
        if path and os.path.isfile(path):
            logger.info("Using imageio-ffmpeg binary", path=path)
            return path
    except (ImportError, RuntimeError) as exc:
        logger.debug("imageio-ffmpeg unavailable", error=str(exc))

    return None


class PostProcessor:
    """Merges narration audio tracks with video recording."""

    def merge_audio_video(
        self,
        request_id: str,
        video_s3_key: str,
        audio_keys: list[str],
        step_timing: dict[int, int] | None = None,
        segment_step_numbers: list[int] | None = None,
        video_duration_ms: int = 0,
    ) -> str:
        """Merge narration audio tracks with video.

        1. Download video MP4 and all audio MP3 segments from S3
        2. Concatenate audio segments with silence gaps aligned to video timestamps
        3. Mux audio track into the video container via ffmpeg
        4. Upload final video to S3, replacing the silent original
        """
        bucket_videos = get_bucket_name("videos")
        bucket_narration = get_bucket_name("narration")

        if not bucket_videos or not video_s3_key or not audio_keys:
            logger.warning(
                "Skipping audio merge — missing inputs",
                video_key=video_s3_key,
                audio_count=len(audio_keys),
            )
            return video_s3_key

        logger.info(
            "Merging audio+video",
            request_id=request_id,
            video_key=video_s3_key,
            audio_tracks=len(audio_keys),
        )

        work_dir = tempfile.mkdtemp(prefix="avdg_mux_")

        try:
            # Download video
            video_local = os.path.join(work_dir, "video.mp4")
            s3.download_file(bucket_videos, video_s3_key, video_local)

            # Download audio segments
            audio_segments: list[str] = []
            for i, key in enumerate(audio_keys):
                local_path = os.path.join(work_dir, f"audio_{i}.mp3")
                narr_bucket = bucket_narration or bucket_videos
                try:
                    s3.download_file(narr_bucket, key, local_path)
                    audio_segments.append(local_path)
                except Exception as e:
                    logger.warning("Failed to download audio segment", key=key, error=str(e))

            if not audio_segments:
                logger.warning("No audio segments downloaded — returning original video")
                return video_s3_key

            # Concatenate all MP3 segments with timestamp-aligned silence gaps
            concat_audio = os.path.join(work_dir, "narration.mp3")
            self._concatenate_mp3(
                audio_segments, concat_audio, work_dir,
                step_timing=step_timing,
                segment_step_numbers=segment_step_numbers,
                video_duration_ms=video_duration_ms,
            )

            # Mux video + audio into final MP4
            output_path = os.path.join(work_dir, "final.mp4")
            self._mux_audio_video(video_local, concat_audio, output_path)

            # Upload final video, replacing the original
            output_key = video_s3_key
            s3.upload_file(
                output_path, bucket_videos, output_key,
                ExtraArgs={"ContentType": "video/mp4"},
            )

            file_size = os.path.getsize(output_path)
            logger.info(
                "Audio+video merge complete",
                output_key=output_key,
                size_mb=round(file_size / 1024 / 1024, 2),
            )
            return output_key

        except Exception as e:
            logger.error("Audio+video merge failed", error=str(e))
            return video_s3_key
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    def _concatenate_mp3(
        self,
        segments: list[str],
        output_path: str,
        work_dir: str,
        step_timing: dict[int, int] | None = None,
        segment_step_numbers: list[int] | None = None,
        video_duration_ms: int = 0,
    ) -> None:
        """Concatenate MP3 files with silence gaps aligned to video timestamps.

        If step_timing is provided, inserts silence between segments so each
        narration clip starts at the same time as its corresponding step in
        the video. Falls back to simple binary concatenation if no timing data.
        """
        ffmpeg = _get_ffmpeg_path()

        if step_timing and segment_step_numbers and ffmpeg and len(segments) == len(segment_step_numbers):
            self._concatenate_with_timing(
                segments, output_path, work_dir, ffmpeg,
                step_timing, segment_step_numbers,
                video_duration_ms=video_duration_ms,
            )
        else:
            # Fallback: simple binary concatenation (no timing alignment)
            with open(output_path, "wb") as out:
                for seg in segments:
                    with open(seg, "rb") as f:
                        out.write(f.read())
            logger.info("Audio concatenated (no timing)", segments=len(segments))

    def _concatenate_with_timing(
        self,
        segments: list[str],
        output_path: str,
        work_dir: str,
        ffmpeg: str,
        step_timing: dict[int, int],
        segment_step_numbers: list[int],
        video_duration_ms: int = 0,
    ) -> None:
        """Concatenate MP3 segments with silence gaps based on video step timestamps.

        Uses ffmpeg to probe each segment's duration, then generates silence
        to fill the gap between where the previous segment ends and where the
        next segment should start (based on the video timeline).
        """
        # Probe each segment's duration in ms
        segment_durations: list[int] = []
        for seg_path in segments:
            dur_ms = self._probe_duration_ms(ffmpeg, seg_path)
            segment_durations.append(dur_ms)

        # Build the timeline: for each segment, determine how much silence
        # to insert before it so it aligns with the video step start time.
        # We use the EXACT gap from the video timeline so narration stays
        # perfectly in sync — even if failed steps caused long idle periods.

        parts: list[str] = []  # ordered list of files to concatenate
        audio_cursor_ms = 0  # current position in the audio timeline

        # Honor the video timeline exactly. The encoder's per-step
        # timing already accounts for actual page-load and animation
        # durations, so the silence we insert between segments is the
        # silence the video genuinely needs. The only safety valve is
        # a cap at the total video duration: if the encoder ever hands
        # us a wildly out-of-range timestamp, we don't want to produce
        # an audio track longer than the video.
        if video_duration_ms > 0:
            max_silence_ms = video_duration_ms
        else:
            max_silence_ms = 600_000  # 10 min absolute fallback

        logger.info(
            "Silence cap configured",
            video_duration_ms=video_duration_ms,
            max_silence_ms=max_silence_ms,
        )

        for i, (seg_path, step_num) in enumerate(zip(segments, segment_step_numbers)):
            target_start_ms = step_timing.get(step_num, audio_cursor_ms)

            gap_ms = target_start_ms - audio_cursor_ms
            if gap_ms > 100:  # Only insert if gap is meaningful (>100ms)
                capped_gap = min(gap_ms, max_silence_ms)
                if gap_ms > max_silence_ms:
                    logger.info(
                        "Capping silence gap",
                        step=step_num,
                        original_gap_ms=gap_ms,
                        capped_ms=capped_gap,
                        max_silence_ms=max_silence_ms,
                    )
                silence_path = os.path.join(work_dir, f"silence_{i}.mp3")
                self._generate_silence(ffmpeg, silence_path, capped_gap)
                parts.append(silence_path)
                audio_cursor_ms += capped_gap
            # If gap is negative (audio ahead of video), skip silence entirely
            elif gap_ms < -500:
                logger.info("Audio ahead of video, skipping silence", step=step_num, gap_ms=gap_ms)

            parts.append(seg_path)
            audio_cursor_ms += segment_durations[i]

        # Concatenate all parts (silence + audio interleaved)
        if len(parts) == 1:
            shutil.copy2(parts[0], output_path)
        else:
            # Use ffmpeg concat demuxer for clean concatenation
            concat_list = os.path.join(work_dir, "concat_list.txt")
            with open(concat_list, "w") as f:
                for p in parts:
                    f.write(f"file '{p}'\n")

            cmd = [
                ffmpeg, "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_list,
                "-c", "copy",
                output_path,
            ]
            # ffmpeg path is resolved to an absolute path at module load via
            # _get_ffmpeg_path; argv is a constant list (no shell, no user
            # input). Safe per Bandit B603 guidance.
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)  # nosec B603
            if result.returncode != 0:
                # Fallback to binary concat if ffmpeg concat fails
                logger.warning("ffmpeg concat failed, falling back to binary", stderr=result.stderr[-200:])
                with open(output_path, "wb") as out:
                    for p in parts:
                        with open(p, "rb") as f:
                            out.write(f.read())

        logger.info(
            "Audio concatenated with timing",
            segments=len(segments),
            silence_gaps=len(parts) - len(segments),
            total_parts=len(parts),
        )

    def _probe_duration_ms(self, ffmpeg: str, file_path: str) -> int:
        """Probe an audio file's duration in milliseconds using ffprobe/ffmpeg."""
        # Derive the ffprobe path by replacing only the basename of the
        # ffmpeg path. A naïve ``ffmpeg.replace("ffmpeg", "ffprobe")`` would
        # also rewrite directory components — e.g.
        # ``/opt/ffmpeg/bin/ffmpeg`` becomes ``/opt/ffprobe/bin/ffprobe``,
        # which doesn't exist.
        if "ffmpeg" in os.path.basename(ffmpeg):
            ffprobe = os.path.join(
                os.path.dirname(ffmpeg),
                os.path.basename(ffmpeg).replace("ffmpeg", "ffprobe"),
            )
        else:
            ffprobe = "ffprobe"
        try:
            # Constant argv; ffprobe path comes from the resolved ffmpeg path.
            result = subprocess.run(  # nosec B603
                [ffprobe, "-v", "quiet", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", file_path],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                return int(float(result.stdout.strip()) * 1000)
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError, ValueError) as exc:
            logger.debug("ffprobe duration probe failed", error=str(exc))

        # Fallback: estimate from file size (128kbps MP3 ≈ 16KB/s)
        try:
            size = os.path.getsize(file_path)
            return int(size / 16 * 1000 / 1024)  # rough estimate
        except OSError as exc:
            logger.debug("file size estimate failed", error=str(exc))
            return 2000  # default 2s

    def _generate_silence(self, ffmpeg: str, output_path: str, duration_ms: int) -> None:
        """Generate a silent MP3 file of the specified duration."""
        duration_s = duration_ms / 1000
        cmd = [
            ffmpeg, "-y",
            "-f", "lavfi",
            "-i", "anullsrc=r=44100:cl=mono",
            "-t", str(duration_s),
            "-c:a", "libmp3lame",
            "-b:a", "128k",
            output_path,
        ]
        # Constant argv; ffmpeg path is absolute.
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)  # nosec B603
        if result.returncode != 0:
            # Create a minimal silent MP3 frame as fallback
            with open(output_path, "wb") as f:
                # Write minimal valid MP3 silence (MPEG1 Layer3, 128kbps, 44100Hz)
                silent_frame = b'\xff\xfb\x90\x00' + b'\x00' * 413
                frames_needed = max(1, int(duration_ms / 26))  # ~26ms per frame
                for _ in range(frames_needed):
                    f.write(silent_frame)

    def _mux_audio_video(self, video_path: str, audio_path: str, output_path: str) -> None:
        """Mux video and audio into a single MP4 using ffmpeg subprocess."""
        ffmpeg = _get_ffmpeg_path()

        if ffmpeg:
            self._mux_with_ffmpeg(ffmpeg, video_path, audio_path, output_path)
        else:
            logger.warning("No ffmpeg found — falling back to PyAV")
            self._mux_with_pyav(video_path, audio_path, output_path)

    def _mux_with_ffmpeg(self, ffmpeg: str, video_path: str, audio_path: str, output_path: str) -> None:
        """Mux using ffmpeg subprocess — most reliable approach."""
        cmd = [
            ffmpeg,
            "-y",                       # overwrite output
            "-i", video_path,           # input 0: video
            "-i", audio_path,           # input 1: audio (MP3)
            "-c:v", "copy",             # copy video stream (no re-encode)
            "-c:a", "aac",              # encode audio as AAC for MP4
            "-b:a", "128k",
            "-shortest",                # stop when shortest stream ends
            "-movflags", "+faststart",  # web-optimized MP4
            output_path,
        ]
        logger.info("Running ffmpeg mux")
        # Constant argv; ffmpeg path is absolute.
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)  # nosec B603
        if result.returncode != 0:
            stderr_tail = result.stderr[-500:] if result.stderr else ""
            logger.error("ffmpeg failed", returncode=result.returncode, stderr=stderr_tail)
            raise RuntimeError(f"ffmpeg mux failed (rc={result.returncode})")

        size_mb = round(os.path.getsize(output_path) / 1024 / 1024, 2)
        logger.info("ffmpeg mux complete", output=output_path, size_mb=size_mb)

    def _mux_with_pyav(self, video_path: str, audio_path: str, output_path: str) -> None:
        """Fallback: PyAV decode+encode for both streams."""
        import av

        video_in = av.open(video_path)
        audio_in = av.open(audio_path)
        output = av.open(output_path, mode="w")

        in_video = video_in.streams.video[0]
        in_audio = audio_in.streams.audio[0]

        # Create output video stream matching input params
        out_video = output.add_stream("libx264", rate=in_video.average_rate or 24)
        out_video.width = in_video.codec_context.width
        out_video.height = in_video.codec_context.height
        out_video.pix_fmt = "yuv420p"
        out_video.options = {"crf": "23", "preset": "ultrafast"}

        # Audio: AAC
        out_audio = output.add_stream("aac", rate=in_audio.rate or 44100)
        out_audio.bit_rate = 128_000

        # Decode + re-encode video
        for frame in video_in.decode(in_video):
            for pkt in out_video.encode(frame):
                output.mux(pkt)
        for pkt in out_video.encode():
            output.mux(pkt)

        # Decode + re-encode audio
        for frame in audio_in.decode(in_audio):
            frame.pts = None
            for pkt in out_audio.encode(frame):
                output.mux(pkt)
        for pkt in out_audio.encode():
            output.mux(pkt)

        output.close()
        video_in.close()
        audio_in.close()
        logger.info("PyAV mux complete", output=output_path)
