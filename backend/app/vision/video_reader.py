"""OpenCV-backed streaming video reader with metadata probing and safe error handling."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

from app.utils import utc_now
from app.vision.schemas import FrameSample, VideoMetadata

logger = logging.getLogger(__name__)


class VideoReadError(RuntimeError):
    """Raised when a video file cannot be opened or contains invalid stream metadata."""


def configure_ffmpeg_logging() -> None:
    """Silence OpenCV's bundled FFmpeg C-level stderr noise safely.

    On Windows, ``opencv_videoio_ffmpeg*.dll`` reads environment variables via
    ``msvcrt.dll`` rather than Python's ``ucrtbase.dll``; setting only
    ``os.environ`` misses it, causing raw C-level stderr writes that bypass
    structured logging and trigger ``0xC0000008`` handle corruption under
    pytest's default ``--capture=fd``.
    """
    level = os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
    if sys.platform == "win32":
        try:
            ctypes.CDLL("msvcrt")._putenv(f"OPENCV_FFMPEG_LOGLEVEL={level}".encode("ascii"))
        except OSError:
            pass


def _import_cv2():
    configure_ffmpeg_logging()
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VideoReadError(
            "OpenCV (opencv-python-headless) is not installed in this environment."
        ) from exc
    return cv2


def probe_video_metadata(video_path: Path) -> VideoMetadata:
    """Open a video file briefly to inspect dimensions, FPS, frame count, and duration."""
    if not video_path.is_file():
        raise VideoReadError(f"Video file does not exist: {video_path.name}")

    cv2 = _import_cv2()
    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise VideoReadError("Video file could not be opened or is corrupted.")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        if width <= 0 or height <= 0:
            raise VideoReadError("Video stream has invalid frame dimensions.")

        duration: float | None = None
        if fps > 0 and frame_count > 0:
            duration = round(frame_count / fps, 3)

        return VideoMetadata(
            width=width,
            height=height,
            fps=round(fps, 3),
            frame_count=max(0, frame_count),
            duration_seconds=duration,
        )
    finally:
        cap.release()


def iter_sampled_frames(
    video_path: Path,
    *,
    frame_interval: int = 5,
    max_frames: int | None = None,
    base_timestamp: datetime | None = None,
) -> Iterator[FrameSample]:
    """Stream frames from ``video_path`` at ``frame_interval`` without buffering the full video.

    Safely skips unreadable trailing frames and guarantees ``VideoCapture.release()``.
    """
    if frame_interval < 1:
        raise ValueError("frame_interval must be >= 1.")
    if not video_path.is_file():
        raise VideoReadError(f"Video file does not exist: {video_path.name}")

    cv2 = _import_cv2()
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise VideoReadError("Video file could not be opened or is corrupted.")

    start_time = base_timestamp or utc_now()
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_index = 0
    yielded = 0

    try:
        while True:
            if max_frames is not None and yielded >= max_frames:
                break

            ok, frame = cap.read()
            if not ok or frame is None:
                break

            if frame_index % frame_interval == 0:
                ts_seconds = round(frame_index / fps, 3) if fps > 0 else 0.0
                height, width = frame.shape[:2]
                yield FrameSample(
                    frame_index=frame_index,
                    timestamp_seconds=ts_seconds,
                    captured_at=start_time + timedelta(seconds=ts_seconds),
                    image=frame,
                    width=int(width),
                    height=int(height),
                )
                yielded += 1

            frame_index += 1
    finally:
        cap.release()
        logger.info(
            "Finished streaming video frames.",
            extra={"video": video_path.name, "read_frames": frame_index, "sampled_frames": yielded},
        )
