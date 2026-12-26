"""CLI pipeline for SafeSite AI Phase 8.2 real construction-media dataset preparation.

Subcommands:
- inventory       : Scan raw image/video directories, hash, run quality checks, write manifest.
- extract-frames  : Stream-extract sampled frames from raw videos with provenance metadata.
- validate-labels : Validate YOLO .txt annotations against best.pt's exact 12-class schema.
- split           : Compute leakage-free group train/val/test splits and dataset.yaml.
- report          : Compute dataset statistics, split-integrity audit, and readiness status.

Never fabricates media, annotations, detection accuracy, or model metrics.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .annotations import validate_yolo_label_file
from .hashing import compute_sha256, find_duplicates
from .quality import inspect_image_quality
from .schema import (
    CLASS_ID_TO_NAME,
    MANIFEST_COLUMNS,
    SAFESITE_TARGET_CLASS_IDS,
    SUPPORTED_IMAGE_EXTS,
    SUPPORTED_VIDEO_EXTS,
    render_dataset_yaml,
)
from .splits import assign_leakage_free_splits, verify_split_integrity
from .video_extract import extract_video_frames


def read_manifest(manifest_path: Path) -> list[dict[str, str]]:
    if not manifest_path.is_file():
        return []
    with manifest_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_manifest(manifest_path: Path, rows: list[dict[str, Any]]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in MANIFEST_COLUMNS})


def build_inventory(
    media_root: Path,
    *,
    labels_dir: Path | None = None,
    source_site: str = "",
    source_dataset: str = "",
    license_name: str = "",
    attribution: str = "",
    max_dhash_distance: int = 6,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Scan ``media_root`` for raw images/videos and build manifest rows + summary."""
    rows: list[dict[str, Any]] = []
    if media_root.exists():
        candidates = sorted(p for p in media_root.rglob("*") if p.is_file())
    else:
        candidates = []

    for path in candidates:
        ext = path.suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTS and ext not in SUPPORTED_VIDEO_EXTS:
            continue

        rel = path.relative_to(media_root).as_posix()
        sha = compute_sha256(path)
        size = path.stat().st_size

        if ext in SUPPORTED_IMAGE_EXTS:
            media_type = "image"
            quality = inspect_image_quality(path)
            label_file = ""
            ann_status = "unlabeled"
            box_count = ""
            target_present = ""

            if labels_dir is not None:
                candidate_label = labels_dir / f"{path.stem}.txt"
                if candidate_label.is_file():
                    val = validate_yolo_label_file(candidate_label)
                    label_file = candidate_label.as_posix()
                    ann_status = "labeled" if val.valid else "ambiguous"
                    box_count = str(val.box_count)
                    target_present = str(val.target_class_present).lower()

            rows.append(
                {
                    "media_id": f"img_{sha[:12]}",
                    "relative_path": rel,
                    "media_type": media_type,
                    "size_bytes": size,
                    "width": quality.width,
                    "height": quality.height,
                    "sha256": sha,
                    "dhash": quality.dhash,
                    "source_dataset": source_dataset,
                    "source_site": source_site,
                    "source_video_id": "",
                    "frame_index": "",
                    "timestamp_seconds": "",
                    "capture_date": "",
                    "license": license_name,
                    "attribution": attribution,
                    "consent_verified": "false",
                    "is_annotated_preview": "false",
                    "quality_ok": str(quality.quality_ok).lower(),
                    "quality_flags": ";".join(quality.flags),
                    "blur_laplacian": quality.blur_laplacian,
                    "brightness_mean": quality.brightness_mean,
                    "contrast_std": quality.contrast_std,
                    "label_path": label_file,
                    "annotation_status": ann_status,
                    "annotator": "",
                    "reviewer": "",
                    "reviewed_at_utc": "",
                    "box_count": box_count,
                    "target_class_present": target_present,
                    "split": "",
                    "split_group_key": "",
                    "notes": "",
                }
            )
        else:
            rows.append(
                {
                    "media_id": f"vid_{sha[:12]}",
                    "relative_path": rel,
                    "media_type": "video",
                    "size_bytes": size,
                    "width": "",
                    "height": "",
                    "sha256": sha,
                    "dhash": "",
                    "source_dataset": source_dataset,
                    "source_site": source_site,
                    "source_video_id": f"vid_{sha[:12]}",
                    "frame_index": "",
                    "timestamp_seconds": "",
                    "capture_date": "",
                    "license": license_name,
                    "attribution": attribution,
                    "consent_verified": "false",
                    "is_annotated_preview": "false",
                    "quality_ok": "",
                    "quality_flags": "",
                    "blur_laplacian": "",
                    "brightness_mean": "",
                    "contrast_std": "",
                    "label_path": "",
                    "annotation_status": "unlabeled",
                    "annotator": "",
                    "reviewer": "",
                    "reviewed_at_utc": "",
                    "box_count": "",
                    "target_class_present": "",
                    "split": "",
                    "split_group_key": "",
                    "notes": "Extract frames before image annotation.",
                }
            )

    summary = generate_readiness_report(rows, max_dhash_distance=max_dhash_distance)
    return rows, summary


