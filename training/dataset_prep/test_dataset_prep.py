"""Unit tests for SafeSite AI Phase 8.2 dataset preparation toolkit.

All images, videos, and labels are generated transiently inside pytest tmp_path.
Zero files are written to training/dataset_work/, backend/storage/, or MongoDB.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.vision.detector import infer_model_capabilities

from training.dataset_prep.annotations import validate_yolo_label_file
from training.dataset_prep.hashing import (
    best_variant_hamming,
    compute_dhash,
    compute_dhash_variants,
    compute_sha256,
    find_duplicates,
    hamming_distance,
    safe_extract_zip,
    strip_letterbox_padding,
)
from training.dataset_prep.pipeline import build_inventory, main
from training.dataset_prep.quality import inspect_image_quality
from training.dataset_prep.schema import (
    CLASS_ID_TO_NAME,
    NUM_CLASSES,
    SAFESITE_TARGET_CLASS_IDS,
    render_dataset_yaml,
)
from training.dataset_prep.splits import (
    assign_leakage_free_splits,
    verify_split_integrity,
)
from training.dataset_prep.video_extract import extract_video_frames


def _make_textured_image(width: int = 640, height: int = 480, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = rng.integers(30, 220, size=(height, width, 3), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (width - 40, height - 40), (20, 140, 250), 6)
    cv2.line(img, (0, 0), (width, height), (255, 255, 255), 3)
    return img


def test_schema_matches_detector_aliases_and_best_pt_classes() -> None:
    assert NUM_CLASSES == 12
    assert CLASS_ID_TO_NAME[0] == "helmet"
    assert CLASS_ID_TO_NAME[2] == "vest"
    assert CLASS_ID_TO_NAME[5] == "Person"
    assert CLASS_ID_TO_NAME[6] == "no_helmet"
    assert CLASS_ID_TO_NAME[11] == "no_vest"
    assert SAFESITE_TARGET_CLASS_IDS == (0, 2, 5, 6, 11)

    ordered = [CLASS_ID_TO_NAME[i] for i in range(NUM_CLASSES)]
    caps = infer_model_capabilities(ordered)
    assert caps.supports_person is True
    assert caps.can_validate_helmet is True
    assert caps.can_validate_vest is True

    yaml_text = render_dataset_yaml("./my_data")
    assert "nc: 12" in yaml_text
    assert "5: Person" in yaml_text
    assert "11: no_vest" in yaml_text


def test_hashing_and_duplicate_detection(tmp_path: Path) -> None:
    img_a = _make_textured_image(seed=10)
    path_a1 = tmp_path / "a1.png"
    path_a2 = tmp_path / "a2.png"
    cv2.imwrite(str(path_a1), img_a)
    cv2.imwrite(str(path_a2), img_a)

    # Slight brightness tweak -> different SHA-256, near-identical dHash
    img_near = np.clip(img_a.astype(np.int16) + 2, 0, 255).astype(np.uint8)
    path_near = tmp_path / "a_near.png"
    cv2.imwrite(str(path_near), img_near)

    sha_1 = compute_sha256(path_a1)
    sha_2 = compute_sha256(path_a2)
    sha_n = compute_sha256(path_near)
    assert sha_1 == sha_2
    assert sha_1 != sha_n

    d1 = compute_dhash(cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY))
    dn = compute_dhash(cv2.cvtColor(img_near, cv2.COLOR_BGR2GRAY))
    assert hamming_distance(d1, dn) <= 6

    dups = find_duplicates(
        [
            {"media_id": "m1", "sha256": sha_1, "dhash": d1},
            {"media_id": "m2", "sha256": sha_2, "dhash": d1},
            {"media_id": "m3", "sha256": sha_n, "dhash": dn},
        ],
        max_dhash_distance=6,
    )
    assert dups["exact_duplicate_count"] == 1
    assert len(dups["near_duplicate_pairs"]) == 3


def test_image_quality_checks_flag_defects(tmp_path: Path) -> None:
    good = tmp_path / "good.png"
    cv2.imwrite(str(good), _make_textured_image(640, 480, seed=7))
    res_good = inspect_image_quality(good)
    assert res_good.quality_ok is True
    assert res_good.flags == ()

    low_dark_blur = tmp_path / "bad.png"
    cv2.imwrite(str(low_dark_blur), np.full((120, 160, 3), 5, dtype=np.uint8))
    res_bad = inspect_image_quality(low_dark_blur)
    assert res_bad.quality_ok is False
    assert "LOW_RESOLUTION" in res_bad.flags
    assert "BLURRY" in res_bad.flags
    assert "TOO_DARK" in res_bad.flags
    assert "LOW_CONTRAST" in res_bad.flags

    corrupt = tmp_path / "corrupt.jpg"
    corrupt.write_bytes(b"not-a-jpeg-payload")
    res_corrupt = inspect_image_quality(corrupt)
    assert res_corrupt.quality_ok is False
    assert res_corrupt.flags == ("CORRUPT_OR_UNREADABLE",)


def test_video_frame_extraction(tmp_path: Path) -> None:
    video_path = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"MJPG"), 5.0, (320, 240))
    assert writer.isOpened()
    try:
        for i in range(10):
            frame = _make_textured_image(320, 240, seed=100 + i)
            writer.write(frame)
    finally:
        writer.release()

    out_dir = tmp_path / "frames"
    result = extract_video_frames(
        video_path,
        out_dir,
        source_video_id="siteX_clip1",
        every_n_frames=3,
        max_frames=3,
    )
    assert result["source_video_id"] == "siteX_clip1"
    assert result["extracted_count"] == 3
    assert len(list(out_dir.glob("*.jpg"))) == 3
    assert result["frames"][0].frame_index == 0
    assert result["frames"][1].frame_index == 3


def test_yolo_label_validation(tmp_path: Path) -> None:
    good = tmp_path / "good.txt"
    good.write_text(
        "5 0.5 0.5 0.4 0.8\n0 0.5 0.2 0.15 0.12\n11 0.5 0.45 0.2 0.25\n",
        encoding="utf-8",
    )
    res_good = validate_yolo_label_file(good)
    assert res_good.valid is True
    assert res_good.box_count == 3
    assert res_good.target_class_present is True
    assert res_good.class_counts == {0: 1, 5: 1, 11: 1}

    bad = tmp_path / "bad.txt"
    bad.write_text(
        "12 0.5 0.5 0.2 0.2\n5 1.2 0.5 0.2 0.2\n0 0.5 0.5 0.0 0.2\n2 nan 0.5 0.2 0.2\n",
        encoding="utf-8",
    )
    res_bad = validate_yolo_label_file(bad)
    assert res_bad.valid is False
    assert len(res_bad.errors) == 4


def test_leakage_free_splits_and_leak_detection() -> None:
    records = [
        {"media_id": "s1_v1_f0", "sha256": "a1", "dhash": "0000000000000000", "source_site": "S1", "source_video_id": "V1"},
        {"media_id": "s1_v1_f1", "sha256": "a2", "dhash": "0000000000000001", "source_site": "S1", "source_video_id": "V1"},
        {"media_id": "s2_v2_f0", "sha256": "b1", "dhash": "ffff000000000000", "source_site": "S2", "source_video_id": "V2"},
        {"media_id": "s3_v3_f0", "sha256": "c1", "dhash": "0000ffff00000000", "source_site": "S3", "source_video_id": "V3"},
        {"media_id": "s4_v4_f0", "sha256": "d1", "dhash": "00000000ffff0000", "source_site": "S4", "source_video_id": "V4"},
        {"media_id": "s5_v5_f0", "sha256": "e1", "dhash": "000000000000ffff", "source_site": "S5", "source_video_id": "V5"},
        {"media_id": "s6_v6_f0", "sha256": "f1", "dhash": "f0f0f0f00f0f0f0f", "source_site": "S6", "source_video_id": "V6"},
    ]
    split_rows = assign_leakage_free_splits(records, seed=42)
    # Frames from S1/V1 must land in the exact same split.
    assert split_rows[0]["split"] == split_rows[1]["split"]
    audit_clean = verify_split_integrity(split_rows)
    assert audit_clean["integrity_passed"] is True

    # Force intentional cross-split contamination and confirm detector catches all 4 leak classes.
    leaked = [dict(r) for r in split_rows]
    leaked[0]["split"] = "train"
    leaked[1]["split"] = "test"
    leaked[1]["sha256"] = leaked[0]["sha256"]
    audit_bad = verify_split_integrity(leaked)
    assert audit_bad["integrity_passed"] is False
    assert len(audit_bad["exact_sha256_leaks"]) == 1
    assert len(audit_bad["near_duplicate_phash_leaks"]) >= 1
    assert len(audit_bad["same_video_leaks"]) == 1
    assert len(audit_bad["same_site_leaks"]) == 1


def test_empty_media_root_reports_blocked_real_media_required(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_media"
    empty_dir.mkdir()
    rows, report = build_inventory(empty_dir)
    assert rows == []
    assert report["readiness_status"] == "BLOCKED — REAL MEDIA REQUIRED"
    assert report["media_counts"]["raw_images"] == 0
    assert report["media_counts"]["videos"] == 0

    manifest_out = tmp_path / "manifest.csv"
    report_out = tmp_path / "report.json"
    rc = main(
        [
            "inventory",
            "--media-root",
            str(empty_dir),
            "--manifest-out",
            str(manifest_out),
            "--report-out",
            str(report_out),
        ]
    )
    assert rc == 0
    loaded = json.loads(report_out.read_text(encoding="utf-8"))
    assert loaded["readiness_status"] == "BLOCKED — REAL MEDIA REQUIRED"


def test_letterbox_stripping_and_flip_dhash_matching(tmp_path: Path) -> None:
    base = _make_textured_image(width=640, height=360, seed=42)
    raw_path = tmp_path / "raw.png"
    cv2.imwrite(str(raw_path), base)

    # Create a 640x640 white-letterboxed AND horizontally flipped copy.
    flipped = cv2.flip(base, 1)
    canvas = np.full((640, 640, 3), 255, dtype=np.uint8)
    canvas[140:500, 0:640] = flipped
    lb_path = tmp_path / "letterboxed_flip.png"
    cv2.imwrite(str(lb_path), canvas)

    cropped, was_cropped = strip_letterbox_padding(cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY))
    assert was_cropped is True
    assert cropped.shape[0] == 360
    assert cropped.shape[1] == 640

    v_raw = compute_dhash_variants(raw_path)
    v_lb = compute_dhash_variants(lb_path)
    assert v_raw is not None and v_lb is not None
    dist, mode = best_variant_hamming(v_raw, v_lb)
    assert dist <= 2
    assert "flipped" in mode


def test_safe_extract_zip_blocks_path_traversal(tmp_path: Path) -> None:
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("sub/hello.txt", "safe")
    extracted = safe_extract_zip(good_zip, tmp_path / "out_good")
    assert len(extracted) == 1
    assert (tmp_path / "out_good" / "sub" / "hello.txt").read_text(encoding="utf-8") == "safe"

    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "nope")
    with pytest.raises(ValueError, match="Unsafe zip member path blocked"):
        safe_extract_zip(evil_zip, tmp_path / "out_evil")
