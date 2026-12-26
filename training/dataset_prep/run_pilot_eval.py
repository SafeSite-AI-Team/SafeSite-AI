"""Isolated pilot evaluation runner for SafeSite AI (zero-Docker workflow).

Reuses the real Phase 6.7 worker IPC client (``app.workers.clients.VisionWorkerClient``)
and the real Phase 3 safety validation/rule modules (``evaluate_worker_ppe``,
``evaluate_frame_rules``, ``TemporalIncidentValidator``) without importing ``torch``,
``ultralytics``, ``faiss``, ``sentence_transformers``, ``pymongo``, or ``fastapi``.

NEVER executes real footage or real ``best.pt`` unless explicitly invoked with
``--run-real-worker`` against a valid mounted ``V:\\`` vault. In synthetic mode,
accepts an injected mock worker client or ``--dry-run-mock``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

if __package__ in (None, ""):
    _repo_root = str(Path(__file__).resolve().parents[2])
    if _repo_root not in sys.path:
        sys.path.insert(0, _repo_root)
    from training.dataset_prep.hashing import (
        best_variant_hamming,
        compute_dhash_variants,
        compute_sha256,
    )
    from training.dataset_prep.local_annotator import (
        resolve_contained_file,
        validate_vault_root,
    )
    from training.dataset_prep.schema import (
        CLASS_ID_TO_NAME,
        SAFESITE_TARGET_CLASS_IDS,
        SUPPORTED_IMAGE_EXTS,
        SUPPORTED_VIDEO_EXTS,
    )
else:
    from .hashing import best_variant_hamming, compute_dhash_variants, compute_sha256
    from .local_annotator import resolve_contained_file, validate_vault_root
    from .schema import (
        CLASS_ID_TO_NAME,
        SAFESITE_TARGET_CLASS_IDS,
        SUPPORTED_IMAGE_EXTS,
        SUPPORTED_VIDEO_EXTS,
    )

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "backend"
DEFAULT_MODEL_PATH = BACKEND_ROOT / "storage" / "models" / "best.pt"

# Exact fallback note strings verified verbatim in backend/app/safety/ppe_validator.py.
HELMET_FALLBACK_NOTE = "No helmet detected in worker head region."
VEST_FALLBACK_NOTE = "No reflective vest detected in worker torso region."

ALLOWED_SPLIT_ROLES = frozenset({"dev", "test"})
SUPPORTED_REPORT_EXTS = frozenset({".json", ".md"})


def _ensure_backend_on_path() -> None:
    backend_str = str(BACKEND_ROOT)
    if backend_str not in sys.path:
        sys.path.insert(0, backend_str)


def _load_backend_modules() -> dict[str, Any]:
    """Import pure stdlib/NumPy/Pydantic backend safety & worker modules on demand."""
    _ensure_backend_on_path()
    from app.models.enums import IncidentEventType, RuleSeverity, RuleType
    from app.safety.ppe_validator import evaluate_worker_ppe
    from app.safety.rule_engine import TemporalIncidentValidator, evaluate_frame_rules
    from app.vision.schemas import BoundingBox, DetectedObject, ModelCapabilities
    from app.workers.clients import VisionWorkerClient

    return {
        "IncidentEventType": IncidentEventType,
        "RuleSeverity": RuleSeverity,
        "RuleType": RuleType,
        "evaluate_worker_ppe": evaluate_worker_ppe,
        "evaluate_frame_rules": evaluate_frame_rules,
        "TemporalIncidentValidator": TemporalIncidentValidator,
        "BoundingBox": BoundingBox,
        "DetectedObject": DetectedObject,
        "ModelCapabilities": ModelCapabilities,
        "VisionWorkerClient": VisionWorkerClient,
    }


class VisionWorkerLike(Protocol):
    """Minimal protocol satisfied by ``VisionWorkerClient`` and synthetic mock workers."""

    def detect_image(
        self,
        *,
        image_path: Path,
        confidence_threshold: float | None = None,
        iou_threshold: float | None = None,
        imgsz: int | None = None,
        timeout: float = 60.0,
    ) -> dict[str, Any]: ...

    def process_video(
        self,
        *,
        video_path: Path,
        frame_interval: int = 5,
        confidence_threshold: float | None = None,
        enable_tracking: bool = True,
        max_frames: int | None = None,
        imgsz: int | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]: ...

    def shutdown(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ClipSpec:
    """One pilot clip described in ``clips_manifest.csv``."""

    clip_id: str
    site_id: str
    split_role: str
    video_rel_path: str
    fps: float
    keyframes_dir: str
    labels_dir: str
    meta_dir: str


def compute_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    """Compute axis-aligned IoU for pixel ``(x1, y1, x2, y2)`` boxes."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def norm_xywh_to_xyxy(
    xc: float,
    yc: float,
    w: float,
    h: float,
    width: int,
    height: int,
) -> tuple[float, float, float, float]:
    """Convert normalized YOLO ``(xc, yc, w, h)`` to pixel ``(x1, y1, x2, y2)``."""
    return (
        (xc - w / 2.0) * width,
        (yc - h / 2.0) * height,
        (xc + w / 2.0) * width,
        (yc + h / 2.0) * height,
    )


