"""Data structures shared across the Phase 3 computer vision pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Axis-aligned pixel bounding box ``(x1, y1, x2, y2)``."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def bottom_center(self) -> tuple[float, float]:
        """Anchor point representing a worker's ground-plane position."""
        return ((self.x1 + self.x2) / 2.0, self.y2)

    def to_dict(self) -> dict[str, float]:
        return {
            "x1": round(self.x1, 2),
            "y1": round(self.y1, 2),
            "x2": round(self.x2, 2),
            "y2": round(self.y2, 2),
        }


@dataclass(frozen=True, slots=True)
class DetectedObject:
    """Single object detection emitted by an ``ObjectDetector`` implementation."""

    class_id: int
    class_name: str
    confidence: float
    bbox: BoundingBox
    track_id: int | None = None


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    """Technical metadata extracted from a video stream via OpenCV."""

    width: int
    height: int
    fps: float
    frame_count: int
    duration_seconds: float | None


@dataclass(slots=True)
class FrameSample:
    """Single video frame sampled during streaming iteration."""

    frame_index: int
    timestamp_seconds: float
    captured_at: datetime
    image: Any  # numpy.ndarray in BGR format
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    """Explicit detection capabilities advertised by a loaded YOLO model.

    Prevents silently assuming generic COCO weights detect construction PPE.
    """

    class_names: tuple[str, ...] = field(default_factory=tuple)
    supports_person: bool = False
    supports_helmet: bool = False
    supports_no_helmet: bool = False
    supports_vest: bool = False
    supports_no_vest: bool = False

    @property
    def can_validate_helmet(self) -> bool:
        return self.supports_person and (self.supports_helmet or self.supports_no_helmet)

    @property
    def can_validate_vest(self) -> bool:
        return self.supports_person and (self.supports_vest or self.supports_no_vest)

    def to_dict(self) -> dict[str, Any]:
        return {
            "class_names": list(self.class_names),
            "supports_person": self.supports_person,
            "supports_helmet": self.supports_helmet,
            "supports_no_helmet": self.supports_no_helmet,
            "supports_vest": self.supports_vest,
            "supports_no_vest": self.supports_no_vest,
            "can_validate_helmet": self.can_validate_helmet,
            "can_validate_vest": self.can_validate_vest,
        }