def generate_readiness_report(
    rows: list[dict[str, Any]],
    *,
    labels_dir: Path | None = None,
    max_dhash_distance: int = 6,
) -> dict[str, Any]:
    """Compute truthful readiness status, quality metrics, class counts, and leak audit."""
    images = [r for r in rows if r.get("media_type") == "image"]
    videos = [r for r in rows if r.get("media_type") == "video"]
    raw_images = [
        r for r in images if str(r.get("is_annotated_preview", "false")).lower() != "true"
    ]

    dups = find_duplicates(raw_images, max_dhash_distance=max_dhash_distance)
    split_audit = verify_split_integrity(raw_images, max_dhash_distance=max_dhash_distance)

    quality_flags_counter: Counter[str] = Counter()
    quality_pass = 0
    for r in raw_images:
        if str(r.get("quality_ok", "")).lower() == "true":
            quality_pass += 1
        raw_flags = str(r.get("quality_flags", "")).strip()
        if raw_flags:
            for fl in raw_flags.split(";"):
                if fl.strip():
                    quality_flags_counter[fl.strip()] += 1

    ann_counter = Counter(str(r.get("annotation_status", "unlabeled")) for r in raw_images)
    missing_license = sum(1 for r in rows if not str(r.get("license", "")).strip())
    missing_site = sum(1 for r in raw_images if not str(r.get("source_site", "")).strip())

    class_instance_counts: dict[str, int] = {name: 0 for name in CLASS_ID_TO_NAME.values()}
    label_errors = 0
    labels_checked = 0
    for r in raw_images:
        lp_raw = str(r.get("label_path", "")).strip()
        if not lp_raw:
            continue
        lp = Path(lp_raw)
        if not lp.is_file() and labels_dir is not None:
            lp = labels_dir / lp.name
        if lp.is_file():
            labels_checked += 1
            res = validate_yolo_label_file(lp)
            if not res.valid:
                label_errors += 1
            for cid, cnt in res.class_counts.items():
                if cid in CLASS_ID_TO_NAME:
                    class_instance_counts[CLASS_ID_TO_NAME[cid]] += cnt

    blockers: list[str] = []
    if len(raw_images) == 0 and len(videos) == 0:
        status = "BLOCKED — REAL MEDIA REQUIRED"
        blockers.append("Zero raw unannotated construction-site images or videos found.")
    elif len(raw_images) == 0:
        status = "BLOCKED — EXTRACT FRAMES REQUIRED"
        blockers.append("Videos exist, but zero extracted raw image frames are registered.")
    else:
        if not split_audit["integrity_passed"]:
            blockers.append("Cross-split data leakage detected.")
        if missing_license > 0:
            blockers.append(f"{missing_license} item(s) lack license metadata.")
        if missing_site > 0:
            blockers.append(f"{missing_site} image(s) lack source_site provenance.")
        if label_errors > 0:
            blockers.append(f"{label_errors} label file(s) failed YOLO schema validation.")
        if ann_counter.get("reviewed", 0) == 0:
            blockers.append("Zero human-reviewed ground-truth annotations recorded.")
        if split_audit["split_counts"]["test"] == 0:
            blockers.append("Independent test split is empty.")
        status = "READY" if not blockers else "PARTIAL — ACTION REQUIRED"

    target_coverage = {
        CLASS_ID_TO_NAME[cid]: class_instance_counts[CLASS_ID_TO_NAME[cid]]
        for cid in SAFESITE_TARGET_CLASS_IDS
    }

    return {
        "generated_at_utc": datetime.now(tz=UTC).isoformat(),
        "readiness_status": status,
        "blockers": blockers,
        "media_counts": {
            "total_records": len(rows),
            "raw_images": len(raw_images),
            "annotated_previews_excluded": len(images) - len(raw_images),
            "videos": len(videos),
        },
        "quality_summary": {
            "quality_pass_count": quality_pass,
            "quality_flagged_count": len(raw_images) - quality_pass,
            "flag_counts": dict(sorted(quality_flags_counter.items())),
        },
        "duplicates": dups,
        "annotation_status_counts": dict(sorted(ann_counter.items())),
        "labels_checked": labels_checked,
        "label_validation_errors": label_errors,
        "class_instance_counts": class_instance_counts,
        "target_5_class_counts": target_coverage,
        "provenance": {
            "missing_license_count": missing_license,
            "missing_source_site_count": missing_site,
        },
        "split_integrity": split_audit,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dataset_prep",
        description="SafeSite AI Phase 8.2 real construction-media dataset preparation CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inv = sub.add_parser("inventory", help="Inventory raw media and write manifest + report.")
    p_inv.add_argument("--media-root", type=Path, required=True)
    p_inv.add_argument("--labels-dir", type=Path, default=None)
    p_inv.add_argument("--manifest-out", type=Path, required=True)
    p_inv.add_argument("--report-out", type=Path, required=True)
    p_inv.add_argument("--source-site", default="")
    p_inv.add_argument("--source-dataset", default="")
    p_inv.add_argument("--license", default="")
    p_inv.add_argument("--attribution", default="")
    p_inv.add_argument("--max-dhash-distance", type=int, default=6)

    p_ext = sub.add_parser("extract-frames", help="Extract sampled frames from a raw video.")
    p_ext.add_argument("--video", type=Path, required=True)
    p_ext.add_argument("--out-dir", type=Path, required=True)
    p_ext.add_argument("--source-video-id", default=None)
    p_ext.add_argument("--interval-seconds", type=float, default=2.0)
    p_ext.add_argument("--every-n-frames", type=int, default=None)
    p_ext.add_argument("--max-frames", type=int, default=None)

    p_val = sub.add_parser("validate-labels", help="Validate YOLO .txt files against best.pt.")
    p_val.add_argument("--labels-dir", type=Path, required=True)

    p_spl = sub.add_parser("split", help="Assign leakage-free train/val/test group splits.")
    p_spl.add_argument("--manifest", type=Path, required=True)
    p_spl.add_argument("--manifest-out", type=Path, required=True)
    p_spl.add_argument("--yaml-out", type=Path, default=None)
    p_spl.add_argument("--dataset-root", default=".")
    p_spl.add_argument("--train-ratio", type=float, default=0.70)
    p_spl.add_argument("--val-ratio", type=float, default=0.15)
    p_spl.add_argument("--test-ratio", type=float, default=0.15)
    p_spl.add_argument("--seed", type=int, default=42)
    p_spl.add_argument("--max-dhash-distance", type=int, default=6)

    p_rep = sub.add_parser("report", help="Generate readiness report from an existing manifest.")
    p_rep.add_argument("--manifest", type=Path, required=True)
    p_rep.add_argument("--report-out", type=Path, required=True)
    p_rep.add_argument("--labels-dir", type=Path, default=None)
    p_rep.add_argument("--max-dhash-distance", type=int, default=6)

    args = parser.parse_args(argv)

    if args.command == "inventory":
        rows, report = build_inventory(
            args.media_root,
            labels_dir=args.labels_dir,
            source_site=args.source_site,
            source_dataset=args.source_dataset,
            license_name=args.license,
            attribution=args.attribution,
            max_dhash_distance=args.max_dhash_distance,
        )
        write_manifest(args.manifest_out, rows)
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0

    if args.command == "extract-frames":
        res = extract_video_frames(
            args.video,
            args.out_dir,
            source_video_id=args.source_video_id,
            sample_interval_seconds=args.interval_seconds,
            every_n_frames=args.every_n_frames,
            max_frames=args.max_frames,
        )
        serializable = {k: v for k, v in res.items() if k != "frames"}
        print(json.dumps(serializable, indent=2))
        return 0

    if args.command == "validate-labels":
        files = sorted(args.labels_dir.glob("*.txt"))
        invalid = 0
        total_boxes = 0
        for lf in files:
            r = validate_yolo_label_file(lf)
            total_boxes += r.box_count
            if not r.valid:
                invalid += 1
                print(f"INVALID {lf.name}: {'; '.join(r.errors)}")
        print(
            json.dumps(
                {
                    "files_checked": len(files),
                    "invalid_files": invalid,
                    "total_boxes": total_boxes,
                },
                indent=2,
            )
        )
        return 1 if invalid > 0 else 0

    if args.command == "split":
        rows = read_manifest(args.manifest)
        updated = assign_leakage_free_splits(
            rows,
            train_ratio=args.train_ratio,
            val_ratio=args.val_ratio,
            test_ratio=args.test_ratio,
            seed=args.seed,
            max_dhash_distance=args.max_dhash_distance,
        )
        write_manifest(args.manifest_out, updated)
        if args.yaml_out is not None:
            args.yaml_out.parent.mkdir(parents=True, exist_ok=True)
            args.yaml_out.write_text(render_dataset_yaml(args.dataset_root), encoding="utf-8")
        audit = verify_split_integrity(updated, max_dhash_distance=args.max_dhash_distance)
        print(json.dumps(audit, indent=2))
        return 0 if audit["integrity_passed"] else 1

    if args.command == "report":
        rows = read_manifest(args.manifest)
        report = generate_readiness_report(
            rows,
            labels_dir=args.labels_dir,
            max_dhash_distance=args.max_dhash_distance,
        )
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
