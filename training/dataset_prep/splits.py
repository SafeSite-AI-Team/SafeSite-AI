"""Leakage-free group splitting and cross-split contamination verification."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any

from .hashing import build_group_clusters, hamming_distance
from .schema import VALID_SPLITS


def assign_leakage_free_splits(
    records: list[dict[str, Any]],
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
    max_dhash_distance: int = 6,
) -> list[dict[str, Any]]:
    """Assign ``train``/``val``/``test`` at cluster granularity to prevent leakage.

    Records sharing exact SHA-256, near-duplicate dHash, ``source_video_id``, or
    ``source_site`` are always placed into the same split.
    """
    total_ratio = train_ratio + val_ratio + test_ratio
    if not math.isclose(total_ratio, 1.0, abs_tol=1e-6):
        raise ValueError(f"Split ratios must sum to 1.0 (got {total_ratio}).")
    if any(r < 0.0 for r in (train_ratio, val_ratio, test_ratio)):
        raise ValueError("Split ratios must be non-negative.")

    if not records:
        return []

    clusters = build_group_clusters(records, max_dhash_distance=max_dhash_distance)
    by_cluster: dict[str, list[int]] = defaultdict(list)
    for idx, cluster_id in enumerate(clusters):
        by_cluster[cluster_id].append(idx)

    # Sort descending by cluster size with deterministic seeded shuffle among ties.
    rng = random.Random(seed)
    cluster_ids = list(by_cluster.keys())
    rng.shuffle(cluster_ids)
    cluster_ids.sort(key=lambda cid: len(by_cluster[cid]), reverse=True)

    total_items = len(records)
    targets = {
        "train": total_items * train_ratio,
        "val": total_items * val_ratio,
        "test": total_items * test_ratio,
    }
    counts = {"train": 0, "val": 0, "test": 0}
    ratios = {"train": train_ratio, "val": val_ratio, "test": test_ratio}

    assigned_split: dict[str, str] = {}
    for cid in cluster_ids:
        eligible = [s for s in VALID_SPLITS if ratios[s] > 0.0]
        # Pick the split most behind its proportional target count.
        chosen = max(eligible, key=lambda s: targets[s] - counts[s])
        assigned_split[cid] = chosen
        counts[chosen] += len(by_cluster[cid])

    updated: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        cid = clusters[idx]
        copy_rec = dict(rec)
        copy_rec["split_group_key"] = cid
        copy_rec["split"] = assigned_split[cid]
        updated.append(copy_rec)
    return updated


def verify_split_integrity(
    records: list[dict[str, Any]],
    *,
    max_dhash_distance: int = 6,
) -> dict[str, Any]:
    """Audit assigned splits for SHA-256, dHash, video, or site cross-split leakage."""
    split_records = [r for r in records if str(r.get("split", "")).strip() in VALID_SPLITS]

    exact_leaks: list[dict[str, Any]] = []
    video_leaks: list[dict[str, Any]] = []
    site_leaks: list[dict[str, Any]] = []
    phash_leaks: list[dict[str, Any]] = []
    warnings: list[str] = []

    def _check_field(field_name: str, out: list[dict[str, Any]]) -> None:
        splits_by_val: dict[str, set[str]] = defaultdict(set)
        ids_by_val: dict[str, list[str]] = defaultdict(list)
        for rec in split_records:
            val = str(rec.get(field_name, "")).strip()
            if not val:
                continue
            splits_by_val[val].add(str(rec["split"]).strip())
            ids_by_val[val].append(str(rec.get("media_id", "")))
        for val, splits in sorted(splits_by_val.items()):
            if len(splits) > 1:
                out.append(
                    {
                        "value": val,
                        "splits": sorted(splits),
                        "media_ids": ids_by_val[val],
                    }
                )

    _check_field("sha256", exact_leaks)
    _check_field("source_video_id", video_leaks)
    _check_field("source_site", site_leaks)

    dhash_items = [
        (str(r.get("media_id", "")), str(r["split"]).strip(), str(r["dhash"]).strip())
        for r in split_records
        if len(str(r.get("dhash", "")).strip()) == 16
    ]
    for i in range(len(dhash_items)):
        id_a, split_a, hash_a = dhash_items[i]
        for j in range(i + 1, len(dhash_items)):
            id_b, split_b, hash_b = dhash_items[j]
            if split_a == split_b:
                continue
            dist = hamming_distance(hash_a, hash_b)
            if dist <= max_dhash_distance:
                phash_leaks.append(
                    {
                        "media_a": id_a,
                        "split_a": split_a,
                        "media_b": id_b,
                        "split_b": split_b,
                        "hamming_distance": dist,
                    }
                )

    missing_site = sum(1 for r in split_records if not str(r.get("source_site", "")).strip())
    if split_records and missing_site:
        warnings.append(
            f"{missing_site}/{len(split_records)} split item(s) lack source_site metadata; "
            "site-level independence cannot be guaranteed for those items."
        )

    split_counts = {
        s: sum(1 for r in split_records if str(r.get("split", "")).strip() == s)
        for s in VALID_SPLITS
    }
    if split_records and split_counts["test"] == 0:
        warnings.append("Test split has 0 items; independent evaluation cannot run.")

    passed = not (exact_leaks or video_leaks or site_leaks or phash_leaks)
    return {
        "integrity_passed": passed,
        "split_counts": split_counts,
        "exact_sha256_leaks": exact_leaks,
        "near_duplicate_phash_leaks": phash_leaks,
        "same_video_leaks": video_leaks,
        "same_site_leaks": site_leaks,
        "warnings": warnings,
    }
