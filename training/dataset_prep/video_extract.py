"""Streaming video frame extraction with configurable sampling and provenance tracking."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2

from .hashing import compute_sha256


@dataclass(frozen=True, slots=True)
class ExtractedFrameRecord:
    """Metadata for a single frame saved from a raw construction video."""

    frame_path: Path
    source_video_id: str
    frame_index: int
    timestamp_seconds: float
    width: int
    height: int
    blur_laplacian: float


def _ensure_contained(base_dir: Path, target: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_target = target.resolve()
    if resolved_base not in resolved_target.parents and resolved_target != resolved_base:
        raise ValueError(f"Output path escapes target directory: {resolved_target}")
    return resolved_target


def extract_video_frames(
    video_path: Path,
    output_dir: Path,
    *,
    source_video_id: str | None = None,
    sample_interval_seconds: float | None = 2.0,
    every_n_frames: int | None = None,
    max_frames: int | None = None,
    jpeg_quality: int = 92,
) -> dict[str, Any]:
    """Stream frames from ``video_path`` without loading the entire video into memory."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if every_n_frames is not None and every_n_frames < 1:
        raise ValueError("every_n_frames must be >= 1.")
    if sample_interval_seconds is not None and sample_interval_seconds <= 0:
        raise ValueError("sample_interval_seconds must be > 0.")

    output_dir.mkdir(parents=True, exist_ok=True)
    video_sha = compute_sha256(video_path)
    vid_id = (source_video_id or f"vid_{video_sha[:12]}").strip()

    cap = cv2.VideoCapture(str(video_path))
    extracted: list[ExtractedFrameRecord] = []
    frames_read = 0
    fps = 0.0
    total_frames = 0
    width = 0
    height = 0

    try:
        if not cap.isOpened():
            raise RuntimeError(f"Unable to open video file: {video_path.name}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

        if every_n_frames is not None:
            step = every_n_frames
        elif fps > 0.0 and sample_interval_seconds is not None:
            step = max(1, round(fps * sample_interval_seconds))
        else:
            # Fallback when container lacks FPS metadata.
            step = 30

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frames_read % step == 0:
                if max_frames is not None and len(extracted) >= max_frames:
                    break
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                ts = (frames_read / fps) if fps > 0.0 else 0.0
                out_name = f"{vid_id}_f{frames_read:06d}.jpg"
                out_path = _ensure_contained(output_dir, output_dir / out_name)
                encoded_ok, buf = cv2.imencode(
                    ".jpg",
                    frame,
                    [int(cv2.IMWRITE_JPEG_QUALITY), max(40, min(98, jpeg_quality))],
                )
                if not encoded_ok:
                    raise RuntimeError(f"Failed to encode frame {frames_read} from {video_path.name}")
                out_path.write_bytes(buf.tobytes())
                h, w = frame.shape[:2]
                extracted.append(
                    ExtractedFrameRecord(
                        frame_path=out_path,
                        source_video_id=vid_id,
                        frame_index=frames_read,
                        timestamp_seconds=round(ts, 3),
                        width=int(w),
                        height=int(h),
                        blur_laplacian=round(blur, 2),
                    )
                )
            frames_read += 1
    finally:
        cap.release()

    duration = (total_frames / fps) if (fps > 0.0 and total_frames > 0) else None
    return {
        "source_video_id": vid_id,
        "video_path": str(video_path),
        "video_sha256": video_sha,
        "fps": round(fps, 3) if fps > 0 else None,
        "total_frames_reported": total_frames,
        "frames_read": frames_read,
        "width": width,
        "height": height,
        "duration_seconds": round(duration, 3) if duration is not None else None,
        "sample_step_frames": step,
        "extracted_count": len(extracted),
        "frames": extracted,
    }
