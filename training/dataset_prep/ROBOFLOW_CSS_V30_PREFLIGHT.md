# SafeSite AI — Phase 8.2 Dataset Candidate Preflight Report

**Candidate Dataset:** Roboflow Universe Projects — *Construction Site Safety* (`v30` / `raw-images_latestversion`)  
**URL:** `https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety`  
**Mode:** **STRICT INSPECTION ONLY** (no download, no export, no API key, no inference, no split assignment, no training)  
**Date:** `2026-12-24`  
**Preflight Recommendation:** **HOLD — CONDITIONAL CANDIDATE (Requires Manual Browser Check + Approval Before Any Download)**

> **Note on verification scope:** No dataset files, archives, images, labels, or weights were downloaded, and no Roboflow API or external inference API was queried. External facts about `v30` come strictly from publicly indexed search metadata; fields requiring interactive browser inspection or export inspection are explicitly marked **Unknown / Unverified**.

---

## 1. Existing Model Baseline, Training Dataset & Class Schema (Locally Verified)

No standalone Phase 6.2 or Phase 6.5 Markdown report files exist in `docs/` or the repo root; baseline details below were verified directly from local workspace files and the retained Phase 6.5 artifact metadata (`model_card.json`, `args.yaml`, `val_per_class_metrics.csv`):

| Field | Verified Value | Source |
|---|---|---|
| Trained weights | `backend/storage/models/best.pt` (`5,450,629` bytes) | Local disk (unchanged) |
| Weights SHA-256 | `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863` | `model_card.json` & Phase 8.2 verification |
| Base checkpoint | `yolo26n.pt` (`imgsz=640`, `epochs=100`, `seed=42`) | `args.yaml`, `model_card.json` |
| **Exact training dataset** | **`construction-ppe.yaml` (Ultralytics Construction-PPE)** | `args.yaml:4`, `model_card.json:5`, `training/README.md` |
| Training dataset composition | Published as **1,012 images** (`810` train / `202` val; updated from initial `1,000` release with `12` real-world photos), combining human-collected, AI-generated/synthetic, and real-world site/workshop/warehouse imagery; ~`15,012` bounding boxes; **no official test split** | Ultralytics Construction-PPE public docs |
| Training dataset license | **CC BY 4.0** (attribution required) | `model_card.json:6`, Ultralytics docs |
| Model license | **AGPL-3.0** (Ultralytics default; Enterprise License required for closed-source commercial deployment) | `model_card.json:4`, `training/README.md` |
| Colab `val` metrics (**NOT independent test**) | `P=0.8493`, `R=0.7191`, `mAP50=0.7621`, `mAP50-95=0.5432` | `model_card.json` |
| Target-class `val` recall | `Person=0.8940`, `helmet=0.8163`, `vest=0.8566`, **`no_helmet=0.5970`**, **`no_vest=0.6615`** | `val_per_class_metrics.csv` |
| Independent test metrics | **`"not_run"`** | `model_card.json` |

### Existing `best.pt` 12 Class IDs & `detector.py` Alias Audit

Verified from `model_card.json`, `training/dataset_prep/schema.py`, and `backend/app/vision/detector.py`:

