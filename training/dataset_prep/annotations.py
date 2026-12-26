"""YOLO bounding-box annotation validator matching best.pt's 12-class ID schema."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .schema import CLASS_ID_TO_NAME, NUM_CLASSES, SAFESITE_TARGET_CLASS_IDS


@dataclass(frozen=True, slots=True)
class LabelValidationResult:
    """Validation summary for one YOLO format annotation (.txt) file."""

    label_path: str
    valid: bool
    box_count: int
    class_counts: dict[int, int]
    target_class_present: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


def validate_yolo_label_file(
    label_path: Path,
    *,
    num_classes: int = NUM_CLASSES,
    min_box_area: float = 0.0001,
    boundary_epsilon: float = 0.005,
) -> LabelValidationResult:
    """Validate normalized YOLO lines: ``<class_id> <xc> <yc> <width> <height>``."""
    if not label_path.is_file():
        return LabelValidationResult(
            label_path=str(label_path),
            valid=False,
            box_count=0,
            class_counts={},
            target_class_present=False,
            errors=("Label file does not exist.",),
            warnings=(),
        )

    errors: list[str] = []
    warnings: list[str] = []
    counts: Counter[int] = Counter()
    box_count = 0

    raw_text = label_path.read_text(encoding="utf-8", errors="replace")
    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            errors.append(f"Line {line_no}: expected 5 fields, got {len(parts)}.")
            continue

        try:
            cid = int(parts[0])
            if str(cid) != parts[0] and parts[0].lstrip("+") != str(cid):
                raise ValueError("Non-integer class id")
        except ValueError:
            errors.append(f"Line {line_no}: invalid integer class_id '{parts[0]}'.")
            continue

        if cid < 0 or cid >= num_classes:
            errors.append(f"Line {line_no}: class_id {cid} out of range [0, {num_classes - 1}].")
            continue

        try:
            xc, yc, bw, bh = (float(p) for p in parts[1:])
        except ValueError:
            errors.append(f"Line {line_no}: non-numeric bounding-box coordinates.")
            continue

        if not all(math.isfinite(v) for v in (xc, yc, bw, bh)):
            errors.append(f"Line {line_no}: non-finite coordinate (NaN/Inf).")
            continue
        if not (0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0):
            errors.append(f"Line {line_no}: center ({xc}, {yc}) outside [0, 1].")
            continue
        if not (0.0 < bw <= 1.0 and 0.0 < bh <= 1.0):
            errors.append(f"Line {line_no}: size ({bw}, {bh}) must be in (0, 1].")
            continue

        if (
            xc - bw / 2.0 < -boundary_epsilon
            or xc + bw / 2.0 > 1.0 + boundary_epsilon
            or yc - bh / 2.0 < -boundary_epsilon
            or yc + bh / 2.0 > 1.0 + boundary_epsilon
        ):
            warnings.append(f"Line {line_no}: box extends slightly outside [0, 1] image bounds.")

        if bw * bh < min_box_area:
            warnings.append(
                f"Line {line_no}: very small box area ({bw * bh:.6f}) for "
                f"class {cid} ({CLASS_ID_TO_NAME.get(cid, '?')})."
            )

        counts[cid] += 1
        box_count += 1

    target_present = any(cid in counts for cid in SAFESITE_TARGET_CLASS_IDS)
    return LabelValidationResult(
        label_path=str(label_path),
        valid=len(errors) == 0,
        box_count=box_count,
        class_counts=dict(sorted(counts.items())),
        target_class_present=target_present,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
