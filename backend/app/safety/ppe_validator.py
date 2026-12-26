"""Deterministic, capability-aware PPE-to-worker association and validation.

Spatial heuristics:
- Helmet region: upper 40% of worker bounding box with horizontal overlap.
- Reflective vest region: torso band (20% to 80% vertical) of worker bounding box.

Crucially, PPE absence checks ONLY run when the loaded model actually advertises
reliable support for that class via ``ModelCapabilities``. Generic COCO models
only know ``person`` and will report helmet/vest validation as ``unsupported``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.vision.detector import (
    HELMET_LABELS,
    NO_HELMET_LABELS,
    NO_VEST_LABELS,
    PERSON_LABELS,
    VEST_LABELS,
    _label_matches,
)
from app.vision.schemas import BoundingBox, DetectedObject, ModelCapabilities

PPECheckStatus = Literal["compliant", "violation", "unsupported"]


@dataclass(frozen=True, slots=True)
class WorkerPPEStatus:
    """PPE evaluation result for a single detected worker."""

    worker: DetectedObject
    helmet_status: PPECheckStatus
    helmet_confidence: float | None = None
    vest_status: PPECheckStatus = "unsupported"
    vest_confidence: float | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)


def _overlap_area(a: BoundingBox, b: BoundingBox) -> float:
    x1 = max(a.x1, b.x1)
    y1 = max(a.y1, b.y1)
    x2 = min(a.x2, b.x2)
    y2 = min(a.y2, b.y2)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    return (x2 - x1) * (y2 - y1)


def _containment_ratio(item: BoundingBox, region: BoundingBox) -> float:
    """Fraction of ``item`` area falling inside ``region``."""
    if item.area <= 0.0:
        return 0.0
    return _overlap_area(item, region) / item.area


def _head_region(worker: BoundingBox) -> BoundingBox:
    h = worker.height
    return BoundingBox(x1=worker.x1, y1=worker.y1, x2=worker.x2, y2=worker.y1 + 0.40 * h)


def _torso_region(worker: BoundingBox) -> BoundingBox:
    h = worker.height
    return BoundingBox(
        x1=worker.x1,
        y1=worker.y1 + 0.20 * h,
        x2=worker.x2,
        y2=worker.y1 + 0.80 * h,
    )


def _best_matching_confidence(
    items: list[DetectedObject],
    region: BoundingBox,
    *,
    min_containment: float = 0.25,
) -> float | None:
    best: float | None = None
    for item in items:
        if _containment_ratio(item.bbox, region) >= min_containment:
            if best is None or item.confidence > best:
                best = item.confidence
    return best


def evaluate_worker_ppe(
    detections: list[DetectedObject],
    capabilities: ModelCapabilities,
    *,
    min_confidence: float = 0.35,
) -> list[WorkerPPEStatus]:
    """Associate PPE detections to detected workers within a single frame."""
    workers = [
        d
        for d in detections
        if _label_matches(d.class_name, PERSON_LABELS) and d.confidence >= min_confidence
    ]
    helmets = [
        d
        for d in detections
        if _label_matches(d.class_name, HELMET_LABELS) and d.confidence >= min_confidence
    ]
    no_helmets = [
        d
        for d in detections
        if _label_matches(d.class_name, NO_HELMET_LABELS) and d.confidence >= min_confidence
    ]
    vests = [
        d
        for d in detections
        if _label_matches(d.class_name, VEST_LABELS) and d.confidence >= min_confidence
    ]
    no_vests = [
        d
        for d in detections
        if _label_matches(d.class_name, NO_VEST_LABELS) and d.confidence >= min_confidence
    ]

    results: list[WorkerPPEStatus] = []
    for worker in workers:
        notes: list[str] = []

        # --- Helmet check ---
        head_box = _head_region(worker.bbox)
        helmet_status: PPECheckStatus = "unsupported"
        helmet_conf: float | None = None
        if not capabilities.can_validate_helmet:
            notes.append("Model does not advertise helmet/no-helmet classes.")
        else:
            explicit_violation = _best_matching_confidence(no_helmets, head_box)
            positive_helmet = _best_matching_confidence(helmets, head_box)
            if explicit_violation is not None and (
                positive_helmet is None or explicit_violation >= positive_helmet
            ):
                helmet_status = "violation"
                helmet_conf = explicit_violation
            elif positive_helmet is not None:
                helmet_status = "compliant"
                helmet_conf = positive_helmet
            elif capabilities.supports_helmet:
                helmet_status = "violation"
                helmet_conf = worker.confidence
                notes.append("No helmet detected in worker head region.")
            else:
                helmet_status = "compliant"
                helmet_conf = None

        # --- Reflective vest check ---
        torso_box = _torso_region(worker.bbox)
        vest_status: PPECheckStatus = "unsupported"
        vest_conf: float | None = None
        if not capabilities.can_validate_vest:
            notes.append("Model does not advertise vest/no-vest classes.")
        else:
            explicit_violation = _best_matching_confidence(no_vests, torso_box)
            positive_vest = _best_matching_confidence(vests, torso_box)
            if explicit_violation is not None and (
                positive_vest is None or explicit_violation >= positive_vest
            ):
                vest_status = "violation"
                vest_conf = explicit_violation
            elif positive_vest is not None:
                vest_status = "compliant"
                vest_conf = positive_vest
            elif capabilities.supports_vest:
                vest_status = "violation"
                vest_conf = worker.confidence
                notes.append("No reflective vest detected in worker torso region.")
            else:
                vest_status = "compliant"
                vest_conf = None

        results.append(
            WorkerPPEStatus(
                worker=worker,
                helmet_status=helmet_status,
                helmet_confidence=helmet_conf,
                vest_status=vest_status,
                vest_confidence=vest_conf,
                notes=tuple(notes),
            )
        )

    return results
