"""Synthetic-only tests for Phase 8.2.11 zero-Docker pilot tooling.

Strictly uses temporary directories, synthetic OpenCV images/videos, and mock
worker responses. Never accesses VeraCrypt V:\\ / W:\\, real worker footage,
best.pt, MongoDB, or .env files.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest

PREP_DIR = Path(__file__).resolve().parent
REPO_ROOT = PREP_DIR.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from training.dataset_prep import local_annotator as la
from training.dataset_prep import run_pilot_eval as rpe
from training.dataset_prep.annotations import validate_yolo_label_file
from training.dataset_prep.hashing import compute_dhash_variants, compute_sha256
from training.dataset_prep.schema import CLASS_ID_TO_NAME


def _write_synthetic_image(path: Path, *, width: int = 320, height: int = 240, seed: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    img = rng.integers(30, 220, size=(height, width, 3), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (140, 200), (20, 140, 240), 2)
    ok = cv2.imwrite(str(path), img)
    assert ok, f"Failed to write synthetic image {path}"


def _write_synthetic_video(path: Path, *, frame_count: int = 6, fps: float = 2.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    try:
        assert writer.isOpened()
        for i in range(frame_count):
            frame = np.full((240, 320, 3), (i * 25) % 255, dtype=np.uint8)
            cv2.putText(frame, f"F{i}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
            writer.write(frame)
    finally:
        writer.release()


def _http_request(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


class _MockPilotWorker:
    """Deterministic mock matching VisionWorkerClient output schema (never loads best.pt)."""

    def __init__(
        self,
        *,
        image_dets: dict[str, list[dict[str, Any]]],
        video_frames: dict[str, list[dict[str, Any]]],
    ) -> None:
        self._image_dets = image_dets
        self._video_frames = video_frames
        self.shutdown_called = False
        self._caps = {
            "class_names": list(CLASS_ID_TO_NAME.values()),
            "supports_person": True,
            "supports_helmet": True,
            "supports_no_helmet": True,
            "supports_vest": True,
            "supports_no_vest": True,
        }

    def detect_image(self, *, image_path: Path, **_: Any) -> dict[str, Any]:
        return {
            "model_name": "mock_worker",
            "model_architecture": "mock",
            "device": "cpu",
            "imgsz": 640,
            "image_width": 320,
            "image_height": 240,
            "detections": self._image_dets.get(image_path.name, []),
            "capabilities": self._caps,
            "latency_ms": 12.5,
            "model_load_ms": 0.0,
        }

    def process_video(self, *, video_path: Path, **_: Any) -> dict[str, Any]:
        frames = self._video_frames.get(video_path.name, [])
        return {
            "model_name": "mock_worker",
            "model_architecture": "mock",
            "device": "cpu",
            "tracker": "bytetrack.yaml",
            "imgsz": 640,
            "capabilities": self._caps,
            "sampled_frames": len(frames),
            "detections_recorded": sum(len(f.get("detections", [])) for f in frames),
            "frames": frames,
            "stats": {
                "inference_ms": 50.0,
                "total_ms": 65.0,
                "model_load_ms": 0.0,
            },
        }

    def shutdown(self) -> None:
        self.shutdown_called = True


def _full_caps_dict() -> dict[str, Any]:
    return {
        "class_names": list(CLASS_ID_TO_NAME.values()),
        "supports_person": True,
        "supports_helmet": True,
        "supports_no_helmet": True,
        "supports_vest": True,
        "supports_no_vest": True,
    }


def _det(cid: int, conf: float, x1: float, y1: float, x2: float, y2: float, tid: int | None = None) -> dict[str, Any]:
    return {
        "class_id": cid,
        "class_name": CLASS_ID_TO_NAME[cid],
        "confidence": conf,
        "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
        "track_id": tid,
    }


def test_vault_root_guards_reject_repo_and_onedrive(tmp_path: Path) -> None:
    # Repository path must be rejected without --allow-synthetic-test.
    with pytest.raises(ValueError, match="repository"):
        la.validate_vault_root(REPO_ROOT / "training" / "dataset_prep", allow_synthetic_test=False)

    # OneDrive-named directory must be rejected without --allow-synthetic-test.
    fake_od = tmp_path / "OneDrive" / "pilot"
    fake_od.mkdir(parents=True)
    with pytest.raises(ValueError, match="OneDrive"):
        la.validate_vault_root(fake_od, allow_synthetic_test=False)

    # Explicit synthetic test override permits tmp_path.
    assert la.validate_vault_root(tmp_path, allow_synthetic_test=True) == tmp_path.resolve()

    # Non-V:\ Windows path is rejected when require_windows_v_drive=True.
    if os.name == "nt" and tmp_path.resolve().drive.upper() != "V:":
        with pytest.raises(ValueError, match="V:"):
            la.validate_vault_root(
                tmp_path,
                allow_synthetic_test=False,
                require_windows_v_drive=True,
            )


def test_resolve_contained_file_blocks_traversal_and_null_bytes(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("do-not-read", encoding="utf-8")

    for bad in ("../secret.txt", "..\\secret.txt", "/etc/passwd", "C:\\Windows\\win.ini", "a\x00b.txt"):
        with pytest.raises(ValueError):
            la.resolve_contained_file(root, bad, must_exist=False)

    good = root / "labels" / "clip01" / "f0001.txt"
    good.parent.mkdir(parents=True)
    good.write_text("", encoding="utf-8")
    resolved = la.resolve_contained_file(root, "labels/clip01/f0001.txt", allowed_exts=frozenset({".txt"}))
    assert resolved == good.resolve()

    with pytest.raises(ValueError, match="extension"):
        la.resolve_contained_file(root, "labels/clip01/f0001.txt", allowed_exts=frozenset({".jpg"}))


def test_annotator_non_loopback_rejected(tmp_path: Path) -> None:
    store = la.AnnotatorStore(tmp_path, mode="synthetic_test")
    with pytest.raises(ValueError, match="loopback"):
        la.build_server(store, host="0.0.0.0", port=0)
    assert la.main(["--vault-root", str(tmp_path), "--host", "0.0.0.0", "--allow-synthetic-test"]) == 2


def test_annotator_store_roundtrip_and_pii_rejection(tmp_path: Path) -> None:
    _write_synthetic_image(tmp_path / "images" / "clip01" / "frame_0001.jpg", seed=1)
    _write_synthetic_image(tmp_path / "images" / "clip01" / "frame_0002.jpg", seed=2)
    store = la.AnnotatorStore(tmp_path, mode="synthetic_test")
    assert store.frame_count == 2

    # Save valid 5-class YOLO boxes + sidecar unseen/track attributes.
    saved = store.save_annotation(
        0,
        {
            "boxes": [
                {"class_id": 5, "xc": 0.5, "yc": 0.5, "w": 0.4, "h": 0.8, "track_id": 7, "state": None},
                {"class_id": 6, "xc": 0.5, "yc": 0.25, "w": 0.12, "h": 0.14, "track_id": 7, "state": "not_worn"},
            ],
            "meta": {
                "persons": [
                    {
                        "track_id": 7,
                        "helmet_state": "not_worn",
                        "vest_state": "unseen",
                        "distance_bin": "near",
                        "hard_negative": False,
                        "bbox_norm": [0.5, 0.5, 0.4, 0.8],
                    }
                ],
                "review_status": "labeled",
                "annotator_id": "ann_01",
                "reviewer_id": "rev_01",
                "notes": "Synthetic occluded vest.",
            },
        },
    )
    assert saved["ok"] is True
    assert saved["validation"]["valid"] is True
    assert saved["box_count"] == 2
    assert saved["has_no_ppe"] is True
    assert saved["has_unseen"] is True

    label_file = tmp_path / "labels" / "clip01" / "frame_0001.txt"
    vr = validate_yolo_label_file(label_file)
    assert vr.valid is True
    assert vr.class_counts == {5: 1, 6: 1}

    # Verify QA filters.
    assert [f["id"] for f in store.list_frames("no_ppe")] == [0]
    assert [f["id"] for f in store.list_frames("unseen")] == [0]
    assert [f["id"] for f in store.list_frames("needs_qa")] == [0]
    assert [f["id"] for f in store.list_frames("unreviewed")] == [1]

    # Reject non-target class ID (e.g. forklift=10).
    with pytest.raises(ValueError, match="target classes"):
        store.save_annotation(
            1,
            {"boxes": [{"class_id": 10, "xc": 0.5, "yc": 0.5, "w": 0.2, "h": 0.2}]},
        )

    # Reject email PII in annotator_id or notes.
    with pytest.raises(ValueError, match="email"):
        store.save_annotation(
            1,
            {"boxes": [], "meta": {"annotator_id": "worker@example.com"}},
        )
    with pytest.raises(ValueError, match="email"):
        store.save_annotation(
            1,
            {"boxes": [], "meta": {"notes": "contact john.doe@site.org"}},
        )

    # Round-trip reload preserves track_id and state.
    loaded = store.get_annotation(0)
    assert loaded["boxes"][1]["track_id"] == 7
    assert loaded["boxes"][1]["state"] == "not_worn"
    assert loaded["meta"]["persons"][0]["vest_state"] == "unseen"


def test_annotator_http_security_headers_and_endpoints(tmp_path: Path) -> None:
    _write_synthetic_image(tmp_path / "images" / "clip01" / "frame_0001.png", seed=3)
    store = la.AnnotatorStore(tmp_path, mode="synthetic_test")
    server = la.build_server(store, host="127.0.0.1", port=0)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"

        status, hdrs, body = _http_request(f"{base}/")
        assert status == 200
        assert "default-src 'self'" in hdrs.get("content-security-policy", "")
        assert "frame-ancestors 'none'" in hdrs.get("content-security-policy", "")
        assert hdrs.get("x-content-type-options") == "nosniff"
        assert hdrs.get("cache-control") == "no-store"
        html = body.decode("utf-8")
        assert "https://" not in html and "http://" not in html

        status, _, body = _http_request(f"{base}/api/config")
        assert status == 200
        cfg = json.loads(body)
        assert [c["id"] for c in cfg["classes"]] == [0, 2, 5, 6, 11]

        status, hdrs, body = _http_request(f"{base}/api/image?id=0")
        assert status == 200
        assert hdrs.get("content-type") == "image/png"
        assert len(body) > 100

        # Traversal attempts blocked with HTTP 400.
        status, _, _ = _http_request(f"{base}/api/image?id=0&path=../../secret.txt")
        assert status == 400
        status, _, _ = _http_request(f"{base}/..%2f..%2fsecret.txt")
        assert status == 400

        # Disallowed Host header rejected with HTTP 403.
        status, _, _ = _http_request(f"{base}/api/health", headers={"Host": "evil.example:80"})
        assert status == 403

        # Cross-origin POST rejected with HTTP 403.
        payload = json.dumps({"boxes": [], "meta": {"review_status": "labeled"}}).encode("utf-8")
        status, _, _ = _http_request(
            f"{base}/api/annotation?id=0",
            method="POST",
            data=payload,
            headers={"Content-Type": "application/json", "Origin": "https://attacker.example"},
        )
        assert status == 403

        # Valid same-origin POST succeeds.
        status, _, body = _http_request(
            f"{base}/api/annotation?id=0",
            method="POST",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{port}",
            },
        )
        assert status == 200
        assert json.loads(body)["ok"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_metrics_math_ap50_wilson_and_fallback_split() -> None:
    lo, hi = rpe.wilson_ci(8, 10)
    assert lo is not None and hi is not None
    assert 0.45 < lo < 0.55 and 0.90 < hi < 0.97
    assert rpe.wilson_ci(0, 0) == (None, None)

    # 2 GT boxes: TP@0.9, FP@0.8, TP@0.7 -> recalls=[0.5,0.5,1.0], prec=[1.0,0.5,2/3] -> envelope=[1.0, 2/3]
    ap = rpe.compute_ap50([(0.9, 1), (0.8, 0), (0.7, 1)], gt_count=2)
    assert ap == pytest.approx(0.8333, abs=0.001)

    records = [
        {
            "gt_boxes": [
                {"class_id": 5, "bbox": (10, 10, 110, 210)},
                {"class_id": 0, "bbox": (30, 10, 90, 60)},
            ],
            "pred_boxes": [
                _det(5, 0.95, 10, 10, 110, 210),
                _det(0, 0.85, 30, 10, 90, 60),
                _det(6, 0.60, 200, 10, 250, 60),  # FP no_helmet
            ],
        }
    ]
    res = rpe.evaluate_keyframe_records(records)
    assert res["classes"]["Person"]["ap50"] == 1.0
    assert res["classes"]["helmet"]["ap50"] == 1.0
    assert res["classes"]["no_helmet"]["fp"] == 1
    assert res["classes"]["no_helmet"]["ap50"] is None
    assert res["map50"] == 1.0

    # Video pipeline: test explicit no_helmet box vs absence fallback vs unseen FP, IDSW, FRAG, temporal.
    backend = rpe._load_backend_modules()
    clip = rpe.ClipSpec(
        clip_id="clip_test",
        site_id="site_t",
        split_role="test",
        video_rel_path="videos/clip_test.mp4",
        fps=2.0,
        keyframes_dir="images/clip_test",
        labels_dir="labels/clip_test",
        meta_dir="meta/clip_test",
    )
    gt_frames = {
        0: {
            "frame_index": 0,
            "persons": [
                {
                    "track_id": 1,
                    "helmet_state": "not_worn",
                    "vest_state": "unseen",
                    "bbox_norm": [0.3125, 0.5, 0.3125, 0.75],  # (50,30)-(150,210) on 320x240
                }
            ],
        },
        1: {
            "frame_index": 1,
            "persons": [
                {
                    "track_id": 1,
                    "helmet_state": "not_worn",
                    "vest_state": "unseen",
                    "bbox_norm": [0.3125, 0.5, 0.3125, 0.75],
                }
            ],
        },
        2: {
            "frame_index": 2,
            "persons": [
                {
                    "track_id": 1,
                    "helmet_state": "not_worn",
                    "vest_state": "unseen",
                    "bbox_norm": [0.3125, 0.5, 0.3125, 0.75],
                }
            ],
        },
        3: {
            "frame_index": 3,
            "persons": [
                {
                    "track_id": 1,
                    "helmet_state": "not_worn",
                    "vest_state": "unseen",
                    "bbox_norm": [0.3125, 0.5, 0.3125, 0.75],
                }
            ],
        },
    }
    video_result = {
        "capabilities": _full_caps_dict(),
        "stats": {"inference_ms": 40.0, "total_ms": 50.0},
        "frames": [
            # Frame 0: explicit no_helmet box + NO vest box (triggers vest absence fallback on unseen!).
            {
                "frame_index": 0,
                "timestamp_seconds": 0.0,
                "width": 320,
                "height": 240,
                "detections": [
                    _det(5, 0.90, 50, 30, 150, 210, tid=10),
                    _det(6, 0.80, 65, 35, 135, 90, tid=None),
                ],
            },
            # Frame 1: person missing -> triggers loss.
            {"frame_index": 1, "timestamp_seconds": 0.5, "width": 320, "height": 240, "detections": []},
            # Frame 2: person returns with new track ID 11 -> IDSW=1, FRAG=1.
            {
                "frame_index": 2,
                "timestamp_seconds": 1.0,
                "width": 320,
                "height": 240,
                "detections": [
                    _det(5, 0.90, 50, 30, 150, 210, tid=11),
                    _det(6, 0.80, 65, 35, 135, 90, tid=None),
                ],
            },
            # Frame 3: same track ID 11 -> hits=2 confirms with temporal_window=2!
            {
                "frame_index": 3,
                "timestamp_seconds": 1.5,
                "width": 320,
                "height": 240,
                "detections": [
                    _det(5, 0.90, 50, 30, 150, 210, tid=11),
                    _det(6, 0.80, 65, 35, 135, 90, tid=None),
                ],
            },
        ],
    }
    out = rpe.evaluate_clip_video_pipeline(
        clip=clip,
        video_result=video_result,
        gt_frames=gt_frames,
        confidence_threshold=0.35,
        temporal_window_frames=2,
        cooldown_seconds=30.0,
        backend=backend,
    )
    assert out["helmet_attributes"]["gt_not_worn_pred_violation_explicit"] == 3
    assert out["helmet_attributes"]["gt_not_worn_pred_violation_fallback"] == 0
    assert out["vest_attributes"]["unseen_total"] == 3
    assert out["vest_attributes"]["unseen_fp_violation_fallback"] == 3
    assert out["vest_attributes"]["unseen_fp_violation_explicit"] == 0
    assert out["vest_attributes"]["unseen_fp_rate"] == 1.0
    assert out["tracking"]["id_switches"] == 1
    assert out["tracking"]["fragmentations"] == 1
    assert out["temporal"]["confirmed_alert_count"] == 2  # helmet + vest at frame 3
    assert out["temporal"]["alert_latency_mean_s"] == pytest.approx(1.5, abs=0.001)


def test_split_and_ref_hash_leak_gates(tmp_path: Path) -> None:
    img_dev = tmp_path / "images" / "c_dev" / "f0.jpg"
    img_test = tmp_path / "images" / "c_test" / "f0.jpg"
    _write_synthetic_image(img_dev, seed=10)
    _write_synthetic_image(img_test, seed=20)

    leaking_clips = [
        rpe.ClipSpec("c1", "site_same", "dev", "", 2.0, "images/c_dev", "labels/c_dev", "meta/c_dev"),
        rpe.ClipSpec("c2", "site_same", "test", "", 2.0, "images/c_test", "labels/c_test", "meta/c_test"),
    ]
    with pytest.raises(ValueError, match="site leakage"):
        rpe.check_split_and_ref_leaks(tmp_path, leaking_clips)

    clean_clips = [
        rpe.ClipSpec("c1", "site_a", "dev", "", 2.0, "images/c_dev", "labels/c_dev", "meta/c_dev"),
        rpe.ClipSpec("c2", "site_b", "test", "", 2.0, "images/c_test", "labels/c_test", "meta/c_test"),
    ]
    # Exact SHA-256 leak blocked.
    ref_csv = tmp_path / "ref_hashes.csv"
    with ref_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["sha256", "dhash_raw", "dhash_cropped", "dhash_raw_flip", "dhash_cropped_flip"],
        )
        writer.writeheader()
        variants = compute_dhash_variants(img_dev)
        assert variants is not None
        writer.writerow(
            {
                "sha256": compute_sha256(img_dev),
                "dhash_raw": variants["dhash_raw"],
                "dhash_cropped": variants["dhash_cropped"],
                "dhash_raw_flip": variants["dhash_raw_flip"],
                "dhash_cropped_flip": variants["dhash_cropped_flip"],
            }
        )
    with pytest.raises(ValueError, match="SHA-256 leak"):
        rpe.check_split_and_ref_leaks(tmp_path, clean_clips, ref_hashes_csv=ref_csv)

    # Near-duplicate (same content re-saved with different hash) blocked via dHash.
    near_csv = tmp_path / "near_hashes.csv"
    with near_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["sha256", "dhash_raw", "dhash_cropped", "dhash_raw_flip", "dhash_cropped_flip"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "sha256": "0" * 64,
                "dhash_raw": variants["dhash_raw"],
                "dhash_cropped": variants["dhash_cropped"],
                "dhash_raw_flip": variants["dhash_raw_flip"],
                "dhash_cropped_flip": variants["dhash_cropped_flip"],
            }
        )
    with pytest.raises(ValueError, match="near-duplicate leak"):
        rpe.check_split_and_ref_leaks(tmp_path, clean_clips, ref_hashes_csv=near_csv)


def test_run_pilot_eval_end_to_end_mock_and_sanitized_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vault = tmp_path / "synth_vault"
    out_dir = tmp_path / "reports"
    _write_synthetic_image(vault / "images" / "dev1" / "f0000.jpg", seed=30)
    _write_synthetic_image(vault / "images" / "test1" / "f0000.jpg", seed=31)
    _write_synthetic_video(vault / "videos" / "dev1.mp4", frame_count=4, fps=2.0)
    _write_synthetic_video(vault / "videos" / "test1.mp4", frame_count=4, fps=2.0)

    for cid, x1, y1, x2, y2 in ((5, 50, 30, 150, 210),):
        xc = ((x1 + x2) / 2) / 320
        yc = ((y1 + y2) / 2) / 240
        bw = (x2 - x1) / 320
        bh = (y2 - y1) / 240
        for split in ("dev1", "test1"):
            lp = vault / "labels" / split / "f0000.txt"
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(f"{cid} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n", encoding="utf-8")
            mp = vault / "meta" / split / "f0000.json"
            mp.parent.mkdir(parents=True, exist_ok=True)
            mp.write_text(
                json.dumps(
                    {
                        "frame_index": 0,
                        "persons": [
                            {
                                "track_id": 1,
                                "helmet_state": "worn",
                                "vest_state": "worn",
                                "bbox_norm": [xc, yc, bw, bh],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

    manifest = tmp_path / "clips_manifest.csv"
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "clip_id",
                "site_id",
                "split_role",
                "video_rel_path",
                "fps",
                "keyframes_dir",
                "labels_dir",
                "meta_dir",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "clip_id": "dev1",
                "site_id": "site_a",
                "split_role": "dev",
                "video_rel_path": "videos/dev1.mp4",
                "fps": 2.0,
                "keyframes_dir": "images/dev1",
                "labels_dir": "labels/dev1",
                "meta_dir": "meta/dev1",
            }
        )
        writer.writerow(
            {
                "clip_id": "test1",
                "site_id": "site_b",
                "split_role": "test",
                "video_rel_path": "videos/test1.mp4",
                "fps": 2.0,
                "keyframes_dir": "images/test1",
                "labels_dir": "labels/test1",
                "meta_dir": "meta/test1",
            }
        )

    mock_worker = _MockPilotWorker(
        image_dets={"f0000.jpg": [_det(5, 0.92, 50, 30, 150, 210)]},
        video_frames={
            "dev1.mp4": [
                {
                    "frame_index": 0,
                    "timestamp_seconds": 0.0,
                    "width": 320,
                    "height": 240,
                    "detections": [
                        _det(5, 0.9, 50, 30, 150, 210, tid=1),
                        _det(0, 0.9, 65, 35, 135, 85),
                        _det(2, 0.9, 60, 80, 140, 165),
                    ],
                }
            ],
            "test1.mp4": [
                {
                    "frame_index": 0,
                    "timestamp_seconds": 0.0,
                    "width": 320,
                    "height": 240,
                    "detections": [
                        _det(5, 0.9, 50, 30, 150, 210, tid=2),
                        _det(0, 0.9, 65, 35, 135, 85),
                        _det(2, 0.9, 60, 80, 140, 165),
                    ],
                }
            ],
        },
    )

    report = rpe.run_pilot_evaluation(
        vault_root=vault,
        manifest_path=manifest,
        output_dir=out_dir,
        worker_client=mock_worker,
        worker_mode="synthetic_mock",
        allow_synthetic_test=True,
    )
    assert mock_worker.shutdown_called is True
    assert report["leak_gate"]["passed"] is True
    assert report["splits"]["dev"]["keyframe_5class"]["map50"] == 1.0
    assert report["splits"]["test"]["keyframe_5class"]["map50"] == 1.0
    assert (out_dir / "pilot_eval_report.json").is_file()
    assert (out_dir / "pilot_eval_report.md").is_file()
    assert not list(out_dir.glob("*.jpg"))

    # Verify CLI rejects combining --run-real-worker with --allow-synthetic-test.
    assert (
        rpe.main(
            [
                "--vault-root",
                str(vault),
                "--manifest",
                str(manifest),
                "--output-dir",
                str(out_dir),
                "--run-real-worker",
                "--allow-synthetic-test",
            ]
        )
        == 2
    )

    # Verify sanitized worker env strips secret variables and forbids KMP_DUPLICATE_LIB_OK.
    rpe._ensure_backend_on_path()
    from app.workers.protocol import build_sanitized_worker_env

    for secret_key in (
        "MONGODB_URI",
        "JWT_SECRET_KEY",
        "CAMERA_ENCRYPTION_KEY",
        "GROQ_API_KEY",
        "ADMIN_BOOTSTRAP_PASSWORD",
    ):
        monkeypatch.setenv(secret_key, "sentinel_redacted")
    env = build_sanitized_worker_env()
    for secret_key in (
        "MONGODB_URI",
        "JWT_SECRET_KEY",
        "CAMERA_ENCRYPTION_KEY",
        "GROQ_API_KEY",
        "ADMIN_BOOTSTRAP_PASSWORD",
    ):
        assert secret_key not in env
    with pytest.raises(ValueError, match="KMP_DUPLICATE_LIB_OK"):
        build_sanitized_worker_env({"KMP_DUPLICATE_LIB_OK": "TRUE"})

    # Verify Phase 8.2.11 modules never loaded heavy/conflicting native libraries.
    for forbidden in ("torch", "ultralytics", "faiss", "sentence_transformers", "pymongo", "fastapi"):
        assert forbidden not in sys.modules, f"Forbidden module loaded: {forbidden}"