def wilson_ci(
    successes: int,
    total: int,
    *,
    z: float = 1.959963984540054,
) -> tuple[float | None, float | None]:
    """Return 95% Wilson score interval ``(low, high)`` or ``(None, None)`` if empty."""
    if total <= 0:
        return None, None
    p_hat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p_hat + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def compute_ap50(matches: list[tuple[float, int]], gt_count: int) -> float | None:
    """Compute VOC/COCO all-point interpolated AP50 from ``(confidence, is_tp)`` pairs."""
    if gt_count <= 0:
        return None
    if not matches:
        return 0.0
    ordered = sorted(matches, key=lambda item: item[0], reverse=True)
    tp_cum = 0
    fp_cum = 0
    recalls: list[float] = []
    precisions: list[float] = []
    for _, is_tp in ordered:
        if is_tp:
            tp_cum += 1
        else:
            fp_cum += 1
        recalls.append(tp_cum / gt_count)
        precisions.append(tp_cum / (tp_cum + fp_cum))

    # All-point envelope (monotonically non-increasing precision from right to left).
    mrec = [0.0, *recalls, 1.0]
    mpre = [1.0, *precisions, 0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    area = 0.0
    for i in range(1, len(mrec)):
        if mrec[i] != mrec[i - 1]:
            area += (mrec[i] - mrec[i - 1]) * mpre[i]
    return round(area, 4)


def _prf(tp: int, fp: int, fn: int) -> dict[str, Any]:
    pred_total = tp + fp
    gt_total = tp + fn
    precision = round(tp / pred_total, 4) if pred_total > 0 else None
    recall = round(tp / gt_total, 4) if gt_total > 0 else None
    if precision is not None and recall is not None and (precision + recall) > 0.0:
        f1 = round(2.0 * precision * recall / (precision + recall), 4)
    elif gt_total > 0 and pred_total > 0:
        f1 = 0.0
    else:
        f1 = None
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "precision_ci95": list(wilson_ci(tp, pred_total)),
        "recall_ci95": list(wilson_ci(tp, gt_total)),
    }


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return round(s[0], 2)
    rank = (pct / 100.0) * (len(s) - 1)
    lo = math.floor(rank)
    hi = min(len(s) - 1, lo + 1)
    frac = rank - lo
    return round(s[lo] + (s[hi] - s[lo]) * frac, 2)


def load_clips_manifest(manifest_path: Path) -> list[ClipSpec]:
    """Load and validate ``clips_manifest.csv`` entries."""
    required = {
        "clip_id",
        "site_id",
        "split_role",
        "video_rel_path",
        "fps",
        "keyframes_dir",
        "labels_dir",
        "meta_dir",
    }
    specs: list[ClipSpec] = []
    with manifest_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = set(reader.fieldnames or ())
        missing = sorted(required - headers)
        if missing:
            raise ValueError(f"clips_manifest.csv missing required columns: {missing}")
        for idx, row in enumerate(reader, start=2):
            clip_id = (row.get("clip_id") or "").strip()
            site_id = (row.get("site_id") or "").strip()
            split_role = (row.get("split_role") or "").strip().lower()
            if not clip_id or not site_id:
                raise ValueError(f"Row {idx}: clip_id and site_id are required.")
            if split_role not in ALLOWED_SPLIT_ROLES:
                raise ValueError(f"Row {idx}: split_role must be 'dev' or 'test'.")
            try:
                fps = float(row.get("fps") or "0")
            except ValueError as exc:
                raise ValueError(f"Row {idx}: invalid fps value.") from exc
            if not math.isfinite(fps) or fps <= 0.0:
                raise ValueError(f"Row {idx}: fps must be positive and finite.")
            specs.append(
                ClipSpec(
                    clip_id=clip_id,
                    site_id=site_id,
                    split_role=split_role,
                    video_rel_path=(row.get("video_rel_path") or "").strip(),
                    fps=fps,
                    keyframes_dir=(row.get("keyframes_dir") or "").strip(),
                    labels_dir=(row.get("labels_dir") or "").strip(),
                    meta_dir=(row.get("meta_dir") or "").strip(),
                )
            )
    if not specs:
        raise ValueError("clips_manifest.csv contains zero clip entries.")
    return specs


def _load_reference_hashes(ref_hashes_csv: Path) -> tuple[set[str], list[dict[str, Any]]]:
    sha_set: set[str] = set()
    dhash_rows: list[dict[str, Any]] = []
    with ref_hashes_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            sha = (row.get("sha256") or "").strip().lower()
            if sha:
                sha_set.add(sha)
            raw = (row.get("dhash_raw") or row.get("dhash") or "").strip().lower()
            cropped = (row.get("dhash_cropped") or raw).strip().lower()
            raw_flip = (row.get("dhash_raw_flip") or "").strip().lower()
            cropped_flip = (row.get("dhash_cropped_flip") or raw_flip).strip().lower()
            if len(raw) == 16:
                dhash_rows.append(
                    {
                        "dhash_raw": raw,
                        "dhash_cropped": cropped if len(cropped) == 16 else raw,
                        "dhash_raw_flip": raw_flip if len(raw_flip) == 16 else "",
                        "dhash_cropped_flip": cropped_flip if len(cropped_flip) == 16 else "",
                    }
                )
    return sha_set, dhash_rows


