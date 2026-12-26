"""Generate numbered visual QA contact sheets for all 265 VincentGOURBIN images and dup pairs.

Reads training/dataset_work/external_candidate/vincent_ppe_detection/ strictly read-only.
Writes sheets to gitignored training/dataset_work/qa_sheets/.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = REPO_ROOT / "training" / "dataset_work"
EXT_DIR = WORK_DIR / "external_candidate" / "vincent_ppe_detection"
MANIFEST_DIR = WORK_DIR / "manifests"
QA_DIR = WORK_DIR / "qa_sheets"
REF_EXTRACT = WORK_DIR / "reference_train" / "extracted" / "construction-ppe"


def _load_tile(path: Path, size: int = 380) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        tile = np.full((size, size, 3), (40, 0, 120), dtype=np.uint8)
        cv2.putText(tile, "UNREADABLE", (20, size // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        return tile
    h, w = img.shape[:2]
    scale = min(size / w, size / h)
    nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    tile = np.full((size, size, 3), (210, 210, 210), dtype=np.uint8)
    y0 = (size - nh) // 2
    x0 = (size - nw) // 2
    tile[y0 : y0 + nh, x0 : x0 + nw] = resized
    return tile


def _short_name(split: str, filename: str) -> str:
    base = filename.split(".rf.")[0]
    base = base.replace("_jpg", "").replace("_png", "")
    tag = "V" if split == "valid" else "T"
    return f"{tag}:{base[:24]}"


def build_image_sheets() -> list[dict]:
    out_dir = QA_DIR / "all_images"
    out_dir.mkdir(parents=True, exist_ok=True)
    with (MANIFEST_DIR / "external_candidate_hashes.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: (0 if r["split"] == "valid" else 1, r["filename"]))

    indexed: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        entry = dict(row)
        entry["qa_id"] = f"{idx:03d}"
        indexed.append(entry)

    (QA_DIR / "qa_index.json").write_text(json.dumps(indexed, indent=2), encoding="utf-8")

    cols, rows_per_sheet = 4, 4
    per_sheet = cols * rows_per_sheet
    tile_sz = 380
    header_h = 28
    pad = 6
    cell_w = tile_sz + pad
    cell_h = tile_sz + header_h + pad

    sheet_count = (len(indexed) + per_sheet - 1) // per_sheet
    for s_idx in range(sheet_count):
        batch = indexed[s_idx * per_sheet : (s_idx + 1) * per_sheet]
        canvas = np.full(
            (rows_per_sheet * cell_h + pad, cols * cell_w + pad, 3),
            (30, 30, 30),
            dtype=np.uint8,
        )
        for local_i, item in enumerate(batch):
            r = local_i // cols
            c = local_i % cols
            x = pad + c * cell_w
            y = pad + r * cell_h
            img_path = WORK_DIR / item["relative_path"]
            tile = _load_tile(img_path, tile_sz)
            canvas[y + header_h : y + header_h + tile_sz, x : x + tile_sz] = tile
            cv2.rectangle(canvas, (x, y), (x + tile_sz, y + header_h), (20, 40, 80), -1)
            label = f"#{item['qa_id']} {_short_name(item['split'], item['filename'])}"
            cv2.putText(canvas, label, (x + 6, y + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)
            if item["quality_ok"] == "false":
                cv2.rectangle(canvas, (x, y), (x + tile_sz, y + header_h + tile_sz), (0, 0, 255), 3)

        out_path = out_dir / f"sheet_{s_idx + 1:02d}.jpg"
        cv2.imwrite(str(out_path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    print(f"Built {sheet_count} image sheets covering {len(indexed)} images.", flush=True)
    return indexed


def _build_pair_sheets(
    pairs: list[dict],
    *,
    prefix: str,
    out_subdir: str,
    resolve_a,
    resolve_b,
    id_map: dict[str, str],
) -> int:
    out_dir = QA_DIR / out_subdir
    out_dir.mkdir(parents=True, exist_ok=True)
    per_sheet = 12
    cols_pairs = 2  # 2 pairs wide x 6 pairs tall = 12 pairs/sheet
    rows_pairs = 6
    tile_sz = 230
    header_h = 26
    gap = 4
    pair_w = tile_sz * 2 + gap
    cell_w = pair_w + 14
    cell_h = tile_sz + header_h + 10

    sheet_count = (len(pairs) + per_sheet - 1) // per_sheet if pairs else 0
    for s_idx in range(sheet_count):
        batch = pairs[s_idx * per_sheet : (s_idx + 1) * per_sheet]
        canvas = np.full(
            (rows_pairs * cell_h + 10, cols_pairs * cell_w + 14, 3),
            (25, 25, 25),
            dtype=np.uint8,
        )
        for local_i, p in enumerate(batch):
            g_idx = s_idx * per_sheet + local_i + 1
            r = local_i // cols_pairs
            c = local_i % cols_pairs
            x = 14 + c * cell_w
            y = 10 + r * cell_h

            fa = p.get("file_a") or p.get("ext_file")
            fb = p.get("file_b") or p.get("closest_ref_file") or p.get("ref_file")
            qa_a = id_map.get(fa, "REF")
            qa_b = id_map.get(fb, "REF")
            d = p.get("hamming_distance", p.get("min_hamming_distance", "?"))
            mode = p.get("match_mode", "").replace(" (flipped)", "[F]")
            cross_tag = "X" if p.get("cross_split") else "="

            ta = _load_tile(resolve_a(fa), tile_sz)
            tb = _load_tile(resolve_b(fb), tile_sz)
            canvas[y + header_h : y + header_h + tile_sz, x : x + tile_sz] = ta
            canvas[y + header_h : y + header_h + tile_sz, x + tile_sz + gap : x + pair_w] = tb
            hdr_color = (0, 70, 180) if cross_tag == "X" else (55, 55, 55)
            cv2.rectangle(canvas, (x, y), (x + pair_w, y + header_h), hdr_color, -1)
            txt = f"{prefix}{g_idx:03d} d={d} [{cross_tag}] #{qa_a}<->#{qa_b} {mode}"
            cv2.putText(canvas, txt[:56], (x + 5, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

        out_path = out_dir / f"{prefix.lower()}_pairs_{s_idx + 1:02d}.jpg"
        cv2.imwrite(str(out_path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    return sheet_count


def _ext_path(rel_split_file: str) -> Path:
    split, fname = rel_split_file.split("/", 1)
    return EXT_DIR / split / "images" / fname


def _ref_path(rel_split_file: str) -> Path:
    split, fname = rel_split_file.split("/", 1)
    return REF_EXTRACT / "images" / split / fname


def main() -> int:
    indexed = build_image_sheets()
    id_map = {f"{r['split']}/{r['filename']}": r["qa_id"] for r in indexed}
    dups = json.loads((MANIFEST_DIR / "duplicate_lists.json").read_text(encoding="utf-8"))

    n_strong = _build_pair_sheets(
        dups["external_internal"]["strong_near_dup_pairs"],
        prefix="S",
        out_subdir="strong_pairs",
        resolve_a=_ext_path,
        resolve_b=_ext_path,
        id_map=id_map,
    )
    n_border = _build_pair_sheets(
        dups["external_internal"]["borderline_pairs"],
        prefix="B",
        out_subdir="borderline_pairs",
        resolve_a=_ext_path,
        resolve_b=_ext_path,
        id_map=id_map,
    )
    cross_all = (
        dups["cross_dataset"]["strong_near_dup_matches"]
        + dups["cross_dataset"]["borderline_matches"]
    )
    n_cross = _build_pair_sheets(
        cross_all,
        prefix="X",
        out_subdir="cross_pairs",
        resolve_a=_ext_path,
        resolve_b=_ref_path,
        id_map=id_map,
    )
    print(f"Pair sheets built: strong={n_strong}, borderline={n_border}, cross={n_cross}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
