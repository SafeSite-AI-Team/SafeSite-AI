# SafeSite AI — Phase 8.2 Deduplication & Benchmark Eligibility Report

**Date:** `2026-12-24`  
**Method:** Exact streaming **SHA-256** + **64-bit dHash** comparing all `(raw, letterbox-stripped) × (normal, horizontal-flip)` variants (`strong_le = 6`, `borderline = 7–10`).  
**Full Machine-Readable Lists (gitignored):** `training/dataset_work/manifests/duplicate_lists.json` & `duplicate_review_queue.csv`.

---

## 1. Cross-Dataset Deduplication (`VincentGOURBIN` `265` vs. `Construction-PPE` `1,000`)

| Check | Count | Visual Verification & Interpretation |
|---|---:|---|
| Exact SHA-256 matches | **`0`** | Expected — `VincentGOURBIN` resizes to `640×640` white-edge letterbox. |
| Strong near-duplicates (`Hamming ≤ 6`) | **`1` pair** (`1` ext image) | `test/ppe_0709_jpg...` vs. `val/ultralytics-ppe-nov2026-397.jpg` (`d=4`, `raw_vs_raw`). **Visually inspected → FALSE POSITIVE dHash collision** (outdoor white-hard-hat press photo vs. indoor blue-hard-hat electricians — both feature two standing figures on a light background). |
| Borderline pairs (`7 ≤ Hamming ≤ 10`) | **`9` pairs** (`7` unique ext images) | `valid/standing_8_11_23-13-...` vs. `train/ultralytics-ppe-nov2026-043.jpg` (`d=9`, `cropped_vs_raw`). **Visually inspected → FALSE POSITIVE** (white-background `alamy` stock portrait vs. wood-framed construction site). Remaining 6 external borderline images remain in `duplicate_review_queue.csv` for manual review. |

### Cross-Dataset Borderline List (`d ≤ 10`, All 8 Unique External Images)
1. `test/ppe_0709_jpg.rf.ccd6de2b575daf352c00139c85924332.jpg` ↔ `val/ultralytics-ppe-nov2026-397.jpg` (`d=4`, `raw_vs_raw` — **verified false positive; press photo**)
2. `valid/standing_8_11_23-13-_jpg.rf.1e5fde11fffd5c5e388065262ee3d5d9.jpg` ↔ `train/ultralytics-ppe-nov2026-043.jpg` (`d=9`, `cropped_vs_raw` — **verified false positive; `alamy` watermarked stock photo!**)
3. `test/ppe_0188_jpg.rf.8eaace27ab843b8ec6fd24369c11d3c5.jpg` ↔ `train/ultralytics-ppe-nov2026-569.jpg` (`d=9`, `cropped_vs_raw` — **visually inspected: `dreamstime` watermarked stock photo!**)
4. `test/ppe_1313_jpg.rf.13540350ddf55e3a5c94fbb0318ee56b.jpg` ↔ `val/ultralytics-ppe-nov2026-573.jpg` (`d=9`, `raw_vs_raw_flip (flipped)` — pending manual review)
5. `valid/ppe_0671_jpg.rf.4245f2a82035c00776347031566d9d88.jpg` ↔ `train/source-6432776643522ab4c03763dc7e393f0d.jpg` (`d=10`, `raw_vs_raw_flip (flipped)` — pending review)
6. `valid/standing_8_11_23-33-_jpg.rf.1f8bd46d059704c9e186eb2a07b2c48c.jpg` ↔ `train/source-6432776643522ab4c03763dc7e393f0d.jpg` (`d=10`, `raw_vs_raw` — pending review)
7. `valid/standing_8_11_23-35-_jpg.rf.c87caa89eb1408a7f5d4ee9800051173.jpg` ↔ `train/ultralytics-ppe-nov2026-556.jpg` (`d=10`, `raw_vs_raw` — pending review)
8. `test/ppe_1226_jpg.rf.9f267f6fa95fdc7339f305eb49ae6fd7.jpg` ↔ `train/source-6432776643522ab4c03763dc7e393f0d.jpg` (`d=10`, `cropped_vs_raw_flip (flipped)` — pending review)

*(Note: `source-6432776643522ab4c03763dc7e393f0d.jpg` triggers several `d=10–11` hits simply due to a flat/low-gradient brightness layout. Zero confirmed true cross-dataset duplicates were found in the inspected pairs, though the remaining 5 pairs should be checked visually.)*

---

## 2. Intra-Dataset Duplicate Findings