def _iter_clip_keyframes(vault_root: Path, clip: ClipSpec) -> list[Path]:
    kf_dir = (vault_root / clip.keyframes_dir.replace("\\", "/")).resolve()
    if vault_root not in kf_dir.parents and kf_dir != vault_root:
        raise ValueError(f"Clip '{clip.clip_id}': keyframes_dir escapes vault root.")
    if not kf_dir.is_dir():
        return []
    files: list[Path] = []
    for p in sorted(kf_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTS:
            resolved = p.resolve()
            if vault_root in resolved.parents:
                files.append(resolved)
    return files


def check_split_and_ref_leaks(
    vault_root: Path,
    clips: list[ClipSpec],
    *,
    ref_hashes_csv: Path | None = None,
    max_dhash_distance: int = 6,
) -> dict[str, Any]:
    """Fail closed if site IDs leak across dev/test or keyframes hit reference hashes."""
    seen_clips: set[str] = set()
    dev_sites: set[str] = set()
    test_sites: set[str] = set()
    for clip in clips:
        if clip.clip_id in seen_clips:
            raise ValueError(f"Duplicate clip_id in manifest: '{clip.clip_id}'.")
        seen_clips.add(clip.clip_id)
        if clip.split_role == "dev":
            dev_sites.add(clip.site_id)
        else:
            test_sites.add(clip.site_id)

    shared_sites = sorted(dev_sites & test_sites)
    if shared_sites:
        raise ValueError(
            f"DEV/TEST site leakage detected! Shared site_id(s): {shared_sites}"
        )

    exact_hits = 0
    near_hits = 0
    keyframes_checked = 0
    if ref_hashes_csv is not None:
        if not ref_hashes_csv.is_file():
            raise ValueError(f"Reference hash manifest not found: {ref_hashes_csv.name}")
        ref_shas, ref_dhashes = _load_reference_hashes(ref_hashes_csv)
        for clip in clips:
            for img_path in _iter_clip_keyframes(vault_root, clip):
                keyframes_checked += 1
                sha = compute_sha256(img_path)
                if sha in ref_shas:
                    exact_hits += 1
                    raise ValueError(
                        f"Reference-train SHA-256 leak detected on clip '{clip.clip_id}' "
                        f"({img_path.name})."
                    )
                if ref_dhashes:
                    variants = compute_dhash_variants(img_path)
                    if variants is not None:
                        for ref_row in ref_dhashes:
                            dist, _ = best_variant_hamming(variants, ref_row)
                            if dist <= max_dhash_distance:
                                near_hits += 1
                                raise ValueError(
                                    f"Reference-train near-duplicate leak (dHash dist={dist}) "
                                    f"on clip '{clip.clip_id}' ({img_path.name})."
                                )

    return {
        "dev_sites": sorted(dev_sites),
        "test_sites": sorted(test_sites),
        "shared_sites": shared_sites,
        "ref_hashes_checked": ref_hashes_csv is not None,
        "keyframes_checked": keyframes_checked,
        "exact_sha256_hits": exact_hits,
        "near_dhash_hits": near_hits,
        "max_dhash_distance": max_dhash_distance,
        "passed": True,
    }


def _read_gt_yolo_boxes(
    label_path: Path,
    width: int,
    height: int,
) -> list[dict[str, Any]]:
    if not label_path.is_file():
        return []
    boxes: list[dict[str, Any]] = []
    for raw in label_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.strip().split()
        if len(parts) != 5:
            continue
        try:
            cid = int(parts[0])
            xc, yc, bw, bh = (float(p) for p in parts[1:])
        except ValueError:
            continue
        if cid not in SAFESITE_TARGET_CLASS_IDS:
            continue
        boxes.append(
            {
                "class_id": cid,
                "bbox": norm_xywh_to_xyxy(xc, yc, bw, bh, width, height),
            }
        )
    return boxes


def _read_meta(meta_path: Path) -> dict[str, Any]:
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _match_boxes_greedy(
    gt_boxes: list[tuple[float, float, float, float]],
    preds: list[tuple[tuple[float, float, float, float], float]],
    *,
    iou_threshold: float,
) -> tuple[list[tuple[float, int]], int, int, int]:
    """Greedy confidence-ordered 1-to-1 matching for one image and one class."""
    matched_gt: set[int] = set()
    matches: list[tuple[float, int]] = []
    tp = 0
    fp = 0
    for pred_box, conf in sorted(preds, key=lambda x: x[1], reverse=True):
        best_iou = 0.0
        best_idx = -1
        for gi, gbox in enumerate(gt_boxes):
            if gi in matched_gt:
                continue
            val = compute_iou(pred_box, gbox)
            if val > best_iou:
                best_iou = val
                best_idx = gi
        if best_idx >= 0 and best_iou >= iou_threshold:
            matched_gt.add(best_idx)
            matches.append((conf, 1))
            tp += 1
        else:
            matches.append((conf, 0))
            fp += 1
    fn = len(gt_boxes) - len(matched_gt)
    return matches, tp, fp, fn


def evaluate_keyframe_records(
    records: list[dict[str, Any]],
    *,
    iou_threshold: float = 0.50,
) -> dict[str, Any]:
    """Aggregate 5-class detection metrics (P/R/F1/AP50/mAP50) across keyframes."""
    per_class_matches: dict[int, list[tuple[float, int]]] = defaultdict(list)
    per_class_tp: dict[int, int] = defaultdict(int)
    per_class_fp: dict[int, int] = defaultdict(int)
    per_class_fn: dict[int, int] = defaultdict(int)
    per_class_gt: dict[int, int] = defaultdict(int)
    per_class_pred: dict[int, int] = defaultdict(int)

    for rec in records:
        gt_by_cls: dict[int, list[tuple[float, float, float, float]]] = defaultdict(list)
        for gb in rec["gt_boxes"]:
            gt_by_cls[gb["class_id"]].append(gb["bbox"])
        pred_by_cls: dict[int, list[tuple[tuple[float, float, float, float], float]]] = defaultdict(
            list
        )
        for pb in rec["pred_boxes"]:
            cid = int(pb["class_id"])
            if cid not in SAFESITE_TARGET_CLASS_IDS:
                continue
            bb = pb["bbox"]
            pred_by_cls[cid].append(
                ((float(bb["x1"]), float(bb["y1"]), float(bb["x2"]), float(bb["y2"])), float(pb["confidence"]))
            )

        for cid in SAFESITE_TARGET_CLASS_IDS:
            gts = gt_by_cls.get(cid, [])
            preds = pred_by_cls.get(cid, [])
            per_class_gt[cid] += len(gts)
            per_class_pred[cid] += len(preds)
            matches, tp, fp, fn = _match_boxes_greedy(gts, preds, iou_threshold=iou_threshold)
            per_class_matches[cid].extend(matches)
            per_class_tp[cid] += tp
            per_class_fp[cid] += fp
            per_class_fn[cid] += fn

    classes_out: dict[str, Any] = {}
    ap_values: list[float] = []
    for cid in SAFESITE_TARGET_CLASS_IDS:
        cname = CLASS_ID_TO_NAME[cid]
        ap = compute_ap50(per_class_matches[cid], per_class_gt[cid])
        if ap is not None:
            ap_values.append(ap)
        classes_out[cname] = {
            "class_id": cid,
            "gt_count": per_class_gt[cid],
            "pred_count": per_class_pred[cid],
            "ap50": ap,
            **_prf(per_class_tp[cid], per_class_fp[cid], per_class_fn[cid]),
        }

    return {
        "iou_threshold": iou_threshold,
        "keyframes_evaluated": len(records),
        "classes": classes_out,
        "num_classes_with_gt": len(ap_values),
        "map50": round(sum(ap_values) / len(ap_values), 4) if ap_values else None,
    }


def _empty_attr_bucket() -> dict[str, Any]:
    return {
        "gt_worn_pred_compliant": 0,
        "gt_worn_pred_violation_explicit": 0,
        "gt_worn_pred_violation_fallback": 0,
        "gt_worn_pred_unsupported": 0,
        "gt_not_worn_pred_compliant": 0,
        "gt_not_worn_pred_violation_explicit": 0,
        "gt_not_worn_pred_violation_fallback": 0,
        "gt_not_worn_pred_unsupported": 0,
        "unseen_total": 0,
        "unseen_fp_violation_explicit": 0,
        "unseen_fp_violation_fallback": 0,
        "unseen_pred_compliant": 0,
        "unseen_pred_unsupported": 0,
    }


def _finalize_attr_bucket(b: dict[str, Any]) -> dict[str, Any]:
    unseen_fp_total = b["unseen_fp_violation_explicit"] + b["unseen_fp_violation_fallback"]
    unseen_total = b["unseen_total"]
    return {
        **b,
        "unseen_fp_violation_total": unseen_fp_total,
        "unseen_fp_rate": round(unseen_fp_total / unseen_total, 4) if unseen_total > 0 else None,
        "unseen_fp_rate_ci95": list(wilson_ci(unseen_fp_total, unseen_total)),
    }


def _build_default_ppe_rules(camera_id: str, backend: dict[str, Any]) -> list[dict[str, Any]]:
    RuleType = backend["RuleType"]
    RuleSeverity = backend["RuleSeverity"]
    return [
        {
            "rule_id": "pilot_helmet_rule",
            "rule_name": "Pilot Helmet Compliance",
            "rule_type": RuleType.HELMET_COMPLIANCE.value,
            "severity": RuleSeverity.HIGH.value,
            "enabled": True,
            "camera_ids": [camera_id],
            "zone_ids": [],
        },
        {
            "rule_id": "pilot_vest_rule",
            "rule_name": "Pilot Reflective Vest Compliance",
            "rule_type": RuleType.REFLECTIVE_JACKET_COMPLIANCE.value,
            "severity": RuleSeverity.HIGH.value,
            "enabled": True,
            "camera_ids": [camera_id],
            "zone_ids": [],
        },
    ]


def _make_capabilities(cap_dict: dict[str, Any], backend: dict[str, Any]) -> Any:
    ModelCapabilities = backend["ModelCapabilities"]
    return ModelCapabilities(
        class_names=tuple(str(c) for c in (cap_dict.get("class_names") or ())),
        supports_person=bool(cap_dict.get("supports_person", False)),
        supports_helmet=bool(cap_dict.get("supports_helmet", False)),
        supports_no_helmet=bool(cap_dict.get("supports_no_helmet", False)),
        supports_vest=bool(cap_dict.get("supports_vest", False)),
        supports_no_vest=bool(cap_dict.get("supports_no_vest", False)),
    )


def _make_detected_objects(dets: list[dict[str, Any]], backend: dict[str, Any]) -> list[Any]:
    BoundingBox = backend["BoundingBox"]
    DetectedObject = backend["DetectedObject"]
    out: list[Any] = []
    for d in dets:
        bb = d["bbox"]
        out.append(
            DetectedObject(
                class_id=int(d["class_id"]),
                class_name=str(d["class_name"]),
                confidence=float(d["confidence"]),
                bbox=BoundingBox(
                    x1=float(bb["x1"]),
                    y1=float(bb["y1"]),
                    x2=float(bb["x2"]),
                    y2=float(bb["y2"]),
                ),
                track_id=d.get("track_id"),
            )
        )
    return out


def _classify_violation_source(status: Any, attr: str) -> str:
    note = HELMET_FALLBACK_NOTE if attr == "helmet" else VEST_FALLBACK_NOTE
    return "fallback" if note in status.notes else "explicit"


def evaluate_clip_video_pipeline(
    *,
    clip: ClipSpec,
    video_result: dict[str, Any],
    gt_frames: dict[int, dict[str, Any]],
    confidence_threshold: float,
    temporal_window_frames: int,
    cooldown_seconds: float,
    backend: dict[str, Any],
) -> dict[str, Any]:
    """Run real ``evaluate_worker_ppe`` + ``evaluate_frame_rules`` + ``TemporalIncidentValidator``."""
    evaluate_worker_ppe = backend["evaluate_worker_ppe"]
    evaluate_frame_rules = backend["evaluate_frame_rules"]
    TemporalIncidentValidator = backend["TemporalIncidentValidator"]
    IncidentEventType = backend["IncidentEventType"]

    caps = _make_capabilities(video_result.get("capabilities") or {}, backend)
    rules = _build_default_ppe_rules(clip.clip_id, backend)
    validator = TemporalIncidentValidator(
        temporal_window_frames=temporal_window_frames,
        cooldown_seconds=cooldown_seconds,
    )

    person_counts = {0.30: [0, 0, 0], 0.50: [0, 0, 0]}  # tp, fp, fn
    helmet_bucket = _empty_attr_bucket()
    vest_bucket = _empty_attr_bucket()

    gt_track_ids_seen: set[int] = set()
    pred_track_ids_seen: set[int] = set()
    last_pred_tid_for_gt: dict[int, int] = {}
    ever_matched_gt: set[int] = set()
    currently_lost_gt: set[int] = set()
    id_switches = 0
    fragmentations = 0

    last_raw_state: dict[tuple[int, str], str] = {}
    raw_transitions = 0
    raw_flips = 0
    raw_candidate_total = 0
    confirmed_alert_count = 0
    suppressed_by_cooldown = 0
    episode_start_ts: dict[tuple[int, str], float] = {}
    episode_alerted: set[tuple[int, str]] = set()
    alert_latencies: list[float] = []
    last_confirmed_ts_by_key: dict[str, float] = {}
    consecutive_hits_by_key: dict[str, int] = {}

    frames = sorted(video_result.get("frames") or [], key=lambda f: int(f["frame_index"]))
    for frame in frames:
        fidx = int(frame["frame_index"])
        ts = float(frame["timestamp_seconds"])
        fw = int(frame["width"])
        fh = int(frame["height"])
        det_objs = _make_detected_objects(frame.get("detections") or [], backend)
        ppe_statuses = evaluate_worker_ppe(det_objs, caps, min_confidence=confidence_threshold)

        for status in ppe_statuses:
            if status.worker.track_id is not None:
                pred_track_ids_seen.add(int(status.worker.track_id))

        candidates = evaluate_frame_rules(
            camera_id=clip.clip_id,
            frame_index=fidx,
            timestamp_seconds=ts,
            rules=rules,
            ppe_statuses=ppe_statuses,
            zone_violations=[],
        )
        raw_candidate_total += len(candidates)
        confirmed = validator.validate_frame(candidates)
        confirmed_alert_count += len(confirmed)

        # Mirror TemporalIncidentValidator hit counter to count exact cooldown suppressions.
        seen_keys: set[str] = set()
        required_hits = max(1, temporal_window_frames)
        for c in candidates:
            seen_keys.add(c.dedup_key)
            hits = consecutive_hits_by_key.get(c.dedup_key, 0) + 1
            consecutive_hits_by_key[c.dedup_key] = hits
            last_ts = last_confirmed_ts_by_key.get(c.dedup_key)
            if hits >= required_hits and last_ts is not None and (ts - last_ts) < cooldown_seconds:
                suppressed_by_cooldown += 1
        for key in list(consecutive_hits_by_key):
            if key not in seen_keys:
                consecutive_hits_by_key.pop(key, None)
        for conf_c in confirmed:
            last_confirmed_ts_by_key[conf_c.dedup_key] = ts

        gt_info = gt_frames.get(fidx)
        if not gt_info:
            continue

        gt_persons: list[dict[str, Any]] = []
        for gp in gt_info.get("persons") or []:
            bn = gp.get("bbox_norm")
            if not isinstance(bn, list) or len(bn) != 4:
                continue
            gbox = norm_xywh_to_xyxy(bn[0], bn[1], bn[2], bn[3], fw, fh)
            gt_persons.append({**gp, "_px_box": gbox})

        gt_boxes_only = [gp["_px_box"] for gp in gt_persons]
        pred_workers = [
            ((s.worker.bbox.x1, s.worker.bbox.y1, s.worker.bbox.x2, s.worker.bbox.y2), s.worker.confidence)
            for s in ppe_statuses
        ]
        for thr in (0.30, 0.50):
            _, tp, fp, fn = _match_boxes_greedy(gt_boxes_only, pred_workers, iou_threshold=thr)
            person_counts[thr][0] += tp
            person_counts[thr][1] += fp
            person_counts[thr][2] += fn

        # Match GT persons -> WorkerPPEStatus at IoU >= 0.30 for attribute/tracking/temporal metrics.
        matched_gt_to_status: dict[int, Any] = {}
        used_status_idx: set[int] = set()
        status_order = sorted(
            range(len(ppe_statuses)),
            key=lambda i: ppe_statuses[i].worker.confidence,
            reverse=True,
        )
        for si in status_order:
            sb = ppe_statuses[si].worker.bbox
            sbox = (sb.x1, sb.y1, sb.x2, sb.y2)
            best_iou = 0.0
            best_gi = -1
            for gi, gp in enumerate(gt_persons):
                if gi in matched_gt_to_status:
                    continue
                val = compute_iou(sbox, gp["_px_box"])
                if val > best_iou:
                    best_iou = val
                    best_gi = gi
            if best_gi >= 0 and best_iou >= 0.30:
                matched_gt_to_status[best_gi] = ppe_statuses[si]
                used_status_idx.add(si)

        # Build lookup of confirmed event types emitted for each predicted track_id this frame.
        confirmed_by_pred_tid: set[tuple[int | None, str]] = {
            (c.track_id, c.event_type.value) for c in confirmed
        }

        matched_gt_tids_this_frame: set[int] = set()
        for gi, gp in enumerate(gt_persons):
            raw_gt_tid = gp.get("track_id")
            gt_tid = int(raw_gt_tid) if isinstance(raw_gt_tid, int) else None
            if gt_tid is not None:
                gt_track_ids_seen.add(gt_tid)

            status = matched_gt_to_status.get(gi)
            if status is None:
                if gt_tid is not None and gt_tid in ever_matched_gt:
                    currently_lost_gt.add(gt_tid)
                continue

            if gt_tid is not None:
                matched_gt_tids_this_frame.add(gt_tid)
                if gt_tid in currently_lost_gt:
                    fragmentations += 1
                    currently_lost_gt.discard(gt_tid)
                ever_matched_gt.add(gt_tid)
                if status.worker.track_id is not None:
                    ptid = int(status.worker.track_id)
                    if gt_tid in last_pred_tid_for_gt and last_pred_tid_for_gt[gt_tid] != ptid:
                        id_switches += 1
                    last_pred_tid_for_gt[gt_tid] = ptid

            for attr, bucket, event_type in (
                ("helmet", helmet_bucket, IncidentEventType.MISSING_HELMET.value),
                ("vest", vest_bucket, IncidentEventType.MISSING_REFLECTIVE_JACKET.value),
            ):
                gt_state = str(gp.get(f"{attr}_state", "unseen"))
                pred_state = status.helmet_status if attr == "helmet" else status.vest_status

                if gt_state == "unseen":
                    bucket["unseen_total"] += 1
                    if pred_state == "violation":
                        src = _classify_violation_source(status, attr)
                        bucket[f"unseen_fp_violation_{src}"] += 1
                    elif pred_state == "compliant":
                        bucket["unseen_pred_compliant"] += 1
                    else:
                        bucket["unseen_pred_unsupported"] += 1
                elif gt_state in ("worn", "not_worn"):
                    if pred_state == "violation":
                        src = _classify_violation_source(status, attr)
                        bucket[f"gt_{gt_state}_pred_violation_{src}"] += 1
                    elif pred_state == "compliant":
                        bucket[f"gt_{gt_state}_pred_compliant"] += 1
                    else:
                        bucket[f"gt_{gt_state}_pred_unsupported"] += 1

                if gt_tid is not None and pred_state in ("compliant", "violation"):
                    key = (gt_tid, attr)
                    if key in last_raw_state:
                        raw_transitions += 1
                        if last_raw_state[key] != pred_state:
                            raw_flips += 1
                    last_raw_state[key] = pred_state

                if gt_tid is not None:
                    ep_key = (gt_tid, event_type)
                    if gt_state == "not_worn":
                        episode_start_ts.setdefault(ep_key, ts)
                        if (
                            ep_key not in episode_alerted
                            and (status.worker.track_id, event_type) in confirmed_by_pred_tid
                        ):
                            alert_latencies.append(round(ts - episode_start_ts[ep_key], 4))
                            episode_alerted.add(ep_key)
                    elif gt_state == "worn":
                        episode_start_ts.pop(ep_key, None)
                        episode_alerted.discard(ep_key)

        for gt_tid in gt_track_ids_seen:
            if gt_tid not in matched_gt_tids_this_frame and gt_tid in ever_matched_gt:
                currently_lost_gt.add(gt_tid)

    stats = video_result.get("stats") or {}
    infer_ms = float(stats.get("inference_ms", 0.0))
    total_ms = float(stats.get("total_ms", 0.0))
    n_frames = len(frames)

    return {
        "clip_id": clip.clip_id,
        "site_id": clip.site_id,
        "split_role": clip.split_role,
        "sampled_frames": n_frames,
        "gt_frames_matched": len([f for f in frames if int(f["frame_index"]) in gt_frames]),
        "person_iou_030": _prf(*person_counts[0.30]),
        "person_iou_050": _prf(*person_counts[0.50]),
        "helmet_attributes": _finalize_attr_bucket(helmet_bucket),
        "vest_attributes": _finalize_attr_bucket(vest_bucket),
        "tracking": {
            "unique_gt_tracks": len(gt_track_ids_seen),
            "unique_pred_tracks": len(pred_track_ids_seen),
            "track_count_ratio": (
                round(len(pred_track_ids_seen) / len(gt_track_ids_seen), 4)
                if gt_track_ids_seen
                else None
            ),
            "id_switches": id_switches,
            "fragmentations": fragmentations,
        },
        "temporal": {
            "raw_candidate_count": raw_candidate_total,
            "confirmed_alert_count": confirmed_alert_count,
            "suppressed_by_cooldown_est": suppressed_by_cooldown,
            "raw_transitions": raw_transitions,
            "raw_flips": raw_flips,
            "raw_flip_rate": round(raw_flips / raw_transitions, 4) if raw_transitions > 0 else None,
            "alert_latencies_seconds": alert_latencies,
            "alert_latency_mean_s": (
                round(statistics.mean(alert_latencies), 4) if alert_latencies else None
            ),
        },
        "latency": {
            "inference_ms_total": round(infer_ms, 2),
            "wall_ms_total": round(total_ms, 2),
            "ms_per_frame_mean": round(infer_ms / n_frames, 2) if n_frames > 0 else None,
        },
    }


def _aggregate_video_metrics(clip_reports: list[dict[str, Any]]) -> dict[str, Any]:
    if not clip_reports:
        return {"clip_count": 0}
    p30 = [sum(c["person_iou_030"][k] for c in clip_reports) for k in ("tp", "fp", "fn")]
    p50 = [sum(c["person_iou_050"][k] for c in clip_reports) for k in ("tp", "fp", "fn")]

    helmet_agg = _empty_attr_bucket()
    vest_agg = _empty_attr_bucket()
    for c in clip_reports:
        for k in helmet_agg:
            helmet_agg[k] += c["helmet_attributes"][k]
            vest_agg[k] += c["vest_attributes"][k]

    gt_tracks = sum(c["tracking"]["unique_gt_tracks"] for c in clip_reports)
    pred_tracks = sum(c["tracking"]["unique_pred_tracks"] for c in clip_reports)
    raw_trans = sum(c["temporal"]["raw_transitions"] for c in clip_reports)
    raw_flips = sum(c["temporal"]["raw_flips"] for c in clip_reports)
    all_latencies = [
        lat for c in clip_reports for lat in c["temporal"]["alert_latencies_seconds"]
    ]
    total_frames = sum(c["sampled_frames"] for c in clip_reports)
    total_infer_ms = sum(c["latency"]["inference_ms_total"] for c in clip_reports)

    return {
        "clip_count": len(clip_reports),
        "sampled_frames": total_frames,
        "person_iou_030": _prf(*p30),
        "person_iou_050": _prf(*p50),
        "helmet_attributes": _finalize_attr_bucket(helmet_agg),
        "vest_attributes": _finalize_attr_bucket(vest_agg),
        "tracking": {
            "unique_gt_tracks": gt_tracks,
            "unique_pred_tracks": pred_tracks,
            "track_count_ratio": round(pred_tracks / gt_tracks, 4) if gt_tracks > 0 else None,
            "id_switches": sum(c["tracking"]["id_switches"] for c in clip_reports),
            "fragmentations": sum(c["tracking"]["fragmentations"] for c in clip_reports),
        },
        "temporal": {
            "raw_candidate_count": sum(c["temporal"]["raw_candidate_count"] for c in clip_reports),
            "confirmed_alert_count": sum(
                c["temporal"]["confirmed_alert_count"] for c in clip_reports
            ),
            "suppressed_by_cooldown_est": sum(
                c["temporal"]["suppressed_by_cooldown_est"] for c in clip_reports
            ),
            "raw_flip_rate": round(raw_flips / raw_trans, 4) if raw_trans > 0 else None,
            "alert_latency_mean_s": (
                round(statistics.mean(all_latencies), 4) if all_latencies else None
            ),
        },
        "latency": {
            "inference_ms_total": round(total_infer_ms, 2),
            "ms_per_frame_mean": (
                round(total_infer_ms / total_frames, 2) if total_frames > 0 else None
            ),
        },
    }


def _load_clip_gt_frames(vault_root: Path, clip: ClipSpec) -> dict[int, dict[str, Any]]:
    meta_dir = (vault_root / clip.meta_dir.replace("\\", "/")).resolve()
    if vault_root not in meta_dir.parents and meta_dir != vault_root:
        raise ValueError(f"Clip '{clip.clip_id}': meta_dir escapes vault root.")
    out: dict[int, dict[str, Any]] = {}
    if not meta_dir.is_dir():
        return out
    for mp in sorted(meta_dir.glob("*.json")):
        resolved = mp.resolve()
        if vault_root not in resolved.parents:
            continue
        meta = _read_meta(resolved)
        fidx = meta.get("frame_index")
        if isinstance(fidx, int) and not isinstance(fidx, bool):
            out[fidx] = meta
    return out


def _render_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# SafeSite AI — Pilot Evaluation Report",
        "",
        f"- **Worker mode:** `{report['worker_mode']}`",
        f"- **Generated (UTC):** `{report['generated_at_utc']}`",
        f"- **Split leak gate:** `{'PASS' if report['leak_gate']['passed'] else 'FAIL'}`",
        f"- **DEV sites:** `{', '.join(report['leak_gate']['dev_sites']) or 'none'}`",
        f"- **TEST sites:** `{', '.join(report['leak_gate']['test_sites']) or 'none'}`",
        "",
        "> Do NOT merge DEV and TEST metrics when making readiness decisions.",
        "",
    ]
    for split_name in ("dev", "test"):
        split = report["splits"][split_name]
        kf = split["keyframe_5class"]
        vid = split["video_pipeline"]
        lines.extend(
            [
                f"## {split_name.upper()} Split",
                "",
                f"- Keyframes evaluated: `{kf['keyframes_evaluated']}`",
                (
                    f"- 5-class mAP50 (`IoU >= 0.50`, classes with GT={kf['num_classes_with_gt']}): "
                    f"`{kf['map50']}`"
                ),
                "",
                "| Class | GT | Pred | TP | FP | FN | P | R | F1 | AP50 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for cname, stats in kf["classes"].items():
            lines.append(
                f"| `{cname}` | {stats['gt_count']} | {stats['pred_count']} | "
                f"{stats['tp']} | {stats['fp']} | {stats['fn']} | "
                f"{stats['precision']} | {stats['recall']} | {stats['f1']} | {stats['ap50']} |"
            )
        lines.append("")
        if vid.get("clip_count", 0) > 0:
            lines.extend(
                [
                    "### End-to-End Video Pipeline Summary",
                    "",
                    f"- Clips: `{vid['clip_count']}` | Sampled frames: `{vid['sampled_frames']}`",
                    (
                        f"- Person `IoU>=0.30` P/R/F1: `{vid['person_iou_030']['precision']}` / "
                        f"`{vid['person_iou_030']['recall']}` / `{vid['person_iou_030']['f1']}`"
                    ),
                    (
                        f"- Person `IoU>=0.50` P/R/F1: `{vid['person_iou_050']['precision']}` / "
                        f"`{vid['person_iou_050']['recall']}` / `{vid['person_iou_050']['f1']}`"
                    ),
                    (
                        f"- Helmet unseen FP rate: `{vid['helmet_attributes']['unseen_fp_rate']}` "
                        f"(explicit={vid['helmet_attributes']['unseen_fp_violation_explicit']}, "
                        f"fallback={vid['helmet_attributes']['unseen_fp_violation_fallback']})"
                    ),
                    (
                        f"- Vest unseen FP rate: `{vid['vest_attributes']['unseen_fp_rate']}` "
                        f"(explicit={vid['vest_attributes']['unseen_fp_violation_explicit']}, "
                        f"fallback={vid['vest_attributes']['unseen_fp_violation_fallback']})"
                    ),
                    (
                        f"- Tracking ratio / IDSW / FRAG: `{vid['tracking']['track_count_ratio']}` / "
                        f"`{vid['tracking']['id_switches']}` / `{vid['tracking']['fragmentations']}`"
                    ),
                    (
                        f"- Temporal raw flip rate / confirmed alerts / cooldown-suppressed est: "
                        f"`{vid['temporal']['raw_flip_rate']}` / "
                        f"`{vid['temporal']['confirmed_alert_count']}` / "
                        f"`{vid['temporal']['suppressed_by_cooldown_est']}`"
                    ),
                    f"- Mean alert latency (s): `{vid['temporal']['alert_latency_mean_s']}`",
                    f"- Mean inference latency (ms/frame): `{vid['latency']['ms_per_frame_mean']}`",
                    "",
                ]
            )
    return "\n".join(lines)


def run_pilot_evaluation(
    *,
    vault_root: Path,
    manifest_path: Path,
    output_dir: Path,
    worker_client: VisionWorkerLike,
    worker_mode: str,
    ref_hashes_csv: Path | None = None,
    confidence_threshold: float = 0.35,
    frame_interval: int = 5,
    temporal_window_frames: int = 3,
    cooldown_seconds: float = 30.0,
    max_dhash_distance: int = 6,
    allow_synthetic_test: bool = False,
) -> dict[str, Any]:
    """Execute strict leak-gated DEV/TEST pilot evaluation and write JSON/MD reports only."""
    resolved_vault = validate_vault_root(
        vault_root,
        allow_synthetic_test=allow_synthetic_test,
        require_windows_v_drive=not allow_synthetic_test,
    )
    output_target = output_dir.resolve()
    probe_dir = output_target
    while not probe_dir.exists() and probe_dir.parent != probe_dir:
        probe_dir = probe_dir.parent
    validate_vault_root(
        probe_dir,
        allow_synthetic_test=allow_synthetic_test,
        require_windows_v_drive=False,
    )
    output_target.mkdir(parents=True, exist_ok=True)
    resolved_out = validate_vault_root(
        output_target,
        allow_synthetic_test=allow_synthetic_test,
        require_windows_v_drive=False,
    )

    clips = load_clips_manifest(manifest_path)
    leak_gate = check_split_and_ref_leaks(
        resolved_vault,
        clips,
        ref_hashes_csv=ref_hashes_csv,
        max_dhash_distance=max_dhash_distance,
    )
    backend = _load_backend_modules()

    keyframe_records_by_split: dict[str, list[dict[str, Any]]] = {"dev": [], "test": []}
    video_reports_by_split: dict[str, list[dict[str, Any]]] = {"dev": [], "test": []}
    image_latencies_ms: list[float] = []

    try:
        for clip in clips:
            # 1) 5-class keyframe detection metrics
            for img_path in _iter_clip_keyframes(resolved_vault, clip):
                t0 = time.perf_counter()
                det_res = worker_client.detect_image(
                    image_path=img_path,
                    confidence_threshold=confidence_threshold,
                )
                elapsed_ms = float(det_res.get("latency_ms", (time.perf_counter() - t0) * 1000.0))
                image_latencies_ms.append(elapsed_ms)

                width = int(det_res["image_width"])
                height = int(det_res["image_height"])
                label_rel = (Path(clip.labels_dir) / f"{img_path.stem}.txt").as_posix()
                try:
                    label_path = resolve_contained_file(
                        resolved_vault,
                        label_rel,
                        allowed_exts=frozenset({".txt"}),
                        must_exist=True,
                    )
                    gt_boxes = _read_gt_yolo_boxes(label_path, width, height)
                except FileNotFoundError:
                    gt_boxes = []

                keyframe_records_by_split[clip.split_role].append(
                    {
                        "clip_id": clip.clip_id,
                        "frame_name": img_path.name,
                        "gt_boxes": gt_boxes,
                        "pred_boxes": det_res.get("detections") or [],
                    }
                )

            # 2) End-to-end video pipeline metrics (if video exists in vault)
            if clip.video_rel_path:
                video_path = resolve_contained_file(
                    resolved_vault,
                    clip.video_rel_path,
                    allowed_exts=SUPPORTED_VIDEO_EXTS,
                    must_exist=True,
                )
                vid_res = worker_client.process_video(
                    video_path=video_path,
                    frame_interval=frame_interval,
                    confidence_threshold=confidence_threshold,
                    enable_tracking=True,
                )
                gt_frames = _load_clip_gt_frames(resolved_vault, clip)
                clip_vid_report = evaluate_clip_video_pipeline(
                    clip=clip,
                    video_result=vid_res,
                    gt_frames=gt_frames,
                    confidence_threshold=confidence_threshold,
                    temporal_window_frames=temporal_window_frames,
                    cooldown_seconds=cooldown_seconds,
                    backend=backend,
                )
                video_reports_by_split[clip.split_role].append(clip_vid_report)
    finally:
        worker_client.shutdown()

    report: dict[str, Any] = {
        "schema_version": "1.0",
        "worker_mode": worker_mode,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "parameters": {
            "confidence_threshold": confidence_threshold,
            "frame_interval": frame_interval,
            "temporal_window_frames": temporal_window_frames,
            "cooldown_seconds": cooldown_seconds,
        },
        "leak_gate": leak_gate,
        "keyframe_latency_ms": {
            "count": len(image_latencies_ms),
            "mean": round(statistics.mean(image_latencies_ms), 2) if image_latencies_ms else None,
            "p50": _percentile(image_latencies_ms, 50.0),
            "p95": _percentile(image_latencies_ms, 95.0),
        },
        "splits": {
            "dev": {
                "keyframe_5class": evaluate_keyframe_records(keyframe_records_by_split["dev"]),
                "video_pipeline": _aggregate_video_metrics(video_reports_by_split["dev"]),
                "per_clip_video": video_reports_by_split["dev"],
            },
            "test": {
                "keyframe_5class": evaluate_keyframe_records(keyframe_records_by_split["test"]),
                "video_pipeline": _aggregate_video_metrics(video_reports_by_split["test"]),
                "per_clip_video": video_reports_by_split["test"],
            },
        },
    }

    json_path = resolved_out / "pilot_eval_report.json"
    md_path = resolved_out / "pilot_eval_report.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown_report(report) + "\n", encoding="utf-8")
    return report


class _SyntheticDryRunWorker:
    """Deterministic zero-model mock worker strictly for ``--dry-run-mock`` smoke checks."""

    def detect_image(self, *, image_path: Path, **_: Any) -> dict[str, Any]:
        return {
            "model_name": "SYNTHETIC_MOCK_NOT_BEST_PT",
            "model_architecture": "mock",
            "device": "mock",
            "imgsz": 640,
            "image_width": 640,
            "image_height": 360,
            "detections": [],
            "capabilities": {
                "class_names": list(CLASS_ID_TO_NAME.values()),
                "supports_person": True,
                "supports_helmet": True,
                "supports_no_helmet": True,
                "supports_vest": True,
                "supports_no_vest": True,
            },
            "latency_ms": 0.1,
            "model_load_ms": 0.0,
        }

    def process_video(self, *, video_path: Path, **_: Any) -> dict[str, Any]:
        return {
            "model_name": "SYNTHETIC_MOCK_NOT_BEST_PT",
            "model_architecture": "mock",
            "device": "mock",
            "tracker": "mock",
            "imgsz": 640,
            "capabilities": {
                "class_names": list(CLASS_ID_TO_NAME.values()),
                "supports_person": True,
                "supports_helmet": True,
                "supports_no_helmet": True,
                "supports_vest": True,
                "supports_no_vest": True,
            },
            "sampled_frames": 0,
            "detections_recorded": 0,
            "frames": [],
            "stats": {"inference_ms": 0.0, "total_ms": 0.0, "model_load_ms": 0.0},
        }

    def shutdown(self) -> None:
        return


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SafeSite AI isolated pilot evaluation runner (zero-Docker)"
    )
    parser.add_argument("--vault-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ref-hashes-csv", type=Path, default=None)
    parser.add_argument("--model-path", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--confidence", type=float, default=0.35)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--frame-interval", type=int, default=5)
    parser.add_argument("--temporal-window", type=int, default=3)
    parser.add_argument("--cooldown-seconds", type=float, default=30.0)
    parser.add_argument("--dry-run-mock", action="store_true")
    parser.add_argument("--run-real-worker", action="store_true")
    parser.add_argument("--allow-synthetic-test", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.dry_run_mock == args.run_real_worker:
        print(
            "ERROR: Specify exactly one of --dry-run-mock or --run-real-worker.",
            file=sys.stderr,
        )
        return 2
    if args.run_real_worker and args.allow_synthetic_test:
        print(
            "ERROR: --run-real-worker cannot be combined with --allow-synthetic-test.",
            file=sys.stderr,
        )
        return 2

    try:
        resolved_vault = validate_vault_root(
            args.vault_root,
            allow_synthetic_test=args.allow_synthetic_test,
            require_windows_v_drive=not args.allow_synthetic_test,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.dry_run_mock:
        worker: VisionWorkerLike = _SyntheticDryRunWorker()
        worker_mode = "synthetic_mock"
    else:
        backend = _load_backend_modules()
        VisionWorkerClient = backend["VisionWorkerClient"]
        worker = VisionWorkerClient(
            cwd=BACKEND_ROOT,
            model_path=str(args.model_path.resolve()),
            confidence_threshold=args.confidence,
            iou_threshold=args.iou,
            tracker="bytetrack.yaml",
            default_imgsz=args.imgsz,
            approved_dirs=[resolved_vault],
        )
        worker_mode = "isolated_vision_worker"

    try:
        run_pilot_evaluation(
            vault_root=resolved_vault,
            manifest_path=args.manifest,
            output_dir=args.output_dir,
            worker_client=worker,
            worker_mode=worker_mode,
            ref_hashes_csv=args.ref_hashes_csv,
            confidence_threshold=args.confidence,
            frame_interval=args.frame_interval,
            temporal_window_frames=args.temporal_window,
            cooldown_seconds=args.cooldown_seconds,
            allow_synthetic_test=args.allow_synthetic_test,
        )
    except (ValueError, TypeError, OSError, RuntimeError, KeyError, csv.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"Pilot evaluation complete (mode={worker_mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
