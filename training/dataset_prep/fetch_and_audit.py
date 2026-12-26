"""Authorized download and safe extraction for Phase 8.2 dataset recovery & dedup audit.

Strictly limited to:
1. Official Ultralytics Construction-PPE (CC BY 4.0) -> training/dataset_work/reference_train/
2. Hugging Face VincentGOURBIN/ppe-detection valid+test only (CC BY 4.0) ->
   training/dataset_work/external_candidate/vincent_ppe_detection/

Never modifies best.pt, backend/, frontend/, MongoDB, .env, or downloaded datasets post-extraction.
"""

from __future__ import annotations

import concurrent.futures
import json
import shutil
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from training.dataset_prep.hashing import compute_sha256, safe_extract_zip

WORK_DIR = REPO_ROOT / "training" / "dataset_work"
REF_DIR = WORK_DIR / "reference_train"
EXT_DIR = WORK_DIR / "external_candidate" / "vincent_ppe_detection"
MANIFEST_DIR = WORK_DIR / "manifests"

ULTRALYTICS_YAML_URL = (
    "https://raw.githubusercontent.com/ultralytics/ultralytics/main/"
    "ultralytics/cfg/datasets/construction-ppe.yaml"
)
ULTRALYTICS_ZIP_URL = (
    "https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip"
)
HF_REPO = "VincentGOURBIN/ppe-detection"
HF_API_TREE = f"https://huggingface.co/api/datasets/{HF_REPO}/tree/main"
HF_RESOLVE = f"https://huggingface.co/datasets/{HF_REPO}/resolve/main"
USER_AGENT = "SafeSiteAI-Phase82-DatasetAudit/1.0"


def _ensure_contained(base_dir: Path, target: Path) -> Path:
    base_res = base_dir.resolve()
    tgt_res = target.resolve()
    if base_res not in tgt_res.parents and tgt_res != base_res:
        raise ValueError(f"Path escapes base directory: {tgt_res}")
    return tgt_res


def _download_file(url: str, dest: Path, *, timeout: int = 120) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    written = 0
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                written += len(chunk)
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return written


def _list_hf_files(subpath: str) -> list[str]:
    url: str | None = f"{HF_API_TREE}/{urllib.parse.quote(subpath)}?limit=1000"
    paths: list[str] = []
    while url:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            items = json.loads(resp.read().decode("utf-8"))
            for it in items:
                if it.get("type") == "file" and isinstance(it.get("path"), str):
                    paths.append(it["path"])
            link = resp.headers.get("Link", "")
            next_url = None
            for part in link.split(","):
                if 'rel="next"' in part:
                    next_url = part.split(";")[0].strip().strip("<>")
            url = next_url
    return sorted(paths)


