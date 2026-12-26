"""Unit tests for OpenCV reader, YOLO detector boundaries, tracking, and evidence store."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.core.config import Settings
from app.vision.detector import (
    ModelLoadError,
    ModelNotConfiguredError,
    UltralyticsYOLODetector,
    infer_model_capabilities,
    inspect_model_status,
)
from app.vision.evidence_store import resolve_safe_evidence_path, save_evidence_frame
from app.vision.schemas import BoundingBox, DetectedObject
from app.vision.tracker import TrackStateManager
from app.vision.video_reader import VideoReadError, iter_sampled_frames, probe_video_metadata


def _write_synthetic_video(path: Path, *, num_frames: int = 12, fps: float = 6.0) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened()
    for idx in range(num_frames):
        frame = np.full((240, 320, 3), fill_value=(idx * 15) % 255, dtype=np.uint8)
        cv2.putText(frame, f"F{idx}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
        writer.write(frame)
    writer.release()
    return path


def test_probe_and_stream_synthetic_video(tmp_path: Path) -> None:
    video_path = _write_synthetic_video(tmp_path / "sample.mp4", num_frames=12, fps=6.0)
    meta = probe_video_metadata(video_path)
    assert meta.width == 320
    assert meta.height == 240
    assert meta.fps == 6.0
    assert meta.frame_count == 12
    assert meta.duration_seconds == 2.0

    samples = list(iter_sampled_frames(video_path, frame_interval=4))
    assert [s.frame_index for s in samples] == [0, 4, 8]
    assert samples[1].timestamp_seconds == pytest.approx(4 / 6.0, abs=0.01)

    capped = list(iter_sampled_frames(video_path, frame_interval=2, max_frames=3))
    assert len(capped) == 3


def test_corrupted_video_raises_video_read_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "corrupt.mp4"
    bad_file.write_bytes(b"not a real video file")
    with pytest.raises(VideoReadError):
        probe_video_metadata(bad_file)


def test_infer_model_capabilities_distinguishes_coco_vs_ppe() -> None:
    coco_caps = infer_model_capabilities(["person", "bicycle", "car", "dog"])
    assert coco_caps.supports_person is True
    assert coco_caps.can_validate_helmet is False
    assert coco_caps.can_validate_vest is False

    ppe_caps = infer_model_capabilities(["worker", "hardhat", "no-hardhat", "safety vest"])
    assert ppe_caps.supports_person is True
    assert ppe_caps.can_validate_helmet is True
    assert ppe_caps.can_validate_vest is True


def test_unconfigured_and_missing_yolo_model_states(tmp_path: Path) -> None:
    unconfigured = Settings(_env_file=None, app_env="testing", yolo_model_path="")
    status = inspect_model_status(unconfigured)
    assert status["status"] == "unconfigured"
    assert status["configured"] is False

    detector = UltralyticsYOLODetector(unconfigured)
    with pytest.raises(ModelNotConfiguredError):
        _ = detector.capabilities

    missing_path = tmp_path / "missing_weights.pt"
    missing_cfg = Settings(_env_file=None, app_env="testing", yolo_model_path=str(missing_path))
    assert inspect_model_status(missing_cfg)["status"] == "weights_missing"
    with pytest.raises(ModelLoadError):
        _ = UltralyticsYOLODetector(missing_cfg).capabilities


def test_track_state_manager_handles_occlusions_and_pruning() -> None:
    manager = TrackStateManager(max_missing_frames=2)
    worker_box = BoundingBox(10, 10, 80, 180)
    det_t1 = DetectedObject(0, "person", 0.9, worker_box, track_id=101)
    det_no_id = DetectedObject(0, "person", 0.85, worker_box, track_id=None)

    manager.update(0, [det_t1, det_no_id])
    assert 101 in manager.active_tracks
    assert len(manager.active_tracks) == 1  # untracked stays None

    # Temporary occlusion within threshold keeps track alive
    manager.update(1, [])
    manager.update(2, [])
    assert manager.active_tracks[101].missed_frames == 2

    # Missing beyond max_missing_frames prunes stale track
    manager.update(3, [])
    assert 101 not in manager.active_tracks


def test_evidence_store_saves_jpeg_and_blocks_path_traversal(tmp_path: Path) -> None:
    evidence_dir = tmp_path / "evidence"
    frame = np.zeros((200, 300, 3), dtype=np.uint8)
    saved = save_evidence_frame(
        frame,
        evidence_dir=evidence_dir,
        label="MISSING_HELMET (0.91)",
        bbox=BoundingBox(50, 20, 150, 180),
    )
    assert saved.size_bytes > 0
    assert saved.width == 300
    assert saved.height == 200
    assert (evidence_dir / saved.file_name).is_file()

    with pytest.raises(ValueError, match="escapes"):
        resolve_safe_evidence_path(evidence_dir, "../outside.jpg")
