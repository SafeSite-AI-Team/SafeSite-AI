"""Domain enumerations shared across models, schemas, services, and APIs."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    """Role-based access control levels."""

    ADMIN = "ADMIN"
    SUPERVISOR = "SUPERVISOR"


class CameraType(StrEnum):
    """Supported camera source types."""

    RTSP = "RTSP"
    HTTP = "HTTP"
    WEBCAM = "WEBCAM"
    VIDEO_FILE = "VIDEO_FILE"


class CameraStatus(StrEnum):
    """Camera operational state. Defaults to UNKNOWN until actually probed."""

    UNKNOWN = "UNKNOWN"
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    MAINTENANCE = "MAINTENANCE"
    INACTIVE = "INACTIVE"


class ZoneType(StrEnum):
    """Construction-site safety zone classifications."""

    RESTRICTED = "RESTRICTED"
    DANGER = "DANGER"
    SAFE = "SAFE"
    MACHINERY = "MACHINERY"


class RuleType(StrEnum):
    """Safety rule configuration categories."""

    HELMET_COMPLIANCE = "HELMET_COMPLIANCE"
    REFLECTIVE_JACKET_COMPLIANCE = "REFLECTIVE_JACKET_COMPLIANCE"
    RESTRICTED_AREA_ENTRY = "RESTRICTED_AREA_ENTRY"
    DANGER_ZONE_ENTRY = "DANGER_ZONE_ENTRY"
    MISSING_PPE = "MISSING_PPE"
    CUSTOM = "CUSTOM"


class RuleSeverity(StrEnum):
    """Severity levels assigned to safety rules."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class VideoStatus(StrEnum):
    """Lifecycle status of an uploaded video file."""

    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class IncidentStatus(StrEnum):
    """Workflow status of a generated safety incident."""

    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class IncidentEventType(StrEnum):
    """Deterministic safety violation event types produced by Phase 3."""

    MISSING_HELMET = "MISSING_HELMET"
    MISSING_REFLECTIVE_JACKET = "MISSING_REFLECTIVE_JACKET"
    RESTRICTED_ZONE_ENTRY = "RESTRICTED_ZONE_ENTRY"
    DANGER_ZONE_ENTRY = "DANGER_ZONE_ENTRY"
    MACHINERY_ZONE_ENTRY = "MACHINERY_ZONE_ENTRY"


class EvidenceMediaType(StrEnum):
    """Supported captured evidence image MIME types."""

    IMAGE_JPEG = "image/jpeg"
    IMAGE_PNG = "image/png"


class DocumentStatus(StrEnum):
    """Lifecycle status of an uploaded safety knowledge document."""

    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    INDEXED = "INDEXED"
    EXTRACTED_ONLY = "EXTRACTED_ONLY"
    OCR_REQUIRED = "OCR_REQUIRED"
    FAILED = "FAILED"


class DocumentAccessScope(StrEnum):
    """Access visibility for uploaded safety documents."""

    ALL_AUTHENTICATED = "ALL_AUTHENTICATED"
    ADMIN_ONLY = "ADMIN_ONLY"


class ReportPeriod(StrEnum):
    """Supported deterministic safety report intervals."""

    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