| Model ID | Exact `best.pt` Name | SafeSite AI Target? | `detector.py` `normalize_label()` | Matching Alias Set |
|---:|---|:---:|---|---|
| `0` | `helmet` | **Yes** | `helmet` | `HELMET_LABELS` (`helmet`, `hardhat`, `hard-hat`, `hard_hat`, `safety helmet`) |
| `1` | `gloves` | No | `gloves` | *(none — detection logged only)* |
| `2` | `vest` | **Yes** | `vest` | `VEST_LABELS` (`vest`, `safety vest`, `safety-vest`, `safety_vest`, `reflective vest`, `reflective jacket`, `hi-vis`, `high-vis`) |
| `3` | `boots` | No | `boots` | *(none)* |
| `4` | `goggles` | No | `goggles` | *(none)* |
| `5` | `Person` | **Yes** | `person` | `PERSON_LABELS` (`person`, `worker`, `people`, `human`) |
| `6` | `no_helmet` | **Yes** | `no helmet` | `NO_HELMET_LABELS` (`no-helmet`, `no_helmet`, `no helmet`, `no-hardhat`, `no_hardhat`, `no hardhat`, `no-hard-hat`) |
| `7` | `no_goggle` | No | `no goggle` | *(none)* |
| `8` | `no_gloves` | No | `no gloves` | *(none)* |
| `9` | `no_boots` | No | `no boots` | *(none)* |
| `10` | `forklift` | No | `forklift` | *(none)* |
| `11` | `no_vest` | **Yes** | `no vest` | `NO_VEST_LABELS` (`no-vest`, `no_vest`, `no vest`, `no-safety vest`, `no_safety_vest`, `no-safety-vest`, `no reflective jacket`) |

> **Subtle code observation:** `normalize_label()` in `backend/app/vision/detector.py:59-60` replaces `_` with space (`replace("_", " ")`) but does **not** replace `-`. It still matches `"NO-Hardhat"` (`"no-hardhat"`) and `"NO-Safety Vest"` (`"no-safety vest"`) because those hyphenated spellings are explicitly included in `NO_HELMET_LABELS` and `NO_VEST_LABELS`. **However, Ultralytics `.val()` and YOLO `.txt` evaluation ignore `detector.py` aliases entirely and match integer class IDs strictly** — ground-truth label IDs MUST be remapped to `best.pt`'s IDs (`0`, `2`, `5`, `6`, `11`).

---

## 2. Verified Facts vs. Publisher Claims vs. Unknown Information

### 2.1 Verified Facts (Locally Checked + Corroborated Public Index Data)
- Project URL resolves publicly in search indexes as `Roboflow Universe Projects / construction-site-safety` (Object Detection task).
- Version `v30` (`raw-images_latestversion`) is publicly indexed as a **raw / unaugmented** release containing **717 images**, split into **Train: 521 (73%)**, **Validation: 114 (16%)**, and **Test: 82 (11%)** (`521 + 114 + 82 = 717`).
- Preprocessing indexed for `v30`: **Auto-Orient applied**; **Augmentations: None** at this version layer (other versions such as v27/v28 expand to ~2,801 images via augmentation).
- Public dataset mirrors (e.g., Kaggle `snehilsanyal/construction-site-safety-image-dataset-roboflow`, 2023) cite **10 core classes**: `Hardhat`, `Mask`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Person`, `Safety Cone`, `Safety Vest`, `machinery`, `vehicle`.
- The broader Roboflow Universe project page indexes **25 total taxonomy classes** across project history: `truck`, `bus`, `Mask`, `vehicle`, `van`, `fire hydrant`, `SUV`, `Person`, `Excavator`, `Hardhat`, `sedan`, `trailer`, `Ladder`, `Safety Vest`, `dump truck`, `Gloves`, `machinery`, `mini-van`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Safety Cone`, `semi`, `truck and trailer`, `wheel loader`.
- Ultralytics `construction-ppe` (used to train `best.pt`) is a **separate publisher release** (Nov 2026, Ultralytics team, `1,012` images, `12` classes, mixed real + AI-generated/synthetic imagery).

### 2.2 Publisher Claims (Unverified Independently Without Download)
- Published image count of `v30` is **717** raw images.
- Published license on the Roboflow project page is **CC BY 4.0**.
- Version label `raw-images_latestversion` claims no version-level augmentations were applied (does not by itself rule out near-duplicates or multi-frame grabs uploaded in the source pool).
- Publisher categorizes the dataset for construction-site PPE compliance / object detection (and related project versions appear in Roboflow 100 / community YOLO tutorials).

