"""Canonical class schema, manifest columns, and constants matching best.pt (YOLO26n)."""

from __future__ import annotations

from typing import Final

# Verified verbatim from best.pt (SHA-256 6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863)
# and model_card.json. Do NOT reorder or rename class IDs without retraining.
CLASS_ID_TO_NAME: Final[dict[int, str]] = {
    0: "helmet",
    1: "gloves",
    2: "vest",
    3: "boots",
    4: "goggles",
    5: "Person",
    6: "no_helmet",
    7: "no_goggle",
    8: "no_gloves",
    9: "no_boots",
    10: "forklift",
    11: "no_vest",
}

CLASS_NAME_TO_ID: Final[dict[str, int]] = {name: cid for cid, name in CLASS_ID_TO_NAME.items()}

# Core SafeSite AI safety-validation target classes (consumed by ppe_validator.py).
SAFESITE_TARGET_CLASS_IDS: Final[tuple[int, ...]] = (0, 2, 5, 6, 11)
SAFESITE_TARGET_CLASS_NAMES: Final[tuple[str, ...]] = tuple(
    CLASS_ID_TO_NAME[cid] for cid in SAFESITE_TARGET_CLASS_IDS
)

NUM_CLASSES: Final[int] = len(CLASS_ID_TO_NAME)

SUPPORTED_IMAGE_EXTS: Final[frozenset[str]] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
)
SUPPORTED_VIDEO_EXTS: Final[frozenset[str]] = frozenset(
    {".mp4", ".avi", ".mov", ".mkv", ".webm"}
)

VALID_SPLITS: Final[tuple[str, ...]] = ("train", "val", "test")

VALID_ANNOTATION_STATUSES: Final[tuple[str, ...]] = (
    "unlabeled",
    "in_progress",
    "labeled",
    "reviewed",
    "ambiguous",
    "excluded",
)

MANIFEST_COLUMNS: Final[tuple[str, ...]] = (
    "media_id",
    "relative_path",
    "media_type",
    "size_bytes",
    "width",
    "height",
    "sha256",
    "dhash",
    "source_dataset",
    "source_site",
    "source_video_id",
    "frame_index",
    "timestamp_seconds",
    "capture_date",
    "license",
    "attribution",
    "consent_verified",
    "is_annotated_preview",
    "quality_ok",
    "quality_flags",
    "blur_laplacian",
    "brightness_mean",
    "contrast_std",
    "label_path",
    "annotation_status",
    "annotator",
    "reviewer",
    "reviewed_at_utc",
    "box_count",
    "target_class_present",
    "split",
    "split_group_key",
    "notes",
)


def render_dataset_yaml(dataset_root: str = ".") -> str:
    """Render a YOLO dataset.yaml strictly matching the trained best.pt class map."""
    lines = [
        "# SafeSite AI YOLO26n dataset configuration (matches best.pt IDs verbatim).",
        f"path: {dataset_root}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "",
        f"nc: {NUM_CLASSES}",
        "names:",
    ]
    for cid in sorted(CLASS_ID_TO_NAME):
        lines.append(f"  {cid}: {CLASS_ID_TO_NAME[cid]}")
    lines.append("")
    return "\n".join(lines)
