"""Deterministic polygon zone evaluation scoped strictly by ``camera_id``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.enums import ZoneType
from app.vision.schemas import DetectedObject


@dataclass(frozen=True, slots=True)
class ZoneViolation:
    """Indicates a worker's ground-plane anchor point entered an enabled zone."""

    zone_id: str
    zone_name: str
    zone_type: ZoneType
    camera_id: str
    worker: DetectedObject
    anchor_point: tuple[float, float]


def _point_on_segment(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    epsilon: float = 1e-9,
) -> bool:
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > epsilon:
        return False
    return (
        min(ax, bx) - epsilon <= px <= max(ax, bx) + epsilon
        and min(ay, by) - epsilon <= py <= max(ay, by) + epsilon
    )


def point_in_polygon(
    point: tuple[float, float],
    polygon: list[tuple[float, float]],
) -> bool:
    """Ray-casting point-in-polygon check (inclusive of polygon edges)."""
    if len(polygon) < 3:
        return False

    px, py = point
    inside = False
    n = len(polygon)
    for i in range(n):
        ax, ay = polygon[i]
        bx, by = polygon[(i + 1) % n]

        if _point_on_segment(px, py, ax, ay, bx, by):
            return True

        intersects = ((ay > py) != (by > py)) and (px < (bx - ax) * (py - ay) / (by - ay) + ax)
        if intersects:
            inside = not inside
    return inside


def resolve_polygon_pixels(
    coordinates: list[dict[str, float]],
    *,
    frame_width: int,
    frame_height: int,
) -> list[tuple[float, float]]:
    """Convert normalized ``[0..1]`` polygon points to pixel coords, or keep pixel coords as-is."""
    if not coordinates or frame_width <= 0 or frame_height <= 0:
        return []

    raw_points = [(float(pt["x"]), float(pt["y"])) for pt in coordinates]
    is_normalized = all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in raw_points)
    if is_normalized:
        return [(x * frame_width, y * frame_height) for x, y in raw_points]
    return raw_points


def evaluate_worker_zones(
    *,
    workers: list[DetectedObject],
    zones: list[dict[str, Any]],
    camera_id: str,
    frame_width: int,
    frame_height: int,
) -> list[ZoneViolation]:
    """Check which workers are inside enabled non-SAFE zones belonging to ``camera_id``.

    Strictly ignores zones belonging to any other camera or disabled zones.
    """
    violations: list[ZoneViolation] = []
    relevant_zones = [
        z
        for z in zones
        if z.get("camera_id") == camera_id
        and z.get("enabled", True)
        and z.get("zone_type") != ZoneType.SAFE.value
    ]

    for zone in relevant_zones:
        polygon = resolve_polygon_pixels(
            zone.get("coordinates", []),
            frame_width=frame_width,
            frame_height=frame_height,
        )
        if len(polygon) < 3:
            continue
        zone_type = ZoneType(zone["zone_type"])
        for worker in workers:
            anchor = worker.bbox.bottom_center
            if point_in_polygon(anchor, polygon):
                violations.append(
                    ZoneViolation(
                        zone_id=zone["zone_id"],
                        zone_name=zone["zone_name"],
                        zone_type=zone_type,
                        camera_id=camera_id,
                        worker=worker,
                        anchor_point=anchor,
                    )
                )
    return violations