### 2.3 Unknown Information (Cannot Confirm Without Interactive Browser View or Approved Export)
- **Exact `v30` active class list:** Public search indexes conflict between the **10-class** core set and the **25-class** project taxonomy (e.g., whether `Gloves`, `Excavator`, `Ladder`, `truck`, `bus`, `van`, etc. actually appear inside `v30`'s `data.yaml` or have zero annotations in `v30`).
- **Per-class annotation counts / class balance:** Roboflow's Dataset Health Check charts are client-rendered; exact instance counts (especially for `NO-Hardhat`, `NO-Safety Vest`, and `Person`) and counts of null/background images or unannotated objects are **NOT publicly verified**.
- **Source-image provenance:** No public manifest lists original camera/site identifiers, capture dates, photographer/source URLs, web-scrape origin, stock-photo license status, or whether frames came from YouTube/CCTV videos or public datasets (e.g., SHWD, Hard Hat Workers, Pictor-v3).
- **Original video/site grouping:** No `source_video_id` or `source_site` mapping is publicly documented.
- **Exact split-creation method:** Whether `v30`'s `521 / 114 / 82` split was random image-level splitting vs. grouped by site/video cannot be verified publicly.
- **Cross-dataset duplicate overlap:** Exact SHA-256 and perceptual-hash overlap between `v30` and Ultralytics `construction-ppe` (`1,012` images) is **unknown** until hashed locally after approval.
- **Annotation policy parity & quality:** Exact bounding-box conventions (head vs. full face, upper torso vs. full body, occluded/distant worker treatment, consistency across annotators) and inter-annotator agreement are **unknown**.
- **Worker privacy / consent:** No public record confirms whether identifiable workers in source images gave consent or whether images were scraped from public websites/videos.

---

## 3. Licensing Concerns & CC BY 4.0 Attribution Requirements

### Published License
- **Creative Commons Attribution 4.0 International (`CC BY 4.0`)** (as published on the Roboflow Universe project page).

### CC BY 4.0 Obligations (If Approved & Used)
1. **Attribution:** Credit the creator/publisher (*Roboflow Universe Projects — "Construction Site Safety", version `v30` (`raw-images_latestversion`)*) and include the source URL (`https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety`).
2. **License link:** Provide a link to `https://creativecommons.org/licenses/by/4.0/`.
3. **Indication of changes:** Explicitly document any modifications made (e.g., class remapping to SafeSite AI IDs, dropped classes, deduplication exclusions, re-splitting, or manual label corrections).
4. **No additional restrictions:** Do not apply legal terms or DRM that restrict rights granted by CC BY 4.0 on redistributed derivatives (note: keeping evaluation data private/unredistributed avoids redistribution issues).

### Licensing Concerns & Caveats
- **Upstream rights risk (important):** Roboflow Universe community/aggregated datasets frequently incorporate web-collected images or video frames without per-image upstream license manifests. A `CC BY 4.0` badge on the project page does **not** guarantee that every individual upstream image is free of third-party copyright, stock-photo terms, or publicity/privacy restrictions.
- **Academic vs. commercial risk:** For internal/academic read-only evaluation (non-redistributed), risk is generally lower once provenance is checked; for **commercial redistribution, product marketing, or public re-hosting**, obtain upstream verification or prefer self-collected consenting media / documented CC0/Pexels-attributed sources.
- **Model license interaction:** SafeSite AI's `best.pt` (Ultralytics YOLO26n) remains **AGPL-3.0**; training or fine-tuning on CC BY 4.0 data does **not** remove AGPL-3.0 obligations on `best.pt`.
- **Save license evidence:** Before any approved download, save a dated screenshot or copy of the Roboflow `v30` page showing `CC BY 4.0`, the exact `README.dataset.txt` / citation exported with `v30`, and record `license = "CC BY 4.0"` + exact attribution in `manifest.csv`.

---

## 4. Provenance, Split Verification & Duplicate / Leakage Concerns

### Can the Published `521 / 114 / 82` Split Be Verified for Leakage?
**NO — not from public metadata alone.**

Reasons:
1. Random image-level splitting on datasets containing burst photos, multi-angle shots of the same job site, or video frames puts near-identical scenes in both `train` and `test` (inflating apparent test accuracy).
2. Because `v30` publishes no `source_video_id` or `source_site` metadata, **external inspection cannot verify site-level or video-level independence** inside `521 / 114 / 82` — and likewise, the dataset's `82`-image test split alone is small for tight per-class recall confidence intervals on `no_helmet` and `no_vest`.
3. Cross-dataset contamination with `construction-ppe.yaml` (`best.pt`'s training set, including its `12` real-world additions) cannot be ruled out without local hashing — especially because web-popular construction-safety images frequently appear in multiple public datasets.
4. `Auto-Orient` preprocessing rewrites image bytes/EXIF orientation, which breaks exact SHA-256 matching against original un-oriented downloads — making **perceptual hashing (dHash)** mandatory alongside SHA-256!

### Future Duplicate-Check Procedure (Run ONLY After Explicit Download Approval)

All steps stay strictly inside gitignored `training/dataset_work/` (never `backend/storage/` or MongoDB), reusing `training/dataset_prep/hashing.py` and `training/dataset_prep/splits.py`:

1. **Isolated quarantine placement:**
   - Save approved `v30` export under `training/dataset_work/candidates/roboflow_css_v30/` (gitignored).
   - Keep `construction-ppe.yaml` reference hashes (from the Colab training pool — **all `810` train + `202` val images**) in `training/dataset_work/reference_hashes/construction_ppe_hashes.csv`.
2. **Inventory & hashing of both pools:**
   - Compute streaming **SHA-256** (`compute_sha256()`) and **64-bit grayscale dHash** (`compute_dhash()`) on **all `717` images** across `v30`'s `train` (`521`), `valid` (`114`), and `test` (`82`) folders (ignoring published split boundaries initially).
   - Also compute rotated/flipped dHash checks (horizontal flip of each candidate image) to catch mirrored web copies (`fliplr` duplicates) and resized/re-encoded images!
3. **Cross-dataset contamination check (`v30` vs. `construction-ppe`):**
   - **Exact match:** Any SHA-256 match → mark `excluded` (`notes = "EXACT_MATCH_WITH_TRAIN_SET"`).
   - **Strong near-duplicate:** dHash Hamming distance `≤ 6` (normal or horizontally flipped) → mark `excluded` (`notes = "NEAR_DUP_WITH_TRAIN_SET"`).
   - **Borderline review zone:** dHash Hamming distance `7–10` → visually inspect side-by-side in a local HTML/grid review; exclude if same site/frame/crop.
   - *(Optional enhancement for crops/severe perspective shifts)* Compare CLIP/MiniLM-free image embeddings (only inside an isolated Colab notebook or separate script, **never** inside the main FastAPI process on Windows due to OpenMP!).
4. **Intra-dataset duplicate & scene clustering (inside `v30`):**
   - Run `find_duplicates(rows, max_dhash_distance=6)` and `build_group_clusters(rows, max_dhash_distance=6)` across all `717` images.
   - Flag any cluster crossing `v30`'s published `train / valid / test` folders via `verify_split_integrity()`.
   - Record visually obvious same-site / same-video groups manually in `source_site` / `source_video_id` so related images stay locked together.
5. **Quality check & provenance log:**
   - Run `pipeline inventory` to flag corrupt, low-res, blurry, dark, overexposed, or low-contrast images (`quality_flags`).
   - Record `source_dataset = "roboflow_css_v30"`, `license = "CC BY 4.0"`, exact attribution, and `consent_verified = false` (public dataset, no individual worker consent doc).

---

## 5. Target Class Mapping, Ambiguities & Manual Review Checklist

### 5.1 SafeSite AI Target Class Mapping (5 Required Classes)

| Candidate Label (Published Taxonomy) | SafeSite AI `best.pt` Class Name | SafeSite AI `best.pt` Model ID | `detector.py` Alias Match? | Action on Approved Export |
|---|---|---:|:---:|---|
| `Person` | `Person` | **`5`** | Yes (`PERSON_LABELS`) | **Remap** Roboflow ID → `5` |
| `Hardhat` | `helmet` | **`0`** | Yes (`HELMET_LABELS`) | **Remap** Roboflow ID → `0` |
| `NO-Hardhat` | `no_helmet` | **`6`** | Yes (`NO_HELMET_LABELS`) | **Remap** Roboflow ID → `6` *(manual audit mandatory!)* |
| `Safety Vest` | `vest` | **`2`** | Yes (`VEST_LABELS`) | **Remap** Roboflow ID → `2` |
| `NO-Safety Vest` | `no_vest` | **`11`** | Yes (`NO_VEST_LABELS`) | **Remap** Roboflow ID → `11` *(manual audit mandatory!)* |

### 5.2 Non-Target / Unmapped Classes (Must NOT Be Conflated)

| Candidate Label (10- or 25-Class Taxonomy) | SafeSite AI `best.pt` Equivalent | Handling Rule |
|---|---|---|
| `Gloves` *(if present in v30)* | `1: gloves` *(non-target)* | Optional remap to `1` only for logging; do not mix into 5-class KPIs. Verify whether `no_gloves` exists (likely absent!). |
| `Mask`, `NO-Mask` | **None** | **Drop** from evaluation ground truth (not supported by `best.pt`). |
| `Safety Cone`, `Ladder`, `fire hydrant` | **None** | **Drop** from ground truth (keep images as **hard negatives** for `helmet`/`vest` false-positive testing!). |
| `machinery`, `Excavator`, `wheel loader`, `dump truck`, `vehicle`, `truck`, `bus`, `van`, `SUV`, `sedan`, `mini-van`, `semi`, `trailer`, `truck and trailer` | **None** (**do NOT map to `10: forklift`!**) | **Drop** from ground truth — `best.pt` class `10` is specifically `forklift`, not general construction machinery or road vehicles. |

### 5.3 Class Mapping Ambiguities & Manual Review Triggers

1. **Box extent mismatch on `NO-Hardhat` (`→ 6: no_helmet`):** Check whether boxes tightly cover the **exposed head/hair** (matching `best.pt` / `ANNOTATION_GUIDELINES.md`) vs. full face, head+shoulders, or entire worker. Severe box-extent differences depress IoU/mAP50-95 even when the model is right.
2. **Box extent mismatch on `NO-Safety Vest` (`→ 11: no_vest`):** Check whether boxes cover the **upper torso** vs. full person body. Also verify SafeSite AI's `ppe_validator.py` torso band (`20%–80%` vertical of `Person` bbox) aligns when evaluating full pipeline rules.
3. **Occlusion & out-of-frame policy drift:** Ultralytics `construction-ppe` explicitly **omits** `no_helmet` / `no_vest` when a head or torso is hidden or cropped out. Audit `v30` for images where occluded/cropped workers are erroneously labeled `NO-Hardhat` or `NO-Safety Vest` (or vice versa — unannotated clearly exposed heads!).
4. **Caps, beanies, hoods, welding helmets, bump caps:** Confirm consistency with `ANNOTATION_GUIDELINES.md` §3.3 (non-protective headwear → `no_helmet` only if clearly distinguishable; otherwise mark `ambiguous`).
5. **Plain orange/yellow shirts vs. reflective safety vests:** Confirm bright non-reflective clothing is not mislabeled `Safety Vest` (and backpacks/harnesses over vests are not mislabeled `NO-Safety Vest`).
6. **Hard negatives:** Verify traffic cones, orange barriers, mannequins, reflections, and posters/billboards are not labeled as `Hardhat`, `Safety Vest`, or `Person`.
7. **Missing ground-truth annotations (unlabeled workers):** Community datasets sometimes miss background or distant workers, creating artificial "false positives" when evaluating `best.pt`. Sample **100% of any selected test subset** for dual review before trusting Precision/Recall metrics.
8. **Synthetic / AI-generated images:** Check if `v30` includes stock composites, staged studio photos, or AI-generated images — tag them separately so real-site generalization is reported honestly.
9. **Eval-metric scope:** Report **5-class evaluation metrics (`Person`, `helmet`, `no_helmet`, `vest`, `no_vest`)** only — **never** report a 12-class macro-mAP over classes missing ground-truth labels (`boots`, `no_boots`, `goggles`, `no_goggle`, `no_gloves`, `forklift`, and possibly `gloves`).

---

## 6. Dataset Suitability Assessment

| Proposed Role | Verdict | Rationale |
|---|---|---|
| **Drop-in Independent Test Set (as-is)** | **NO** | Exact `v30` class list and Health Check counts are unverified; no `source_site`/`source_video_id` metadata; cannot rule out internal split leakage or overlap with `construction-ppe.yaml` without hashing; unknown box-extent/occlusion consistency; only 5 of 12 `best.pt` classes match. |
| **External Academic Benchmark (Secondary Test Set — after QA)** | **CONDITIONAL YES** | After explicit download approval, **if** (1) exact `v30` class list & per-class counts confirm meaningful `NO-Hardhat` & `NO-Safety Vest` support, (2) cross-dataset SHA-256 + dHash (+ flip) deduplication removes all overlap with `construction-ppe.yaml`, (3) same-scene/video clusters are audited, (4) target IDs are remapped `5,0,6,2,11`, and (5) **100% manual label QA** is completed on the held-out subset, it can serve as a **secondary, public-photo external benchmark**. It will still **not** prove site-specific CCTV readiness (angle, lens distortion, lighting, and temporal ByteTrack behavior require real continuous site video). |
| **Supplementary Training Data** | **DEFERRED / CONDITIONAL** | Could supplement future fine-tuning (especially if `no_helmet` / `no_vest` instance counts are substantial and distinct from `construction-ppe.yaml`), **but** any images used for training/tuning must be **permanently barred** from independent test evaluation, and training is explicitly out of scope in Phase 8.2. |
| **Real CCTV / ByteTrack Validation** | **NO** | Still frames cannot validate temporal PPE smoothing, worker tracking continuity, ID switches, occlusion recovery, or real RTSP frame quality. |

---

## 7. Outstanding Approval Requirements (STOP Gate)

No dataset files have been downloaded, and this dataset has **not** been assigned to any split. Before proceeding past this preflight, please explicitly confirm:

1. **Manual browser pre-check (recommended first, zero download):** Open `https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety` → version `v30` → **Classes / Health Check** and share:
   - Exact class list shown in `v30` (10 classes vs. 25 classes vs. other).
   - Per-class annotation counts (especially `Person`, `Hardhat`, `NO-Hardhat`, `Safety Vest`, `NO-Safety Vest`).
   - Exact license badge and citation text displayed on the `v30` page.
2. **Download approval:** Explicitly approve (or reject) downloading `v30` in YOLO format **solely into gitignored `training/dataset_work/candidates/roboflow_css_v30/`** for read-only hashing, quality audit, and manual label inspection (no training, no split assignment yet).
3. **Intended use:** Confirm whether you want `v30` evaluated strictly as a **secondary external benchmark candidate** (keeping it completely out of future training) or split between candidate training and evaluation (only after hashing & clustering).
4. **Reference hash availability:** Confirm whether you have access to the Colab `construction-ppe.yaml` dataset archive (or its SHA-256 + dHash CSV) so cross-dataset deduplication can run directly against all `1,012` training/val images.
5. **Commercial vs. academic scope:** Confirm whether SafeSite AI remains **academic/research only** (important for both `CC BY 4.0` upstream-image risk and `best.pt` `AGPL-3.0`).

**Stopping here per strict inspection-only scope. No download, export, split assignment, or training was performed.**
