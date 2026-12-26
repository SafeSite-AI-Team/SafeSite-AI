"""Unit tests for PPE association, polygon zone geometry, rule engine, and deduplication."""

from __future__ import annotations

from app.models.enums import IncidentEventType, RuleSeverity, RuleType, ZoneType
from app.safety.ppe_validator import evaluate_worker_ppe
from app.safety.rule_engine import (
    TemporalIncidentValidator,
    evaluate_frame_rules,
)
from app.safety.zone_geometry import evaluate_worker_zones, point_in_polygon
from app.vision.detector import infer_model_capabilities
from app.vision.schemas import BoundingBox, DetectedObject


def test_ppe_validator_marks_generic_coco_model_unsupported() -> None:
    coco_caps = infer_model_capabilities(["person", "car"])
    worker = DetectedObject(0, "person", 0.92, BoundingBox(100, 100, 200, 300), track_id=1)

    results = evaluate_worker_ppe([worker], coco_caps, min_confidence=0.35)
    assert len(results) == 1
    assert results[0].helmet_status == "unsupported"
    assert results[0].vest_status == "unsupported"


def test_ppe_validator_detects_compliant_and_missing_ppe() -> None:
    ppe_caps = infer_model_capabilities(["person", "helmet", "no-helmet", "vest", "no-vest"])
    worker_ok = DetectedObject(0, "person", 0.95, BoundingBox(0, 0, 100, 200), track_id=1)
    helmet = DetectedObject(1, "helmet", 0.88, BoundingBox(20, 5, 80, 55))
    vest = DetectedObject(3, "vest", 0.91, BoundingBox(15, 50, 85, 140))

    worker_bad = DetectedObject(0, "person", 0.93, BoundingBox(200, 0, 300, 200), track_id=2)
    no_helmet = DetectedObject(2, "no-helmet", 0.85, BoundingBox(220, 5, 280, 55))
    no_vest = DetectedObject(4, "no-vest", 0.82, BoundingBox(215, 50, 285, 140))

    results = evaluate_worker_ppe(
        [worker_ok, helmet, vest, worker_bad, no_helmet, no_vest],
        ppe_caps,
        min_confidence=0.35,
    )
    by_track = {r.worker.track_id: r for r in results}
    assert by_track[1].helmet_status == "compliant"
    assert by_track[1].vest_status == "compliant"
    assert by_track[2].helmet_status == "violation"
    assert by_track[2].vest_status == "violation"
    assert by_track[2].helmet_confidence == 0.85


def test_zone_geometry_normalized_pixel_and_camera_isolation() -> None:
    square = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    assert point_in_polygon((50.0, 50.0), square) is True
    assert point_in_polygon((0.0, 50.0), square) is True  # boundary inclusive
    assert point_in_polygon((150.0, 50.0), square) is False

    # Worker bottom_center is (150, 400) inside a 1000x500 frame -> normalized (0.15, 0.8)
    worker = DetectedObject(0, "person", 0.9, BoundingBox(100, 200, 200, 400), track_id=7)
    zones = [
        {
            "zone_id": "Z-CAM1-RESTRICTED",
            "zone_name": "Crane Pad",
            "camera_id": "CAM-1",
            "zone_type": ZoneType.RESTRICTED.value,
            "enabled": True,
            "coordinates": [
                {"x": 0.1, "y": 0.5},
                {"x": 0.5, "y": 0.5},
                {"x": 0.5, "y": 1.0},
                {"x": 0.1, "y": 1.0},
            ],
        },
        {
            "zone_id": "Z-CAM2-RESTRICTED",
            "zone_name": "Other Camera Zone",
            "camera_id": "CAM-2",
            "zone_type": ZoneType.DANGER.value,
            "enabled": True,
            "coordinates": [
                {"x": 0.0, "y": 0.0},
                {"x": 1.0, "y": 0.0},
                {"x": 1.0, "y": 1.0},
            ],
        },
        {
            "zone_id": "Z-CAM1-SAFE",
            "zone_name": "Walkway",
            "camera_id": "CAM-1",
            "zone_type": ZoneType.SAFE.value,
            "enabled": True,
            "coordinates": [
                {"x": 0.0, "y": 0.0},
                {"x": 1.0, "y": 0.0},
                {"x": 1.0, "y": 1.0},
            ],
        },
    ]

    violations = evaluate_worker_zones(
        workers=[worker],
        zones=zones,
        camera_id="CAM-1",
        frame_width=1000,
        frame_height=500,
    )
    assert [v.zone_id for v in violations] == ["Z-CAM1-RESTRICTED"]


def test_rule_engine_temporal_validation_and_cooldown_deduplication() -> None:
    ppe_caps = infer_model_capabilities(["person", "no-helmet"])
    worker = DetectedObject(0, "person", 0.9, BoundingBox(10, 10, 110, 210), track_id=42)
    no_helmet = DetectedObject(1, "no-helmet", 0.87, BoundingBox(30, 15, 90, 70))
    rules = [
        {
            "rule_id": "RULE-HELMET",
            "rule_name": "Helmet Mandatory",
            "rule_type": RuleType.HELMET_COMPLIANCE.value,
            "severity": RuleSeverity.HIGH.value,
            "enabled": True,
            "camera_ids": ["CAM-1"],
            "zone_ids": [],
        }
    ]
    validator = TemporalIncidentValidator(temporal_window_frames=2, cooldown_seconds=10.0)
    ppe = evaluate_worker_ppe([worker, no_helmet], ppe_caps)

    # Frame 0: first hit -> not yet confirmed
    c0 = evaluate_frame_rules(
        camera_id="CAM-1",
        frame_index=0,
        timestamp_seconds=0.0,
        rules=rules,
        ppe_statuses=ppe,
        zone_violations=[],
    )
    assert validator.validate_frame(c0) == []

    # Frame 1: second consecutive hit -> confirmed!
    c1 = evaluate_frame_rules(
        camera_id="CAM-1",
        frame_index=5,
        timestamp_seconds=1.0,
        rules=rules,
        ppe_statuses=ppe,
        zone_violations=[],
    )
    confirmed_1 = validator.validate_frame(c1)
    assert len(confirmed_1) == 1
    assert confirmed_1[0].event_type == IncidentEventType.MISSING_HELMET
    assert confirmed_1[0].track_id == 42

    # Frame 2 (within cooldown window) -> deduplicated
    c2 = evaluate_frame_rules(
        camera_id="CAM-1",
        frame_index=10,
        timestamp_seconds=2.0,
        rules=rules,
        ppe_statuses=ppe,
        zone_violations=[],
    )
    assert validator.validate_frame(c2) == []

    # Frame 3 (after cooldown expires) -> allowed to emit again
    c3 = evaluate_frame_rules(
        camera_id="CAM-1",
        frame_index=60,
        timestamp_seconds=12.0,
        rules=rules,
        ppe_statuses=ppe,
        zone_violations=[],
    )
    assert len(validator.validate_frame(c3)) == 1
