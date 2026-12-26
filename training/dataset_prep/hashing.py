"""SHA-256 exact hashing and 64-bit dHash perceptual near-duplicate clustering."""

from __future__ import annotations

import hashlib
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def compute_sha256(file_path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Compute lowercase SHA-256 hex digest in streaming chunks."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_dhash(gray_image: np.ndarray, *, hash_size: int = 8) -> str:
    """Compute a 64-bit (16 hex char) difference hash from a grayscale image."""
    resized = cv2.resize(
        gray_image,
        (hash_size + 1, hash_size),
        interpolation=cv2.INTER_AREA,
    )
    diff = resized[:, 1:] > resized[:, :-1]
    bits = 0
    for flag in diff.flatten():
        bits = (bits << 1) | int(bool(flag))
    hex_len = (hash_size * hash_size) // 4
    return f"{bits:0{hex_len}x}"


def compute_image_dhash(image_path: Path, *, hash_size: int = 8) -> str | None:
    """Load an image in grayscale and return its dHash, or None if unreadable."""
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None or img.size == 0:
        return None
    return compute_dhash(img, hash_size=hash_size)


def strip_letterbox_padding(
    gray_image: np.ndarray,
    *,
    white_threshold: int = 246,
    black_threshold: int = 10,
    uniform_fraction: float = 0.985,
    min_keep_ratio: float = 0.15,
) -> tuple[np.ndarray, bool]:
    """Strip uniform white or near-black letterbox borders (e.g. 640x640 white-edge fit).

    Returns ``(cropped_gray, was_cropped)``. Falls back to the original image if stripping
    would remove too much area (avoiding collapsing blank/overexposed frames).
    """
    if gray_image.ndim != 2 or gray_image.size == 0:
        return gray_image, False

    h, w = gray_image.shape
    is_pad_pixel = (gray_image >= white_threshold) | (gray_image <= black_threshold)
    row_pad = np.mean(is_pad_pixel, axis=1) >= uniform_fraction
    col_pad = np.mean(is_pad_pixel, axis=0) >= uniform_fraction

    top = 0
    while top < h and bool(row_pad[top]):
        top += 1
    bottom = h
    while bottom > top and bool(row_pad[bottom - 1]):
        bottom -= 1
    left = 0
    while left < w and bool(col_pad[left]):
        left += 1
    right = w
    while right > left and bool(col_pad[right - 1]):
        right -= 1

    if top == 0 and bottom == h and left == 0 and right == w:
        return gray_image, False

    new_h = bottom - top
    new_w = right - left
    if new_h < max(16, int(h * min_keep_ratio)) or new_w < max(16, int(w * min_keep_ratio)):
        return gray_image, False

    return gray_image[top:bottom, left:right], True


def compute_dhash_variants(
    image_path: Path,
    *,
    hash_size: int = 8,
) -> dict[str, Any] | None:
    """Compute raw, letterbox-stripped, and horizontal-flip 64-bit dHashes."""
    gray = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if gray is None or gray.size == 0:
        return None
    h, w = gray.shape
    cropped, was_cropped = strip_letterbox_padding(gray)
    ch, cw = cropped.shape
    return {
        "width": int(w),
        "height": int(h),
        "cropped_width": int(cw),
        "cropped_height": int(ch),
        "letterbox_cropped": was_cropped,
        "dhash_raw": compute_dhash(gray, hash_size=hash_size),
        "dhash_cropped": compute_dhash(cropped, hash_size=hash_size),
        "dhash_raw_flip": compute_dhash(cv2.flip(gray, 1), hash_size=hash_size),
        "dhash_cropped_flip": compute_dhash(cv2.flip(cropped, 1), hash_size=hash_size),
    }


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> list[Path]:
    """Safely extract a zip archive preventing path traversal and symlink escapes."""
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            # Reject Windows drive letters, leading slashes, or parent traversal.
            norm = name.replace("\\", "/")
            if norm.startswith("/") or ".." in norm.split("/") or (len(norm) >= 2 and norm[1] == ":"):
                raise ValueError(f"Unsafe zip member path blocked: {name!r}")
            # Reject Unix symlinks encoded in external_attr.
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"Symlink zip member blocked: {name!r}")

            target = (dest_resolved / norm).resolve()
            if dest_resolved not in target.parents and target != dest_resolved:
                raise ValueError(f"Zip member escapes destination directory: {name!r}")

            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
            extracted.append(target)
    return extracted