def download_ultralytics() -> dict[str, Any]:
    archive_dir = REF_DIR / "_archive"
    extract_dir = REF_DIR / "extracted"
    yaml_path = archive_dir / "construction-ppe.yaml"
    zip_path = archive_dir / "construction-ppe.zip"

    _download_file(ULTRALYTICS_YAML_URL, yaml_path, timeout=30)
    if not zip_path.is_file():
        size = _download_file(ULTRALYTICS_ZIP_URL, zip_path, timeout=300)
        print(f"Downloaded construction-ppe.zip: {size} bytes", flush=True)
    else:
        size = zip_path.stat().st_size
        print(f"Reusing existing construction-ppe.zip: {size} bytes", flush=True)

    zip_sha = compute_sha256(zip_path)
    marker = REF_DIR / "_extracted_marker.json"
    if not marker.is_file():
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        extracted = safe_extract_zip(zip_path, extract_dir)
        extracted_count = len(extracted)
        print(f"Safely extracted {extracted_count} files to {extract_dir}", flush=True)
    else:
        extracted_count = sum(1 for p in extract_dir.rglob("*") if p.is_file())
        print(f"Already extracted ({extracted_count} files)", flush=True)

    meta = {
        "dataset": "Ultralytics Construction-PPE",
        "license_declared": "CC BY 4.0",
        "yaml_url": ULTRALYTICS_YAML_URL,
        "archive_url": ULTRALYTICS_ZIP_URL,
        "archive_size_bytes": size,
        "archive_sha256": zip_sha,
        "extracted_file_count": extracted_count,
        "downloaded_at_utc": datetime.now(tz=UTC).isoformat(),
    }
    marker.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def download_vincent_eval_splits() -> dict[str, Any]:
    EXT_DIR.mkdir(parents=True, exist_ok=True)
    meta_files = ["data.yaml", "README.md", "README.dataset.txt", "README.roboflow.txt"]
    valid_imgs = _list_hf_files("valid/images")
    valid_lbls = _list_hf_files("valid/labels")
    test_imgs = _list_hf_files("test/images")
    test_lbls = _list_hf_files("test/labels")

    all_rel = meta_files + valid_imgs + valid_lbls + test_imgs + test_lbls
    print(
        f"Downloading VincentGOURBIN/ppe-detection eval subsets: "
        f"valid={len(valid_imgs)} imgs/{len(valid_lbls)} lbls, "
        f"test={len(test_imgs)} imgs/{len(test_lbls)} lbls (+{len(meta_files)} metadata)",
        flush=True,
    )

    def _fetch_one(rel: str) -> tuple[str, int]:
        norm = rel.replace("\\", "/")
        if norm.startswith("/") or ".." in norm.split("/"):
            raise ValueError(f"Unsafe remote file path blocked: {rel!r}")
        dest = _ensure_contained(EXT_DIR, EXT_DIR / norm)
        if dest.is_file() and dest.stat().st_size > 0:
            return rel, dest.stat().st_size
        encoded = "/".join(urllib.parse.quote(seg, safe="") for seg in norm.split("/"))
        url = f"{HF_RESOLVE}/{encoded}"
        return rel, _download_file(url, dest, timeout=60)

    total_bytes = 0
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_fetch_one, rel) for rel in all_rel]
        for fut in concurrent.futures.as_completed(futs):
            try:
                _, n = fut.result()
                total_bytes += n
            except (OSError, ValueError) as exc:
                errors.append(f"{type(exc).__name__}: {exc}")

    if errors:
        raise RuntimeError(f"Failed downloading {len(errors)} file(s): {errors[:3]}")

    meta = {
        "dataset": HF_REPO,
        "source_roboflow": "vincentspace/ppe-detection-1-cniwr v2",
        "license_declared": "CC BY 4.0",
        "subsets_downloaded": ["valid", "test"],
        "train_subset_downloaded": False,
        "valid_images": len(valid_imgs),
        "valid_labels": len(valid_lbls),
        "test_images": len(test_imgs),
        "test_labels": len(test_lbls),
        "total_files": len(all_rel),
        "total_bytes": total_bytes,
        "downloaded_at_utc": datetime.now(tz=UTC).isoformat(),
    }
    (EXT_DIR / "_download_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Downloaded {len(all_rel)} files ({total_bytes} bytes) to {EXT_DIR}", flush=True)
    return meta


def main() -> int:
    free_bytes = shutil.disk_usage(REPO_ROOT).free
    free_gb = free_bytes / (1024**3)
    print(f"Free disk space: {free_gb:.2f} GiB", flush=True)
    if free_gb < 2.0:
        raise SystemExit(f"Insufficient disk space ({free_gb:.2f} GiB < 2.0 GiB).")

    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    vincent_meta = download_vincent_eval_splits()
    ultralytics_meta = download_ultralytics()

    combined = {
        "ultralytics_reference": ultralytics_meta,
        "vincent_external_candidate": vincent_meta,
    }
    (MANIFEST_DIR / "download_summary.json").write_text(
        json.dumps(combined, indent=2), encoding="utf-8"
    )
    print("DOWNLOAD_AND_EXTRACT_COMPLETE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