| Pool | Exact SHA-256 Groups | Strong Near-Dups (`d ≤ 6`) | Cross-Split Strong Near-Dups | Borderline (`7 ≤ d ≤ 10`) | Cross-Split Borderline |
|---|---:|---:|---:|---:|---:|
| **Ultralytics `Construction-PPE`** (`train` + `val`) | `0` | **`3`** | **`2`** (`train ↔ val`) | `15` | `6` |
| **`VincentGOURBIN`** (`valid` + `test`) | `0` | **`24`** | **`11`** (`valid ↔ test`!) | **`102`** | **`58`** (`valid ↔ test`!) |

### Key `VincentGOURBIN` Internal Duplicates Highlighted
- **Base-name duplicates across/within splits:** `standing_8_11_23-66-` (3 copies), `standing_8_11_23-18-` (2 copies, `d=0`!), `standing_8_11_23-20-` (`d=1`, cross-split!), `standing_8_11_23-44-` (2 copies), `standing_8_11_23-65-` (2 copies), `standing_8_11_23-7-` (2 copies).
- **Flipped near-duplicates inside `valid ↔ test`:** e.g. `valid/ppe_0541` ↔ `test/ppe_1313` (`d=5`, flipped), `valid/standing_8_11_23-35-` ↔ `test/standing_8_11_23-43-` (`d=3`, flipped), `valid/standing_8_11_23-35-` ↔ `test/standing_8_11_23-44-` (`d=3`, flipped).
- **Same-scene / burst near-duplicates:** `valid/ppe_0591` ↔ `test/ppe_0606` (`d=2`), `valid/ppe_1206` ↔ `test/ppe_1106` (`d=2`), `valid/ppe_1237` ↔ `test/ppe_1285` (`d=2`), `valid/ppe_1237` ↔ `test/ppe_1295` (`d=3`).

### Key `Construction-PPE` Internal Near-Duplicates (`train ↔ val` note)
- `train/source-3978abe9cfed5d8a5faa5a98dfe4b00a.jpg` ↔ `train/source-efc23273c04e007083114c0f217335f0.jpg` (`d=3`)
- `train/source-3978abe9cfed5d8a5faa5a98dfe4b00a.jpg` ↔ `val/source-9e10b0409f922546c35b276eb5a5756e.jpg` (`d=5`, cross-split!)
- `train/source-efc23273c04e007083114c0f217335f0.jpg` ↔ `val/source-9e10b0409f922546c35b276eb5a5756e.jpg` (`d=4`, cross-split!)

---

## 3. Explicit Independent-Benchmark Eligibility Decision

**Decision: `NOT ELIGIBLE AS-IS` → `CONDITIONAL ONLY AFTER MANUAL CLEANING & LICENSING EXCLUSIONS`**

### Why `VincentGOURBIN/ppe-detection` (`valid + test`) Cannot Be Used As-Is
1. **Unverified / contaminated upstream copyright:** Watermarked commercial stock photos (`alamy` `WXHFN6`, `dreamstime` `117869332`) directly contradict a clean `CC BY 4.0` claim; press photos (`ppe_0709`) are also mixed in.
2. **Severe internal duplication across `valid ↔ test`:** `24` strong near-duplicate pairs (`11` cross-split), `6` duplicated base filenames, and `44` `standing_8_11_23-*` studio cutout frames — `valid` and `test` must **NOT** be reported as separate independent splits.
3. **Small `no-helmet` ground-truth count:** Only `97` boxes across `56` images before filtering out duplicates and watermarked stock images.
4. **Domain gap vs. real CCTV:** Still photos (many studio/press/letterboxed `640×640`) do **not** validate real CCTV mounting angles, lighting, motion blur, or ByteTrack tracking stability.

### Conditions to Qualify a Cleaned Subset as a *Secondary* Academic Evaluation Set
1. Visually review all `265` images in `training/dataset_work/external_candidate/vincent_ppe_detection/` (start with `duplicate_review_queue.csv` and all `standing_8_11_23-*` files).
2. **Exclude** every watermarked commercial stock photo, irrelevant studio cutout, press photo, and duplicate cluster representative (keep at most 1 image per scene/burst cluster — treat the cleaned pool as **one single evaluation set**, not `valid` + `test` separately).
3. Remap labels strictly to `best.pt` IDs (`0→0`, `1→6`, `2→11`, `3→5`, `4→2`) and perform 100% manual label QA (box extents, occlusion policy, caps/shirts).
4. Keep evaluation results labeled **"Cleaned Public Photo Check (Secondary, Non-CCTV)"** and report sample size + caveats alongside every metric.
5. For true SafeSite AI production/site readiness, **consenting continuous real construction-site CCTV clips** remain mandatory.

---

## 4. Phase 8.2 Final Status

**`PARTIAL — LIMITATIONS IDENTIFIED`**

All downloads, integrity checks, safe extractions, parity checks, SHA-256 + letterbox/flip dHash manifests, duplicate lists, and unit tests completed cleanly with zero modifications to `best.pt`, backend/frontend source code, MongoDB, `.env`, or original extracted datasets.