def best_variant_hamming(
    a: dict[str, Any],
    b: dict[str, Any],
) -> tuple[int, str]:
    """Return minimum Hamming distance across raw/cropped and normal/flipped dHashes."""
    a_norm = [("raw", a["dhash_raw"]), ("cropped", a["dhash_cropped"])]
    b_opts = [
        ("raw", b["dhash_raw"], False),
        ("cropped", b["dhash_cropped"], False),
        ("raw_flip", b["dhash_raw_flip"], True),
        ("cropped_flip", b["dhash_cropped_flip"], True),
    ]
    best_dist = 999
    best_mode = ""
    for a_kind, ah in a_norm:
        for b_kind, bh, flipped in b_opts:
            if not ah or not bh:
                continue
            d = hamming_distance(ah, bh)
            if d < best_dist:
                best_dist = d
                best_mode = f"{a_kind}_vs_{b_kind}" + (" (flipped)" if flipped else "")
    return best_dist, best_mode


def hamming_distance(hex_a: str, hex_b: str) -> int:
    """Return Hamming distance between two equal-length hex hashes."""
    if not hex_a or not hex_b or len(hex_a) != len(hex_b):
        raise ValueError("Hashes must be non-empty hex strings of equal length.")
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def find_duplicates(
    records: list[dict[str, Any]],
    *,
    max_dhash_distance: int = 6,
) -> dict[str, Any]:
    """Identify exact SHA-256 duplicates and perceptual dHash near-duplicate pairs."""
    by_sha: dict[str, list[str]] = defaultdict(list)
    dhash_items: list[tuple[str, str]] = []
    for rec in records:
        mid = str(rec.get("media_id", ""))
        sha = str(rec.get("sha256", "")).strip()
        dh = str(rec.get("dhash", "")).strip()
        if sha:
            by_sha[sha].append(mid)
        if dh and len(dh) == 16:
            dhash_items.append((mid, dh))

    exact_groups = [ids for ids in by_sha.values() if len(ids) > 1]
    near_pairs: list[dict[str, Any]] = []
    for i in range(len(dhash_items)):
        id_a, hash_a = dhash_items[i]
        for j in range(i + 1, len(dhash_items)):
            id_b, hash_b = dhash_items[j]
            dist = hamming_distance(hash_a, hash_b)
            if dist <= max_dhash_distance:
                near_pairs.append(
                    {"media_a": id_a, "media_b": id_b, "hamming_distance": dist}
                )

    return {
        "exact_duplicate_groups": exact_groups,
        "exact_duplicate_count": sum(len(g) - 1 for g in exact_groups),
        "near_duplicate_pairs": near_pairs,
        "max_dhash_distance": max_dhash_distance,
    }


def build_group_clusters(
    records: list[dict[str, Any]],
    *,
    max_dhash_distance: int = 6,
) -> list[str]:
    """Cluster records connected by SHA-256, near-duplicate dHash, video ID, or site.

    Any two records sharing an exact hash, a perceptual hash within ``max_dhash_distance``,
    the same non-empty ``source_video_id``, or the same non-empty ``source_site`` receive
    the same cluster ID so they can never leak across train/val/test splits.
    """
    n = len(records)
    if n == 0:
        return []
    uf = _UnionFind(n)

    key_owner: dict[str, int] = {}
    dhash_indices: list[tuple[int, str]] = []

    for idx, rec in enumerate(records):
        for field_name in ("sha256", "source_video_id", "source_site"):
            val = str(rec.get(field_name, "")).strip()
            if val:
                key = f"{field_name}:{val}"
                if key in key_owner:
                    uf.union(idx, key_owner[key])
                else:
                    key_owner[key] = idx
        dh = str(rec.get("dhash", "")).strip()
        if dh and len(dh) == 16:
            dhash_indices.append((idx, dh))

    for i in range(len(dhash_indices)):
        idx_a, hash_a = dhash_indices[i]
        for j in range(i + 1, len(dhash_indices)):
            idx_b, hash_b = dhash_indices[j]
            if hamming_distance(hash_a, hash_b) <= max_dhash_distance:
                uf.union(idx_a, idx_b)

    root_to_label: dict[int, str] = {}
    labels: list[str] = []
    for idx in range(n):
        root = uf.find(idx)
        if root not in root_to_label:
            root_to_label[root] = f"grp_{len(root_to_label) + 1:04d}"
        labels.append(root_to_label[root])
    return labels
