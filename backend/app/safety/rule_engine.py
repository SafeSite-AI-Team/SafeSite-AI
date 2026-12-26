"""Safety rule engine with temporal validation and incident deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.enums import IncidentEventType, RuleSeverity, RuleType, ZoneType
from app.safety.ppe_validator import WorkerPPEStatus
from app.safety.zone_geometry import ZoneViolation
from app.vision.schemas import BoundingBox


@dataclass(frozen=True, slots=True)
class CandidateViolation:
    """Single-frame violation matched against an enabled safety rule."""

    event_type: IncidentEventType
    rule_id: str
    rule_name: str
    severity: RuleSeverity
    camera_id: str
    zone_id: str | None
    track_id: int | None
    confidence: float
    bbox: BoundingBox
    dedup_key: str
    frame_index: int
    timestamp_seconds: float
    details: str


def _make_dedup_key(
    *,
    camera_id: str,
    event_type: IncidentEventType,
    track_id: int | None,
    zone_id: str | None,
) -> str:
    track_part = f"trk:{track_id}" if track_id is not None else "trk:none"
    zone_part = f"zone:{zone_id}" if zone_id is not None else "zone:global"
    return f"{camera_id}|{event_type.value}|{zone_part}|{track_part}"


def _rule_applies(
    rule: dict[str, Any],
    *,
    camera_id: str,
    zone_id: str | None,
) -> bool:
    if not rule.get("enabled", False):
        return False
    cam_ids = rule.get("camera_ids") or []
    if cam_ids and camera_id not in cam_ids:
        return False
    z_ids = rule.get("zone_ids") or []
    if z_ids:
        if zone_id is None or zone_id not in z_ids:
            return False
    return True


def _find_matching_rule(
    rules: list[dict[str, Any]],
    *,
    accepted_types: frozenset[str],
    camera_id: str,
    zone_id: str | None,
) -> dict[str, Any] | None:
    severity_rank = {
        RuleSeverity.LOW.value: 1,
        RuleSeverity.MEDIUM.value: 2,
        RuleSeverity.HIGH.value: 3,
        RuleSeverity.CRITICAL.value: 4,
    }
    matches = [
        rule
        for rule in rules
        if rule.get("rule_type") in accepted_types
        and _rule_applies(rule, camera_id=camera_id, zone_id=zone_id)
    ]
    if not matches:
        return None
    matches.sort(key=lambda r: severity_rank.get(r.get("severity", "LOW"), 0), reverse=True)
    return matches[0]


def evaluate_frame_rules(
    *,
    camera_id: str,
    frame_index: int,
    timestamp_seconds: float,
    rules: list[dict[str, Any]],
    ppe_statuses: list[WorkerPPEStatus],
    zone_violations: list[ZoneViolation],
) -> list[CandidateViolation]:
    """Match PPE and zone findings against enabled safety rules from MongoDB."""
    candidates: list[CandidateViolation] = []

    for status in ppe_statuses:
        if status.helmet_status == "violation":
            rule = _find_matching_rule(
                rules,
                accepted_types=frozenset(
                    {RuleType.HELMET_COMPLIANCE.value, RuleType.MISSING_PPE.value}
                ),
                camera_id=camera_id,
                zone_id=None,
            )
            if rule is not None:
                event_type = IncidentEventType.MISSING_HELMET
                candidates.append(
                    CandidateViolation(
                        event_type=event_type,
                        rule_id=rule["rule_id"],
                        rule_name=rule["rule_name"],
                        severity=RuleSeverity(rule["severity"]),
                        camera_id=camera_id,
                        zone_id=None,
                        track_id=status.worker.track_id,
                        confidence=float(status.helmet_confidence or status.worker.confidence),
                        bbox=status.worker.bbox,
                        dedup_key=_make_dedup_key(
                            camera_id=camera_id,
                            event_type=event_type,
                            track_id=status.worker.track_id,
                            zone_id=None,
                        ),
                        frame_index=frame_index,
                        timestamp_seconds=timestamp_seconds,
                        details="Worker detected without helmet matching active PPE rule.",
                    )
                )

        if status.vest_status == "violation":
            rule = _find_matching_rule(
                rules,
                accepted_types=frozenset(
                    {RuleType.REFLECTIVE_JACKET_COMPLIANCE.value, RuleType.MISSING_PPE.value}
                ),
                camera_id=camera_id,
                zone_id=None,
            )
            if rule is not None:
                event_type = IncidentEventType.MISSING_REFLECTIVE_JACKET
                candidates.append(
                    CandidateViolation(
                        event_type=event_type,
                        rule_id=rule["rule_id"],
                        rule_name=rule["rule_name"],
                        severity=RuleSeverity(rule["severity"]),
                        camera_id=camera_id,
                        zone_id=None,
                        track_id=status.worker.track_id,
                        confidence=float(status.vest_confidence or status.worker.confidence),
                        bbox=status.worker.bbox,
                        dedup_key=_make_dedup_key(
                            camera_id=camera_id,
                            event_type=event_type,
                            track_id=status.worker.track_id,
                            zone_id=None,
                        ),
                        frame_index=frame_index,
                        timestamp_seconds=timestamp_seconds,
                        details="Worker detected without reflective vest matching active PPE rule.",
                    )
                )

    for zv in zone_violations:
        if zv.zone_type == ZoneType.DANGER:
            accepted = frozenset({RuleType.DANGER_ZONE_ENTRY.value})
            event_type = IncidentEventType.DANGER_ZONE_ENTRY
        elif zv.zone_type == ZoneType.MACHINERY:
            accepted = frozenset(
                {RuleType.DANGER_ZONE_ENTRY.value, RuleType.RESTRICTED_AREA_ENTRY.value}
            )
            event_type = IncidentEventType.MACHINERY_ZONE_ENTRY
        else:
            accepted = frozenset({RuleType.RESTRICTED_AREA_ENTRY.value})
            event_type = IncidentEventType.RESTRICTED_ZONE_ENTRY

        rule = _find_matching_rule(
            rules,
            accepted_types=accepted,
            camera_id=camera_id,
            zone_id=zv.zone_id,
        )
        if rule is not None:
            candidates.append(
                CandidateViolation(
                    event_type=event_type,
                    rule_id=rule["rule_id"],
                    rule_name=rule["rule_name"],
                    severity=RuleSeverity(rule["severity"]),
                    camera_id=camera_id,
                    zone_id=zv.zone_id,
                    track_id=zv.worker.track_id,
                    confidence=float(zv.worker.confidence),
                    bbox=zv.worker.bbox,
                    dedup_key=_make_dedup_key(
                        camera_id=camera_id,
                        event_type=event_type,
                        track_id=zv.worker.track_id,
                        zone_id=zv.zone_id,
                    ),
                    frame_index=frame_index,
                    timestamp_seconds=timestamp_seconds,
                    details=f"Tracked worker entered {zv.zone_type.value} zone '{zv.zone_name}'.",
                )
            )

    return candidates


class TemporalIncidentValidator:
    """Confirms violations only after repeated observations and applies cooldown deduplication."""

    def __init__(
        self,
        *,
        temporal_window_frames: int = 3,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self._required_hits = max(1, temporal_window_frames)
        self._cooldown_seconds = max(0.0, cooldown_seconds)
        self._consecutive_hits: dict[str, int] = {}
        self._last_emitted_ts: dict[str, float] = {}

    def validate_frame(
        self,
        candidates: list[CandidateViolation],
    ) -> list[CandidateViolation]:
        """Return confirmed, deduplicated incidents for the current sampled frame."""
        seen_keys: set[str] = set()
        confirmed: list[CandidateViolation] = []

        for candidate in candidates:
            key = candidate.dedup_key
            seen_keys.add(key)
            hits = self._consecutive_hits.get(key, 0) + 1
            self._consecutive_hits[key] = hits

            if hits < self._required_hits:
                continue

            last_ts = self._last_emitted_ts.get(key)
            if (
                last_ts is not None
                and (candidate.timestamp_seconds - last_ts) < self._cooldown_seconds
            ):
                continue

            self._last_emitted_ts[key] = candidate.timestamp_seconds
            confirmed.append(candidate)

        # Reset hit counters for violations not present in the current sampled frame.
        for key in list(self._consecutive_hits.keys()):
            if key not in seen_keys:
                self._consecutive_hits.pop(key, None)

        return confirmed
