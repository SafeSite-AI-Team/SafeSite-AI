"""Offline localhost-only annotation server for SafeSite AI pilot keyframes.

Zero-Docker, zero-new-install tool built strictly on the Python standard library.
- Binds strictly to ``127.0.0.1`` (rejects non-loopback hosts).
- Refuses ``OneDrive`` / repository paths unless ``--allow-synthetic-test`` is passed
  (and on Windows requires ``V:\\`` for real pilot data).
- Writes exact 5-class YOLO ``.txt`` labels validated with ``validate_yolo_label_file()``
  plus sidecar JSON metadata capturing ``track_id``, ``helmet_state``, ``vest_state``
  (``worn`` / ``not_worn`` / ``unseen``), ``distance_bin``, ``hard_negative``, and QA status.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

if __package__ in (None, ""):
    _repo_root = str(Path(__file__).resolve().parents[2])
    if _repo_root not in sys.path:
        sys.path.insert(0, _repo_root)
    from training.dataset_prep.annotations import validate_yolo_label_file
    from training.dataset_prep.schema import (
        CLASS_ID_TO_NAME,
        NUM_CLASSES,
        SAFESITE_TARGET_CLASS_IDS,
        SUPPORTED_IMAGE_EXTS,
    )
else:
    from .annotations import validate_yolo_label_file
    from .schema import (
        CLASS_ID_TO_NAME,
        NUM_CLASSES,
        SAFESITE_TARGET_CLASS_IDS,
        SUPPORTED_IMAGE_EXTS,
    )

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_UI_PATH = Path(__file__).resolve().parent / "annotator_ui.html"
LOOPBACK_HOST = "127.0.0.1"
MAX_REQUEST_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB ceiling for annotation payloads.

TARGET_CLASSES: tuple[dict[str, Any], ...] = tuple(
    {"id": cid, "name": CLASS_ID_TO_NAME[cid]} for cid in SAFESITE_TARGET_CLASS_IDS
)
ALLOWED_CLASS_IDS: frozenset[int] = frozenset(SAFESITE_TARGET_CLASS_IDS)

VALID_PPE_STATES: tuple[str, ...] = ("worn", "not_worn", "unseen")
VALID_DISTANCE_BINS: tuple[str, ...] = ("near", "mid", "far", "unknown")
VALID_REVIEW_STATUSES: tuple[str, ...] = (
    "unlabeled",
    "in_progress",
    "labeled",
    "reviewed",
    "ambiguous",
)
VALID_QA_FILTERS: frozenset[str] = frozenset(
    {"all", "unreviewed", "needs_qa", "no_ppe", "unseen", "ambiguous"}
)
NO_PPE_CLASS_IDS: frozenset[int] = frozenset({6, 11})

_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    (
        "Content-Security-Policy",
        (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'"
        ),
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
)


def _is_onedrive_path(resolved: Path) -> bool:
    for part in resolved.parts:
        low = part.lower()
        if low == "onedrive" or low.startswith(("onedrive -", "onedrive_")):
            return True
    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            try:
                od_root = Path(raw).resolve()
            except OSError:
                continue
            if resolved == od_root or od_root in resolved.parents:
                return True
    return False


def validate_vault_root(
    vault_root: Path,
    *,
    allow_synthetic_test: bool = False,
    require_windows_v_drive: bool = False,
) -> Path:
    """Resolve and enforce strict containment rules for the annotation root directory."""
    raw = str(vault_root)
    if not raw.strip() or "\x00" in raw:
        raise ValueError("Vault root path is empty or contains null bytes.")

    resolved = vault_root.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError(f"Vault root directory does not exist: {resolved.name}")

    if not allow_synthetic_test:
        repo_resolved = REPO_ROOT.resolve()
        if resolved == repo_resolved or repo_resolved in resolved.parents:
            raise ValueError(
                "Refusing to store pilot annotations inside the repository without "
                "--allow-synthetic-test."
            )
        if _is_onedrive_path(resolved):
            raise ValueError(
                "Refusing to operate inside a OneDrive-synced directory without "
                "--allow-synthetic-test."
            )
        if require_windows_v_drive and os.name == "nt" and resolved.drive.upper() != "V:":
            raise ValueError(
                "Real pilot data must reside strictly inside the mounted VeraCrypt V:\\ vault."
            )

    return resolved


def resolve_contained_file(
    root: Path,
    raw_rel: str,
    *,
    allowed_exts: frozenset[str] | None = None,
    must_exist: bool = True,
) -> Path:
    """Resolve a relative path strictly inside ``root`` and block traversal/symlinks."""
    if not raw_rel or "\x00" in raw_rel:
        raise ValueError("Path is empty or contains null bytes.")
    norm = raw_rel.replace("\\", "/")
    if (
        norm.startswith("/")
        or ".." in norm.split("/")
        or (len(norm) >= 2 and norm[1] == ":")
    ):
        raise ValueError("Unsafe relative path rejected.")

    root_resolved = root.resolve()
    candidate = (root_resolved / norm).resolve()
    if root_resolved not in candidate.parents:
        raise ValueError("Resolved path escapes vault root.")

    if allowed_exts is not None and candidate.suffix.lower() not in allowed_exts:
        raise ValueError(f"Unsupported file extension: {candidate.suffix.lower()}")

    if must_exist and not candidate.is_file():
        raise FileNotFoundError("Requested file does not exist.")
    return candidate


def _atomic_write_text(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".safesite_tmp_",
        suffix=target.suffix,
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _sanitize_opaque_id(value: Any, field_name: str, *, max_len: int = 64) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length ({max_len}).")
    if _CONTROL_CHAR_RE.search(cleaned):
        raise ValueError(f"{field_name} contains invalid control characters.")
    if _EMAIL_RE.search(cleaned):
        raise ValueError(f"{field_name} must be an opaque ID, not an email address.")
    return cleaned


def _sanitize_notes(value: Any, *, max_len: int = 1000) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("notes must be a string.")
    cleaned = value.replace("\x00", "").strip()
    if len(cleaned) > max_len:
        raise ValueError(f"notes exceeds maximum length ({max_len}).")
    if _EMAIL_RE.search(cleaned):
        raise ValueError("notes must not contain email addresses or personal identifiers.")
    return cleaned


def _parse_track_id(value: Any, field_name: str = "track_id") -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} must be a non-negative integer or null.")
    return value


def _validate_norm_box(xc: Any, yc: Any, w: Any, h: Any) -> tuple[float, float, float, float]:
    vals: list[float] = []
    for name, raw in (("xc", xc), ("yc", yc), ("w", w), ("h", h)):
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise TypeError(f"Box coordinate '{name}' must be numeric.")
        fval = float(raw)
        if not math.isfinite(fval):
            raise ValueError(f"Box coordinate '{name}' must be finite.")
        vals.append(fval)
    fxc, fyc, fw, fh = vals
    if not (0.0 <= fxc <= 1.0 and 0.0 <= fyc <= 1.0):
        raise ValueError("Box center (xc, yc) must be in [0, 1].")
    if not (0.0 < fw <= 1.0 and 0.0 < fh <= 1.0):
        raise ValueError("Box size (w, h) must be in (0, 1].")
    return fxc, fyc, fw, fh


def _read_yolo_boxes(label_path: Path) -> list[dict[str, Any]]:
    if not label_path.is_file():
        return []
    boxes: list[dict[str, Any]] = []
    for raw_line in label_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw_line.strip().split()
        if len(parts) != 5:
            continue
        try:
            cid = int(parts[0])
            xc, yc, bw, bh = (float(p) for p in parts[1:])
        except ValueError:
            continue
        if cid not in ALLOWED_CLASS_IDS:
            continue
        if not all(math.isfinite(v) for v in (xc, yc, bw, bh)):
            continue
        boxes.append(
            {
                "class_id": cid,
                "class_name": CLASS_ID_TO_NAME[cid],
                "xc": round(xc, 6),
                "yc": round(yc, 6),
                "w": round(bw, 6),
                "h": round(bh, 6),
                "track_id": None,
                "state": None,
            }
        )
    return boxes


def _default_meta(frame_rel: str, clip_id: str, frame_index: int | None) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "clip_id": clip_id,
        "relative_image_path": frame_rel,
        "frame_index": frame_index,
        "timestamp_seconds": None,
        "boxes": [],
        "persons": [],
        "review_status": "unlabeled",
        "annotator_id": "",
        "reviewer_id": "",
        "notes": "",
        "updated_at_utc": None,
    }


def _infer_frame_index(stem: str) -> int | None:
    match = re.search(r"(\d+)$", stem)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _contains_traversal_text(raw_target: str) -> bool:
    decoded = unquote(raw_target)
    if "\x00" in decoded or "\\" in decoded:
        return True
    parsed = urlparse(decoded)
    if ".." in parsed.path.split("/"):
        return True
    query_values = parse_qs(parsed.query, keep_blank_values=True).values()
    return any(".." in val.split("/") for values in query_values for val in values)


class AnnotatorStore:
    """Vault-scoped image, YOLO label, and sidecar attribute metadata manager."""

    def __init__(self, vault_root: Path, *, mode: str = "vault") -> None:
        self.vault_root = vault_root.resolve()
        self.mode = mode
        if (self.vault_root / "images").is_dir():
            self.images_dir = (self.vault_root / "images").resolve()
        elif (self.vault_root / "keyframes").is_dir():
            self.images_dir = (self.vault_root / "keyframes").resolve()
        else:
            self.images_dir = self.vault_root

        self.labels_dir = (self.vault_root / "labels").resolve()
        self.meta_dir = (self.vault_root / "meta").resolve()
        self._frames: list[dict[str, Any]] = self._discover_frames()

    def _discover_frames(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for path in sorted(self.images_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                continue
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if self.vault_root not in resolved.parents:
                continue
            rel_from_images = resolved.relative_to(self.images_dir)
            rel_from_vault = resolved.relative_to(self.vault_root)
            rel_stem = rel_from_images.with_suffix("")
            clip_id = rel_from_images.parts[0] if len(rel_from_images.parts) > 1 else "default"
            entries.append(
                {
                    "id": len(entries),
                    "stem": rel_from_images.stem,
                    "clip_id": clip_id,
                    "rel_image": rel_from_vault.as_posix(),
                    "rel_label": (Path("labels") / rel_stem.with_suffix(".txt")).as_posix(),
                    "rel_meta": (Path("meta") / rel_stem.with_suffix(".json")).as_posix(),
                    "frame_index": _infer_frame_index(rel_from_images.stem),
                }
            )
        return entries

    @property
    def frame_count(self) -> int:
        return len(self._frames)

    def _entry(self, frame_id: int) -> dict[str, Any]:
        if frame_id < 0 or frame_id >= len(self._frames):
            raise IndexError("Frame ID out of range.")
        return self._frames[frame_id]

    def _load_meta_dict(self, entry: dict[str, Any]) -> dict[str, Any]:
        try:
            meta_path = resolve_contained_file(
                self.vault_root,
                entry["rel_meta"],
                allowed_exts=frozenset({".json"}),
                must_exist=True,
            )
        except FileNotFoundError:
            return _default_meta(entry["rel_image"], entry["clip_id"], entry["frame_index"])
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return _default_meta(entry["rel_image"], entry["clip_id"], entry["frame_index"])
        if not isinstance(data, dict):
            return _default_meta(entry["rel_image"], entry["clip_id"], entry["frame_index"])
        merged = _default_meta(entry["rel_image"], entry["clip_id"], entry["frame_index"])
        merged.update(data)
        return merged

    def _frame_flags(self, entry: dict[str, Any]) -> dict[str, Any]:
        boxes = self._load_boxes(entry)
        meta = self._load_meta_dict(entry)
        persons = meta.get("persons") if isinstance(meta.get("persons"), list) else []

        has_no_ppe = any(b["class_id"] in NO_PPE_CLASS_IDS for b in boxes) or any(
            isinstance(p, dict)
            and (p.get("helmet_state") == "not_worn" or p.get("vest_state") == "not_worn")
            for p in persons
        )
        has_unseen = any(
            isinstance(p, dict)
            and (p.get("helmet_state") == "unseen" or p.get("vest_state") == "unseen")
            for p in persons
        )
        has_hard_neg = any(
            isinstance(p, dict) and bool(p.get("hard_negative")) for p in persons
        )
        review_status = str(meta.get("review_status", "unlabeled"))
        if review_status not in VALID_REVIEW_STATUSES:
            review_status = "unlabeled"
        needs_qa = has_no_ppe or has_unseen or has_hard_neg or review_status == "ambiguous"
        return {
            "id": entry["id"],
            "name": entry["stem"],
            "clip_id": entry["clip_id"],
            "rel_image": entry["rel_image"],
            "frame_index": meta.get("frame_index"),
            "box_count": len(boxes),
            "has_no_ppe": has_no_ppe,
            "has_unseen": has_unseen,
            "has_hard_negative": has_hard_neg,
            "review_status": review_status,
            "needs_qa": needs_qa,
        }

    def _load_boxes(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            label_path = resolve_contained_file(
                self.vault_root,
                entry["rel_label"],
                allowed_exts=frozenset({".txt"}),
                must_exist=True,
            )
        except FileNotFoundError:
            return []
        return _read_yolo_boxes(label_path)

    def list_frames(self, qa_filter: str = "all") -> list[dict[str, Any]]:
        flt = qa_filter.strip().lower() or "all"
        if flt not in VALID_QA_FILTERS:
            raise ValueError(f"Unsupported QA filter '{qa_filter}'.")
        predicates = {
            "all": lambda _info: True,
            "unreviewed": lambda info: info["review_status"] in ("unlabeled", "in_progress"),
            "needs_qa": lambda info: bool(info["needs_qa"]),
            "no_ppe": lambda info: bool(info["has_no_ppe"]),
            "unseen": lambda info: bool(info["has_unseen"]),
            "ambiguous": lambda info: info["review_status"] == "ambiguous",
        }
        keep = predicates[flt]
        return [info for entry in self._frames if keep(info := self._frame_flags(entry))]

    def get_image_bytes(self, frame_id: int) -> tuple[bytes, str]:
        entry = self._entry(frame_id)
        image_path = resolve_contained_file(
            self.vault_root,
            entry["rel_image"],
            allowed_exts=SUPPORTED_IMAGE_EXTS,
            must_exist=True,
        )
        mime = _MIME_TYPES.get(image_path.suffix.lower(), "application/octet-stream")
        return image_path.read_bytes(), mime

    def get_annotation(self, frame_id: int) -> dict[str, Any]:
        entry = self._entry(frame_id)
        boxes = self._load_boxes(entry)
        meta = self._load_meta_dict(entry)
        meta_boxes = meta.get("boxes") if isinstance(meta.get("boxes"), list) else []
        for idx, box in enumerate(boxes):
            if idx < len(meta_boxes) and isinstance(meta_boxes[idx], dict):
                raw_tid = meta_boxes[idx].get("track_id")
                raw_state = meta_boxes[idx].get("state")
                if isinstance(raw_tid, int) and not isinstance(raw_tid, bool) and raw_tid >= 0:
                    box["track_id"] = raw_tid
                if isinstance(raw_state, str) and raw_state in VALID_PPE_STATES:
                    box["state"] = raw_state

        validation_dict: dict[str, Any] | None = None
        try:
            label_path = resolve_contained_file(
                self.vault_root,
                entry["rel_label"],
                allowed_exts=frozenset({".txt"}),
                must_exist=True,
            )
            vr = validate_yolo_label_file(label_path, num_classes=NUM_CLASSES)
            validation_dict = {
                "valid": vr.valid,
                "box_count": vr.box_count,
                "class_counts": {str(k): v for k, v in vr.class_counts.items()},
                "errors": list(vr.errors),
                "warnings": list(vr.warnings),
            }
        except FileNotFoundError:
            validation_dict = None

        return {
            "id": entry["id"],
            "name": entry["stem"],
            "clip_id": entry["clip_id"],
            "boxes": boxes,
            "meta": meta,
            "validation": validation_dict,
        }

    def save_annotation(self, frame_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise TypeError("Request body must be a JSON object.")
        entry = self._entry(frame_id)

        raw_boxes = payload.get("boxes")
        if not isinstance(raw_boxes, list):
            raise TypeError("'boxes' must be a list.")

        clean_boxes: list[dict[str, Any]] = []
        yolo_lines: list[str] = []
        for idx, raw_box in enumerate(raw_boxes):
            if not isinstance(raw_box, dict):
                raise TypeError(f"Box {idx} must be an object.")
            raw_cid = raw_box.get("class_id")
            if isinstance(raw_cid, bool) or not isinstance(raw_cid, int):
                raise TypeError(f"Box {idx}: class_id must be an integer.")
            if raw_cid not in ALLOWED_CLASS_IDS:
                raise ValueError(
                    f"Box {idx}: class_id {raw_cid} is not in target classes "
                    f"{sorted(ALLOWED_CLASS_IDS)}."
                )
            xc, yc, bw, bh = _validate_norm_box(
                raw_box.get("xc"),
                raw_box.get("yc"),
                raw_box.get("w"),
                raw_box.get("h"),
            )
            track_id = _parse_track_id(raw_box.get("track_id"), f"Box {idx} track_id")
            raw_state = raw_box.get("state")
            state: str | None = None
            if raw_state is not None and raw_state != "":
                if raw_state not in VALID_PPE_STATES:
                    raise ValueError(f"Box {idx}: invalid state '{raw_state}'.")
                state = str(raw_state)

            clean_boxes.append(
                {
                    "class_id": raw_cid,
                    "class_name": CLASS_ID_TO_NAME[raw_cid],
                    "xc": round(xc, 6),
                    "yc": round(yc, 6),
                    "w": round(bw, 6),
                    "h": round(bh, 6),
                    "track_id": track_id,
                    "state": state,
                }
            )
            yolo_lines.append(f"{raw_cid} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")

        raw_meta = payload.get("meta")
        if raw_meta is None:
            raw_meta = {}
        if not isinstance(raw_meta, dict):
            raise TypeError("'meta' must be an object.")

        raw_persons = raw_meta.get("persons", [])
        if not isinstance(raw_persons, list):
            raise TypeError("'meta.persons' must be a list.")

        clean_persons: list[dict[str, Any]] = []
        for idx, person in enumerate(raw_persons):
            if not isinstance(person, dict):
                raise TypeError(f"Person {idx} must be an object.")
            tid = _parse_track_id(person.get("track_id"), f"Person {idx} track_id")
            h_state = str(person.get("helmet_state", "unseen"))
            v_state = str(person.get("vest_state", "unseen"))
            if h_state not in VALID_PPE_STATES:
                raise ValueError(f"Person {idx}: invalid helmet_state '{h_state}'.")
            if v_state not in VALID_PPE_STATES:
                raise ValueError(f"Person {idx}: invalid vest_state '{v_state}'.")
            dist_bin = str(person.get("distance_bin", "unknown"))
            if dist_bin not in VALID_DISTANCE_BINS:
                raise ValueError(f"Person {idx}: invalid distance_bin '{dist_bin}'.")
            hard_neg = bool(person.get("hard_negative", False))
            bbox_norm: list[float] | None = None
            raw_bn = person.get("bbox_norm")
            if raw_bn is not None:
                if not isinstance(raw_bn, list) or len(raw_bn) != 4:
                    raise ValueError(f"Person {idx}: bbox_norm must be [xc, yc, w, h].")
                bxc, byc, bb_w, bb_h = _validate_norm_box(*raw_bn)
                bbox_norm = [round(bxc, 6), round(byc, 6), round(bb_w, 6), round(bb_h, 6)]
            clean_persons.append(
                {
                    "track_id": tid,
                    "helmet_state": h_state,
                    "vest_state": v_state,
                    "distance_bin": dist_bin,
                    "hard_negative": hard_neg,
                    "bbox_norm": bbox_norm,
                }
            )

        review_status = str(raw_meta.get("review_status", "labeled"))
        if review_status not in VALID_REVIEW_STATUSES:
            raise ValueError(f"Invalid review_status '{review_status}'.")

        frame_index_val = raw_meta.get("frame_index", entry["frame_index"])
        if frame_index_val is not None and (
            isinstance(frame_index_val, bool)
            or not isinstance(frame_index_val, int)
            or frame_index_val < 0
        ):
            raise ValueError("meta.frame_index must be a non-negative integer or null.")

        ts_val = raw_meta.get("timestamp_seconds")
        clean_ts: float | None = None
        if ts_val is not None and ts_val != "":
            if isinstance(ts_val, bool) or not isinstance(ts_val, (int, float)):
                raise ValueError("meta.timestamp_seconds must be numeric or null.")
            if not math.isfinite(float(ts_val)) or float(ts_val) < 0.0:
                raise ValueError("meta.timestamp_seconds must be finite and >= 0.")
            clean_ts = round(float(ts_val), 4)

        annotator_id = _sanitize_opaque_id(raw_meta.get("annotator_id"), "annotator_id")
        reviewer_id = _sanitize_opaque_id(raw_meta.get("reviewer_id"), "reviewer_id")
        notes = _sanitize_notes(raw_meta.get("notes"))

        label_path = resolve_contained_file(
            self.vault_root,
            entry["rel_label"],
            allowed_exts=frozenset({".txt"}),
            must_exist=False,
        )
        meta_path = resolve_contained_file(
            self.vault_root,
            entry["rel_meta"],
            allowed_exts=frozenset({".json"}),
            must_exist=False,
        )

        label_text = ("\n".join(yolo_lines) + "\n") if yolo_lines else ""
        _atomic_write_text(label_path, label_text)
        vr = validate_yolo_label_file(label_path, num_classes=NUM_CLASSES)

        meta_record: dict[str, Any] = {
            "schema_version": "1.0",
            "clip_id": entry["clip_id"],
            "relative_image_path": entry["rel_image"],
            "frame_index": frame_index_val,
            "timestamp_seconds": clean_ts,
            "boxes": [
                {"class_id": b["class_id"], "track_id": b["track_id"], "state": b["state"]}
                for b in clean_boxes
            ],
            "persons": clean_persons,
            "review_status": review_status,
            "annotator_id": annotator_id,
            "reviewer_id": reviewer_id,
            "notes": notes,
            "updated_at_utc": datetime.now(UTC).isoformat(),
        }
        _atomic_write_text(meta_path, json.dumps(meta_record, indent=2) + "\n")

        flags = self._frame_flags(entry)
        return {
            "ok": True,
            "id": entry["id"],
            "box_count": vr.box_count,
            "has_no_ppe": flags["has_no_ppe"],
            "has_unseen": flags["has_unseen"],
            "review_status": flags["review_status"],
            "validation": {
                "valid": vr.valid,
                "box_count": vr.box_count,
                "class_counts": {str(k): v for k, v in vr.class_counts.items()},
                "errors": list(vr.errors),
                "warnings": list(vr.warnings),
            },
        }

    def summary(self) -> dict[str, Any]:
        status_counts = {s: 0 for s in VALID_REVIEW_STATUSES}
        class_counts = {str(cid): 0 for cid in SAFESITE_TARGET_CLASS_IDS}
        no_ppe_frames = 0
        unseen_frames = 0
        hard_neg_frames = 0
        for entry in self._frames:
            info = self._frame_flags(entry)
            status_counts[info["review_status"]] = status_counts.get(info["review_status"], 0) + 1
            if info["has_no_ppe"]:
                no_ppe_frames += 1
            if info["has_unseen"]:
                unseen_frames += 1
            if info["has_hard_negative"]:
                hard_neg_frames += 1
            for box in self._load_boxes(entry):
                key = str(box["class_id"])
                if key in class_counts:
                    class_counts[key] += 1
        return {
            "frame_count": len(self._frames),
            "status_counts": status_counts,
            "class_counts": class_counts,
            "no_ppe_frames": no_ppe_frames,
            "unseen_frames": unseen_frames,
            "hard_negative_frames": hard_neg_frames,
        }


def _make_handler(
    store: AnnotatorStore,
    ui_html_path: Path,
) -> type[BaseHTTPRequestHandler]:
    class LocalAnnotatorHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Silence default request logging so filenames/paths never spam terminal logs.
            return

        def _write_security_headers(self) -> None:
            for header, value in SECURITY_HEADERS:
                self.send_header(header, value)

        def _send_bytes(
            self,
            status: HTTPStatus,
            body: bytes,
            content_type: str,
        ) -> None:
            self.send_response(int(status))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._write_security_headers()
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self._send_bytes(status, raw, "application/json; charset=utf-8")

        def _is_host_allowed(self) -> bool:
            host_header = (self.headers.get("Host") or "").strip().lower()
            if not host_header:
                return True
            host_only = host_header.split(":", 1)[0]
            return host_only == LOOPBACK_HOST

        def _is_origin_allowed(self) -> bool:
            origin = (self.headers.get("Origin") or "").strip().lower()
            if not origin:
                return True
            port = self.server.server_port  # type: ignore[attr-defined]
            return origin == f"http://{LOOPBACK_HOST}:{port}"

        def _parse_frame_id(self, query: dict[str, list[str]]) -> int:
            raw_ids = query.get("id")
            if not raw_ids or len(raw_ids) != 1:
                raise ValueError("Missing or ambiguous frame 'id' parameter.")
            raw = raw_ids[0].strip()
            if not raw.isdigit():
                raise ValueError("Frame 'id' must be a non-negative integer.")
            return int(raw)

        def do_GET(self) -> None:
            if not self._is_host_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Invalid Host header."})
                return
            if _contains_traversal_text(self.path):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Path traversal rejected."})
                return

            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query, keep_blank_values=False)

            if path == "/":
                if not ui_html_path.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "UI template missing."})
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    ui_html_path.read_bytes(),
                    "text/html; charset=utf-8",
                )
                return

            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {"status": "ok", "bind": LOOPBACK_HOST, "mode": store.mode},
                )
                return

            if path == "/api/config":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "mode": store.mode,
                        "frame_count": store.frame_count,
                        "classes": list(TARGET_CLASSES),
                        "ppe_states": list(VALID_PPE_STATES),
                        "distance_bins": list(VALID_DISTANCE_BINS),
                        "review_statuses": list(VALID_REVIEW_STATUSES),
                        "qa_filters": sorted(VALID_QA_FILTERS),
                    },
                )
                return

            if path == "/api/summary":
                self._send_json(HTTPStatus.OK, store.summary())
                return

            if path == "/api/frames":
                qa_filter = (query.get("filter") or ["all"])[0]
                try:
                    frames = store.list_frames(qa_filter)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"frames": frames, "filter": qa_filter})
                return

            if path == "/api/image":
                try:
                    frame_id = self._parse_frame_id(query)
                    data, mime = store.get_image_bytes(frame_id)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except (IndexError, FileNotFoundError):
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Frame not found."})
                    return
                self._send_bytes(HTTPStatus.OK, data, mime)
                return

            if path == "/api/annotation":
                try:
                    frame_id = self._parse_frame_id(query)
                    record = store.get_annotation(frame_id)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except IndexError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Frame not found."})
                    return
                self._send_json(HTTPStatus.OK, record)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

        def do_POST(self) -> None:
            if not self._is_host_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Invalid Host header."})
                return
            if not self._is_origin_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Cross-origin POST rejected."})
                return
            if _contains_traversal_text(self.path):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Path traversal rejected."})
                return

            parsed = urlparse(self.path)
            if parsed.path != "/api/annotation":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                return

            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self._send_json(
                    HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                    {"error": "Content-Type must be application/json."},
                )
                return

            raw_len = self.headers.get("Content-Length", "").strip()
            try:
                content_len = int(raw_len)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length."})
                return
            if content_len < 0 or content_len > MAX_REQUEST_BODY_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": "Request body exceeds size limit."},
                )
                return

            body = self.rfile.read(content_len)
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return

            query = parse_qs(parsed.query, keep_blank_values=False)
            try:
                frame_id = self._parse_frame_id(query)
                result = store.save_annotation(frame_id, payload)
            except (ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except IndexError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Frame not found."})
                return
            self._send_json(HTTPStatus.OK, result)

    return LocalAnnotatorHandler


def build_server(
    store: AnnotatorStore,
    *,
    host: str = LOOPBACK_HOST,
    port: int = 8765,
    ui_html_path: Path = DEFAULT_UI_PATH,
) -> ThreadingHTTPServer:
    """Create a loopback-only HTTP server backed by ``store``."""
    if host != LOOPBACK_HOST:
        raise ValueError(f"Only loopback host '{LOOPBACK_HOST}' is permitted.")
    handler = _make_handler(store, ui_html_path)
    return ThreadingHTTPServer((host, port), handler)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SafeSite AI offline localhost-only keyframe annotator"
    )
    parser.add_argument(
        "--vault-root",
        type=Path,
        required=True,
        help="Root directory holding images/, labels/, and meta/ (V:\\... for real pilot).",
    )
    parser.add_argument(
        "--host",
        default=LOOPBACK_HOST,
        help=f"Bind address (strictly {LOOPBACK_HOST} only).",
    )
    parser.add_argument("--port", type=int, default=8765, help="Local TCP port.")
    parser.add_argument(
        "--allow-synthetic-test",
        action="store_true",
        help="Permit non-V:\\ synthetic test directories (never use for real worker footage).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.host != LOOPBACK_HOST:
        print(f"ERROR: Only loopback host '{LOOPBACK_HOST}' is permitted.", file=sys.stderr)
        return 2
    try:
        resolved = validate_vault_root(
            args.vault_root,
            allow_synthetic_test=args.allow_synthetic_test,
            require_windows_v_drive=not args.allow_synthetic_test,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    mode = "synthetic_test" if args.allow_synthetic_test else "vault"
    store = AnnotatorStore(resolved, mode=mode)
    server = build_server(store, host=args.host, port=args.port)
    actual_port = server.server_port
    print(
        f"SafeSite AI offline annotator listening on http://{LOOPBACK_HOST}:{actual_port}/ "
        f"(mode={mode}, frames={store.frame_count})"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down annotator cleanly.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
