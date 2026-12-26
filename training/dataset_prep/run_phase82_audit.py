"""Inventory, parity verification, and letterbox+flip-aware deduplication audit (Phase 8.2).

Reads extracted datasets strictly read-only (never alters images or labels) and writes
SHA-256 / 64-bit dHash manifests and duplicate lists under training/dataset_work/manifests/.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from training.dataset_prep.annotations import validate_yolo_label_file
from training.dataset_prep.hashing import (
    compute_dhash,
    compute_sha256,
    strip_letterbox_padding,
)
from training.dataset_prep.schema import SUPPORTED_IMAGE_EXTS

WORK_DIR = REPO_ROOT / "training" / "dataset_work"
REF_EXTRACT = WORK_DIR / "reference_train" / "extracted"
EXT_DIR = WORK_DIR / "external_candidate" / "vincent_ppe_detection"
MANIFEST_DIR = WORK_DIR / "manifests"
P65_ARTIFACT_DIR = Path(
    r"C:\Users\vamsi\.gemini\antigravity\brain\3e09193d-a4ea-42ee-a59a-990b2c7d5e4c\scratch\p65_artifact"
)

ULTRALYTICS_NAMES: dict[int, str] = {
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

VINCENT_NAMES: dict[int, str] = {
    0: "helmet",
    1: "no-helmet",
    2: "no-vest",
    3: "person",
    4: "vest",
}

VINCENT_TO_SAFESITE: dict[int, tuple[str, int]] = {
    0: ("helmet", 0),
    1: ("no_helmet", 6),
    2: ("no_vest", 11),
    3: ("Person", 5),
    4: ("vest", 2),
}


def _find_ultralytics_root(extract_dir: Path) -> Path:
    for candidate in (extract_dir, extract_dir / "construction-ppe"):
        if (candidate / "images" / "train").is_dir():
            return candidate
    for p in extract_dir.rglob("train"):
        if p.is_dir() and p.parent.name == "images":
            return p.parent.parent
    raise FileNotFoundError(f"Could not locate images/train inside {extract_dir}")


def _fast_best_hamming(a: dict[str, Any], b: dict[str, Any]) -> tuple[int, str]:
    a_r, a_c = a["_ir"], a["_ic"]
    b_r, b_c, b_rf, b_cf = b["_ir"], b["_ic"], b["_irf"], b["_icf"]
    candidates = (
        ((a_r ^ b_r).bit_count(), "raw_vs_raw"),
        ((a_r ^ b_c).bit_count(), "raw_vs_cropped"),
        ((a_r ^ b_rf).bit_count(), "raw_vs_raw_flip (flipped)"),
        ((a_r ^ b_cf).bit_count(), "raw_vs_cropped_flip (flipped)"),
        ((a_c ^ b_r).bit_count(), "cropped_vs_raw"),
        ((a_c ^ b_c).bit_count(), "cropped_vs_cropped"),
        ((a_c ^ b_rf).bit_count(), "cropped_vs_raw_flip (flipped)"),
        ((a_c ^ b_cf).bit_count(), "cropped_vs_cropped_flip (flipped)"),
    )
    return min(candidates, key=lambda x: x[0])


def _inspect_gray_once(img_path: Path) -> dict[str, Any]:
    gray = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    if gray is None or gray.size == 0 or gray.ndim != 2:
        return {
            "width": 0,
            "height": 0,
            "cropped_width": 0,
            "cropped_height": 0,
            "letterbox_cropped": False,
            "dhash_raw": "",
            "dhash_cropped": "",
            "dhash_raw_flip": "",
            "dhash_cropped_flip": "",
            "blur": 0.0,
            "brightness": 0.0,
            "contrast": 0.0,
            "quality_ok": False,
            "flags": ("CORRUPT_OR_UNREADABLE",),
        }

    h, w = gray.shape
    cropped, was_cropped = strip_letterbox_padding(gray)
    ch, cw = cropped.shape
    # Downscale giant images slightly solely for Laplacian variance check if > 1600px wide?
    # Keep exact native dimensions for reproducible metrics matching quality.py.
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    flags: list[str] = []
    if w < 320 or h < 240:
        flags.append("LOW_RESOLUTION")
    if blur < 40.0:
        flags.append("BLURRY")
    if brightness < 25.0:
        flags.append("TOO_DARK")
    elif brightness > 235.0:
        flags.append("OVEREXPOSED")
    if contrast < 12.0:
        flags.append("LOW_CONTRAST")
    ratio = max(w / max(h, 1), h / max(w, 1))
    if ratio > 3.5:
        flags.append("EXTREME_ASPECT_RATIO")

    return {
        "width": int(w),
        "height": int(h),
        "cropped_width": int(cw),
        "cropped_height": int(ch),
        "letterbox_cropped": was_cropped,
        "dhash_raw": compute_dhash(gray),
        "dhash_cropped": compute_dhash(cropped),
        "dhash_raw_flip": compute_dhash(cv2.flip(gray, 1)),
        "dhash_cropped_flip": compute_dhash(cv2.flip(cropped, 1)),
        "blur": round(blur, 2),
        "brightness": round(brightness, 2),
        "contrast": round(contrast, 2),
        "quality_ok": len(flags) == 0,
        "flags": tuple(flags),
    }


def _audit_split(
    *,
    dataset_label: str,
    split_name: str,
    img_dir: Path,
    lbl_dir: Path,
    class_names: dict[int, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    images = sorted(
        p for p in img_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTS
    )
    labels = sorted(lbl_dir.rglob("*.txt")) if lbl_dir.is_dir() else []
    lbl_map = {p.stem: p for p in labels}
    img_stems = {p.stem for p in images}

    records: list[dict[str, Any]] = []
    class_counts: Counter[str] = Counter()
    imgs_with_class: Counter[str] = Counter()
    missing_labels = 0
    empty_labels = 0
    invalid_labels = 0
    total_boxes = 0
    quality_pass = 0
    quality_flags: Counter[str] = Counter()
    letterbox_count = 0
    dim_counter: Counter[str] = Counter()
    label_errors_sample: list[str] = []

    print(f"Auditing {dataset_label}/{split_name}: {len(images)} images...", flush=True)
    for idx, img_path in enumerate(images, start=1):
        if idx % 100 == 0 or idx == len(images):
            print(f"  {dataset_label}/{split_name}: {idx}/{len(images)}", flush=True)
        sha = compute_sha256(img_path)
        size = img_path.stat().st_size
        info = _inspect_gray_once(img_path)
        if info["quality_ok"]:
            quality_pass += 1
        for fl in info["flags"]:
            quality_flags[fl] += 1

        w, h = info["width"], info["height"]
        cw, ch = info["cropped_width"], info["cropped_height"]
        cropped = info["letterbox_cropped"]
        dr, dc = info["dhash_raw"], info["dhash_cropped"]
        drf, dcf = info["dhash_raw_flip"], info["dhash_cropped_flip"]
        if w > 0:
            dim_counter[f"{w}x{h}"] += 1
        if cropped:
            letterbox_count += 1

        lbl_path = lbl_map.get(img_path.stem)
        box_count = 0
        lbl_status = "missing"
        if lbl_path is None:
            missing_labels += 1
        else:
            val = validate_yolo_label_file(lbl_path, num_classes=len(class_names))
            if not val.valid:
                invalid_labels += 1
                lbl_status = "invalid"
                if len(label_errors_sample) < 10:
                    label_errors_sample.append(f"{lbl_path.name}: {'; '.join(val.errors[:2])}")
            elif val.box_count == 0:
                empty_labels += 1
                lbl_status = "empty"
            else:
                lbl_status = "valid"
                box_count = val.box_count
                total_boxes += val.box_count
                for cid, cnt in val.class_counts.items():
                    cname = class_names.get(cid, f"id_{cid}")
                    class_counts[cname] += cnt
                    imgs_with_class[cname] += 1

        records.append(
            {
                "dataset": dataset_label,
                "split": split_name,
                "filename": img_path.name,
                "stem": img_path.stem,
                "relative_path": img_path.relative_to(WORK_DIR).as_posix(),
                "size_bytes": size,
                "width": w,
                "height": h,
                "cropped_width": cw,
                "cropped_height": ch,
                "letterbox_cropped": str(cropped).lower(),
                "sha256": sha,
                "dhash_raw": dr,
                "dhash_cropped": dc,
                "dhash_raw_flip": drf,
                "dhash_cropped_flip": dcf,
                "quality_ok": str(info["quality_ok"]).lower(),
                "quality_flags": ";".join(info["flags"]),
                "blur_laplacian": info["blur"],
                "brightness_mean": info["brightness"],
                "contrast_std": info["contrast"],
                "label_status": lbl_status,
                "box_count": box_count,
                "_ir": int(dr, 16) if dr else 0,
                "_ic": int(dc, 16) if dc else 0,
                "_irf": int(drf, 16) if drf else 0,
                "_icf": int(dcf, 16) if dcf else 0,
            }
        )

    orphan_labels = sorted(stem for stem in lbl_map if stem not in img_stems)
    summary = {
        "dataset": dataset_label,
        "split": split_name,
        "image_count": len(images),
        "label_file_count": len(labels),
        "missing_labels": missing_labels,
        "orphan_labels": len(orphan_labels),
        "orphan_label_sample": orphan_labels[:10],
        "empty_labels": empty_labels,
        "invalid_labels": invalid_labels,
        "label_errors_sample": label_errors_sample,
        "total_boxes": total_boxes,
        "class_instance_counts": {class_names[i]: class_counts[class_names[i]] for i in sorted(class_names)},
        "images_containing_class": {class_names[i]: imgs_with_class[class_names[i]] for i in sorted(class_names)},
        "quality_pass_count": quality_pass,
        "quality_flagged_count": len(images) - quality_pass,
        "quality_flag_counts": dict(sorted(quality_flags.items())),
        "letterbox_cropped_count": letterbox_count,
        "top_dimensions": dim_counter.most_common(8),
    }
    return records, summary


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _find_internal_dups(
    records: list[dict[str, Any]],
    *,
    strong_thresh: int = 6,
    borderline_thresh: int = 10,
) -> dict[str, Any]:
    by_sha: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r["sha256"]:
            by_sha[r["sha256"]].append(r)

    exact_groups: list[dict[str, Any]] = []
    cross_split_exact = 0
    for sha, grp in by_sha.items():
        if len(grp) > 1:
            splits = sorted({g["split"] for g in grp})
            if len(splits) > 1:
                cross_split_exact += 1
            exact_groups.append(
                {
                    "sha256": sha,
                    "count": len(grp),
                    "splits": splits,
                    "files": [f"{g['split']}/{g['filename']}" for g in grp],
                }
            )

    strong_pairs: list[dict[str, Any]] = []
    borderline_pairs: list[dict[str, Any]] = []
    cross_split_strong = 0
    cross_split_borderline = 0
    for i in range(len(records)):
        ra = records[i]
        if not ra["dhash_raw"]:
            continue
        for j in range(i + 1, len(records)):
            rb = records[j]
            if not rb["dhash_raw"]:
                continue
            if ra["sha256"] == rb["sha256"]:
                continue
            dist, mode = _fast_best_hamming(ra, rb)
            if dist <= borderline_thresh:
                entry = {
                    "dataset": ra["dataset"],
                    "file_a": f"{ra['split']}/{ra['filename']}",
                    "file_b": f"{rb['split']}/{rb['filename']}",
                    "cross_split": ra["split"] != rb["split"],
                    "hamming_distance": dist,
                    "match_mode": mode,
                }
                if dist <= strong_thresh:
                    strong_pairs.append(entry)
                    if entry["cross_split"]:
                        cross_split_strong += 1
                else:
                    borderline_pairs.append(entry)
                    if entry["cross_split"]:
                        cross_split_borderline += 1

    return {
        "exact_duplicate_groups": exact_groups,
        "exact_duplicate_group_count": len(exact_groups),
        "exact_duplicate_extra_files": sum(g["count"] - 1 for g in exact_groups),
        "cross_split_exact_groups": cross_split_exact,
        "strong_near_dup_pairs": strong_pairs,
        "strong_near_dup_count": len(strong_pairs),
        "cross_split_strong_near_dups": cross_split_strong,
        "borderline_pairs": borderline_pairs,
        "borderline_count": len(borderline_pairs),
        "cross_split_borderline": cross_split_borderline,
    }


def _check_cross_dataset(
    ext_records: list[dict[str, Any]],
    ref_records: list[dict[str, Any]],
    *,
    strong_thresh: int = 6,
    borderline_thresh: int = 10,
) -> dict[str, Any]:
    ref_by_sha: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in ref_records:
        ref_by_sha[r["sha256"]].append(r)

    exact_matches: list[dict[str, Any]] = []
    strong_matches: list[dict[str, Any]] = []
    borderline_matches: list[dict[str, Any]] = []
    best_per_ext: list[dict[str, Any]] = []

    for ext in ext_records:
        sha_hits = ref_by_sha.get(ext["sha256"], [])
        if sha_hits:
            for ref in sha_hits:
                exact_matches.append(
                    {
                        "ext_file": f"{ext['split']}/{ext['filename']}",
                        "ref_file": f"{ref['split']}/{ref['filename']}",
                        "sha256": ext["sha256"],
                        "match_type": "EXACT_SHA256",
                    }
                )
        if not ext["dhash_raw"]:
            continue

        min_dist = 999
        min_ref = None
        min_mode = ""
        for ref in ref_records:
            if not ref["dhash_raw"]:
                continue
            d, mode = _fast_best_hamming(ext, ref)
            if d < min_dist:
                min_dist = d
                min_ref = ref
                min_mode = mode
            if ext["sha256"] != ref["sha256"]:
                if d <= strong_thresh:
                    strong_matches.append(
                        {
                            "ext_file": f"{ext['split']}/{ext['filename']}",
                            "ref_file": f"{ref['split']}/{ref['filename']}",
                            "hamming_distance": d,
                            "match_mode": mode,
                            "match_type": "STRONG_NEAR_DUP",
                        }
                    )
                elif d <= borderline_thresh:
                    borderline_matches.append(
                        {
                            "ext_file": f"{ext['split']}/{ext['filename']}",
                            "ref_file": f"{ref['split']}/{ref['filename']}",
                            "hamming_distance": d,
                            "match_mode": mode,
                            "match_type": "BORDERLINE_REVIEW",
                        }
                    )

        if min_ref is not None:
            best_per_ext.append(
                {
                    "ext_file": f"{ext['split']}/{ext['filename']}",
                    "closest_ref_file": f"{min_ref['split']}/{min_ref['filename']}",
                    "min_hamming_distance": min_dist,
                    "match_mode": min_mode,
                }
            )

    best_per_ext.sort(key=lambda x: x["min_hamming_distance"])
    affected_ext_exact = {m["ext_file"] for m in exact_matches}
    affected_ext_strong = {m["ext_file"] for m in strong_matches}
    affected_ext_border = {m["ext_file"] for m in borderline_matches}

    return {
        "thresholds": {"strong_le": strong_thresh, "borderline_range": [strong_thresh + 1, borderline_thresh]},
        "exact_sha256_matches": exact_matches,
        "exact_sha256_match_pairs": len(exact_matches),
        "exact_sha256_affected_ext_images": len(affected_ext_exact),
        "strong_near_dup_matches": strong_matches,
        "strong_near_dup_pairs": len(strong_matches),
        "strong_near_dup_affected_ext_images": len(affected_ext_strong),
        "borderline_matches": borderline_matches,
        "borderline_pairs": len(borderline_matches),
        "borderline_affected_ext_images": len(affected_ext_border),
        "closest_15_pairs": best_per_ext[:15],
        "unique_ext_contaminated_exact_or_strong": len(affected_ext_exact | affected_ext_strong),
        "unique_ext_borderline_only": len(affected_ext_border - affected_ext_exact - affected_ext_strong),
    }


def _check_p65_preview_stem_parity(ref_records: list[dict[str, Any]]) -> dict[str, Any]:
    val_stems = {r["stem"] for r in ref_records if r["split"] == "val"}
    train_stems = {r["stem"] for r in ref_records if r["split"] == "train"}
    preview_stems: list[str] = []
    for sub, prefix in (("error_review", "err_"), ("sample_predictions", "pred_")):
        d = P65_ARTIFACT_DIR / sub
        if d.is_dir():
            for p in sorted(d.glob("*.jpg")):
                stem = p.stem.removeprefix(prefix)
                preview_stems.append(stem)
    unique_previews = sorted(set(preview_stems))
    in_val = sorted(s for s in unique_previews if s in val_stems)
    in_train = sorted(s for s in unique_previews if s in train_stems)
    missing = sorted(s for s in unique_previews if s not in val_stems and s not in train_stems)
    return {
        "p65_preview_unique_stems": len(unique_previews),
        "matched_in_recovered_val": len(in_val),
        "matched_in_recovered_train": len(in_train),
        "not_found_in_recovered": missing,
        "matched_val_stems": in_val,
    }


def main() -> int:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    ref_root = _find_ultralytics_root(REF_EXTRACT)
    print(f"Ultralytics root: {ref_root}", flush=True)

    ref_train_rec, ref_train_sum = _audit_split(
        dataset_label="ultralytics_construction_ppe",
        split_name="train",
        img_dir=ref_root / "images" / "train",
        lbl_dir=ref_root / "labels" / "train",
        class_names=ULTRALYTICS_NAMES,
    )
    ref_val_rec, ref_val_sum = _audit_split(
        dataset_label="ultralytics_construction_ppe",
        split_name="val",
        img_dir=ref_root / "images" / "val",
        lbl_dir=ref_root / "labels" / "val",
        class_names=ULTRALYTICS_NAMES,
    )
    ref_records = ref_train_rec + ref_val_rec

    ext_val_rec, ext_val_sum = _audit_split(
        dataset_label="vincent_ppe_detection",
        split_name="valid",
        img_dir=EXT_DIR / "valid" / "images",
        lbl_dir=EXT_DIR / "valid" / "labels",
        class_names=VINCENT_NAMES,
    )
    ext_test_rec, ext_test_sum = _audit_split(
        dataset_label="vincent_ppe_detection",
        split_name="test",
        img_dir=EXT_DIR / "test" / "images",
        lbl_dir=EXT_DIR / "test" / "labels",
        class_names=VINCENT_NAMES,
    )
    ext_records = ext_val_rec + ext_test_rec

    manifest_fields = [k for k in ref_records[0] if not k.startswith("_")] if ref_records else []
    _write_csv(MANIFEST_DIR / "reference_train_hashes.csv", ref_records, manifest_fields)
    _write_csv(MANIFEST_DIR / "external_candidate_hashes.csv", ext_records, manifest_fields)

    print("Running intra-dataset duplicate checks...", flush=True)
    ref_internal = _find_internal_dups(ref_records)
    ext_internal = _find_internal_dups(ext_records)

    print("Running cross-dataset deduplication (SHA-256 + letterbox-cropped + flip dHash)...", flush=True)
    cross = _check_cross_dataset(ext_records, ref_records)

    parity = _check_p65_preview_stem_parity(ref_records)

    # Save exact JSON lists for duplicates & near-duplicates (gitignored).
    (MANIFEST_DIR / "duplicate_lists.json").write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(tz=UTC).isoformat(),
                "cross_dataset": cross,
                "reference_internal": ref_internal,
                "external_internal": ext_internal,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Write flat CSV of flagged cross-dataset and external-internal matches for manual QA.
    review_rows: list[dict[str, Any]] = []
    for m in cross["exact_sha256_matches"]:
        review_rows.append(
            {
                "scope": "cross_dataset",
                "match_type": m["match_type"],
                "file_a": m["ext_file"],
                "file_b": m["ref_file"],
                "hamming_distance": 0,
                "match_mode": "sha256_exact",
            }
        )
    for m in cross["strong_near_dup_matches"]:
        review_rows.append(
            {
                "scope": "cross_dataset",
                "match_type": m["match_type"],
                "file_a": m["ext_file"],
                "file_b": m["ref_file"],
                "hamming_distance": m["hamming_distance"],
                "match_mode": m["match_mode"],
            }
        )
    for m in cross["borderline_matches"]:
        review_rows.append(
            {
                "scope": "cross_dataset",
                "match_type": m["match_type"],
                "file_a": m["ext_file"],
                "file_b": m["ref_file"],
                "hamming_distance": m["hamming_distance"],
                "match_mode": m["match_mode"],
            }
        )
    for g in ext_internal["exact_duplicate_groups"]:
        review_rows.append(
            {
                "scope": "external_internal",
                "match_type": "EXACT_SHA256_CROSS_SPLIT" if len(g["splits"]) > 1 else "EXACT_SHA256_SAME_SPLIT",
                "file_a": g["files"][0],
                "file_b": "; ".join(g["files"][1:]),
                "hamming_distance": 0,
                "match_mode": "sha256_exact",
            }
        )
    for p in ext_internal["strong_near_dup_pairs"]:
        review_rows.append(
            {
                "scope": "external_internal",
                "match_type": "STRONG_NEAR_DUP_CROSS_SPLIT" if p["cross_split"] else "STRONG_NEAR_DUP_SAME_SPLIT",
                "file_a": p["file_a"],
                "file_b": p["file_b"],
                "hamming_distance": p["hamming_distance"],
                "match_mode": p["match_mode"],
            }
        )
    for p in ext_internal["borderline_pairs"]:
        review_rows.append(
            {
                "scope": "external_internal",
                "match_type": "BORDERLINE_CROSS_SPLIT" if p["cross_split"] else "BORDERLINE_SAME_SPLIT",
                "file_a": p["file_a"],
                "file_b": p["file_b"],
                "hamming_distance": p["hamming_distance"],
                "match_mode": p["match_mode"],
            }
        )
    _write_csv(
        MANIFEST_DIR / "duplicate_review_queue.csv",
        review_rows,
        ["scope", "match_type", "file_a", "file_b", "hamming_distance", "match_mode"],
    )

    summary = {
        "generated_at_utc": datetime.now(tz=UTC).isoformat(),
        "reference_root": ref_root.relative_to(WORK_DIR).as_posix(),
        "reference_splits": [ref_train_sum, ref_val_sum],
        "external_splits": [ext_val_sum, ext_test_sum],
        "p65_preview_stem_parity": parity,
        "cross_dataset_summary": {k: v for k, v in cross.items() if k not in ("strong_near_dup_matches", "borderline_matches")},
        "reference_internal_summary": {
            "exact_duplicate_group_count": ref_internal["exact_duplicate_group_count"],
            "exact_duplicate_extra_files": ref_internal["exact_duplicate_extra_files"],
            "cross_split_exact_groups": ref_internal["cross_split_exact_groups"],
            "strong_near_dup_count": ref_internal["strong_near_dup_count"],
            "cross_split_strong_near_dups": ref_internal["cross_split_strong_near_dups"],
            "borderline_count": ref_internal["borderline_count"],
            "cross_split_borderline": ref_internal["cross_split_borderline"],
        },
        "external_internal_summary": {
            "exact_duplicate_group_count": ext_internal["exact_duplicate_group_count"],
            "exact_duplicate_extra_files": ext_internal["exact_duplicate_extra_files"],
            "cross_split_exact_groups": ext_internal["cross_split_exact_groups"],
            "strong_near_dup_count": ext_internal["strong_near_dup_count"],
            "cross_split_strong_near_dups": ext_internal["cross_split_strong_near_dups"],
            "borderline_count": ext_internal["borderline_count"],
            "cross_split_borderline": ext_internal["cross_split_borderline"],
        },
    }
    (MANIFEST_DIR / "audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
