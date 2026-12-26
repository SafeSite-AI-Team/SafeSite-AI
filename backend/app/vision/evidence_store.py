"""Safe evidence image persistence under the configured local evidence directory."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models.enums import EvidenceMediaType
from app.vision.schemas import BoundingBox


@dataclass(frozen=True, slots=True)
class SavedEvidenceFile:
    """Metadata describing an evidence image written to disk (no binary stored in Mongo)."""

    file_name: str
    relative_path: str
    media_type: EvidenceMediaType
    size_bytes: int
    sha256: str
    width: int
    height: int


def resolve_safe_evidence_path(evidence_dir: Path, relative_path: str) -> Path:
    """Resolve a stored relative path and verify containment inside ``evidence_dir``."""
    base = evidence_dir.resolve()
    target = (base / relative_path).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Resolved evidence path escapes configured evidence directory.")
    return target


def save_evidence_frame(
    frame: Any,
    *,
    evidence_dir: Path,
    label: str,
    bbox: BoundingBox | None = None,
    jpeg_quality: int = 85,
) -> SavedEvidenceFile:
    """Annotate (optionally) and save a single incident frame as JPEG with UUID filename."""
    import cv2  # type: ignore[import-not-found]

    evidence_dir.mkdir(parents=True, exist_ok=True)
    canvas = frame.copy()

    if bbox is not None:
        pt1 = (int(max(0, bbox.x1)), int(max(0, bbox.y1)))
        pt2 = (int(max(0, bbox.x2)), int(max(0, bbox.y2)))
        cv2.rectangle(canvas, pt1, pt2, (0, 0, 255), 2)
        text_y = max(18, pt1[1] - 8)
        cv2.putText(
            canvas,
            label[:60],
            (pt1[0], text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )

    ok, encoded = cv2.imencode(
        ".jpg",
        canvas,
        [int(cv2.IMWRITE_JPEG_QUALITY), max(30, min(95, jpeg_quality))],
    )
    if not ok:
        raise RuntimeError("Failed to encode evidence frame as JPEG.")

    data = encoded.tobytes()
    file_name = f"{uuid.uuid4().hex}.jpg"
    target = resolve_safe_evidence_path(evidence_dir, file_name)
    target.write_bytes(data)

    height, width = canvas.shape[:2]
    return SavedEvidenceFile(
        file_name=file_name,
        relative_path=file_name,
        media_type=EvidenceMediaType.IMAGE_JPEG,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        width=int(width),
        height=int(height),
    )
