# SafeSite AI — Phase 8.2 Report: Real Construction Media Dataset Preparation

**Status: `BLOCKED — REAL MEDIA REQUIRED` (Toolkit & Guidelines Ready)**

Date: `2026-12-23`

The Phase 8.2 dataset preparation workflow, class schema, duplicate/leakage controls, annotation guidelines, and licensing matrix are implemented and unit-tested. Actual dataset curation and independent model evaluation remain **blocked** because zero raw, unannotated construction-site images or videos exist in the workspace. No media, annotations, metrics, or accuracy scores were fabricated, and no public datasets were downloaded automatically.

---

## 1. Existing Model Baseline Reference (Read-Only)

- Weights: `backend/storage/models/best.pt` (unchanged)
- SHA-256: `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`
- Training dataset: `construction-ppe.yaml` (**CC BY 4.0**; ~1,000–1,012 images, 800 train / 200 val, **no official test split**)
- Model license: **AGPL-3.0** (Ultralytics default; Enterprise License required for closed-source commercial deployment)
- Colab validation metrics (**NOT independent test metrics**): Precision `0.8493`, Recall `0.7191`, mAP50 `0.7621`, mAP50-95 `0.5432`
- Key target-class weaknesses on `val`:
  - `no_helmet` (`id 6`): Recall **`0.5970`**, mAP50-95 `0.3982`
  - `no_vest` (`id 11`): Recall **`0.6615`**, mAP50-95 `0.4747`
  - `helmet` (`id 0`): Recall `0.8163`, mAP50-95 `0.6583`
  - `vest` (`id 2`): Recall `0.8566`, mAP50-95 `0.7105`
  - `Person` (`id 5`): Recall `0.8940`, mAP50-95 `0.7848`
- `independent_test_metrics`: **`"not_run"`**

---

## 2. Raw Media Inventory

Scanned the entire repository (excluding `node_modules`, `.venv`, `dist`, `playwright-report`, and `test-results`):

| Category | Count | Status |
|---|---:|---|
| Raw unannotated construction-site images | **0** | Missing |
| Raw unannotated construction-site / CCTV videos | **0** | Missing |
| Annotated preview images in workspace | **0** | (Colab preview JPEGs exist only outside the repo in scratch; excluded from independent test data) |
| Human-reviewed ground-truth label files | **0** | Missing |

**CLI inventory output (`python -m training.dataset_prep.pipeline inventory --media-root training/dataset_work/raw_media`):**
- `readiness_status`: **`"BLOCKED — REAL MEDIA REQUIRED"`**
- `blockers`: `["Zero raw unannotated construction-site images or videos found."]`
- `class_instance_counts`: `0` across all 12 classes (`target_5_class_counts`: `0` each for `helmet`, `vest`, `Person`, `no_helmet`, `no_vest`)
- `split_counts`: `train: 0`, `val: 0`, `test: 0`

---

## 3. Files Created and Updated

All dataset-prep code lives under `training/dataset_prep/` (outside `backend/storage/` and `backend/app/`):

- `training/.gitignore` — Extended to ignore `dataset_work/`, `raw_media/`, `extracted_frames/`, `prepared_dataset/`, populated manifests, `readiness_report.json`, and raw media extensions.
- `training/dataset_prep/__init__.py` — Package exports.
- `training/dataset_prep/schema.py` — Exact 12-class `best.pt` ID map, 5 target SafeSite AI classes, manifest schema, and `dataset.yaml` renderer.
- `training/dataset_prep/hashing.py` — Streaming SHA-256 + 64-bit OpenCV dHash + Union-Find clustering.
- `training/dataset_prep/quality.py` — Corrupt-file, resolution, Laplacian blur, brightness, contrast, and aspect-ratio checks.
- `training/dataset_prep/video_extract.py` — Streaming OpenCV frame extractor (`try ... finally: release()`) with provenance tracking.
- `training/dataset_prep/annotations.py` — Normalized YOLO `.txt` validator matching `best.pt` class IDs `0..11`.
- `training/dataset_prep/splits.py` — Leakage-free cluster-level `train`/`val`/`test` assignment and cross-split contamination audit.
- `training/dataset_prep/pipeline.py` — CLI (`inventory`, `extract-frames`, `validate-labels`, `split`, `report`).
- `training/dataset_prep/dataset_template.yaml` — YOLO dataset config template.
- `training/dataset_prep/manifest_template.csv` — Empty header-only tracking manifest.
- `training/dataset_prep/ANNOTATION_GUIDELINES.md` — Labeling rules for partial visibility, occlusion, ambiguous PPE, hard negatives, and dual-review QA.
- `training/dataset_prep/LICENSING_AND_DATASETS.md` — Public PPE dataset comparison, licensing caveats, and pre-download approval checklist.
- `training/dataset_prep/README.md` — Step-by-step usage guide.
- `training/dataset_prep/test_dataset_prep.py` — 7 unit tests using transient `tmp_path` fixtures only.
- `docs/phase8_2_dataset_readiness.md` — This report.

No backend source files, frontend source files, `.env` files, MongoDB collections, or model weights were modified.

---

## 4. Public Dataset Licensing Status

No external dataset was downloaded. See `training/dataset_prep/LICENSING_AND_DATASETS.md` for full details:

- **Ultralytics Construction-PPE** (`CC BY 4.0`, ~1,000–1,012 imgs, 12 classes): **Excluded from independent test** (already used to train `best.pt`).
- **Construction Site Safety (Roboflow Universe / Kaggle)** (`CC BY 4.0`, ~717 core imgs): Direct 5-class overlap; requires license verification on exact fork, class-ID remapping, and hash deduplication vs. Construction-PPE.
- **SH17** (Pexels-sourced, 8,099 imgs, 17 classes): Strong diversity, but lacks explicit `no_helmet`/`no_vest` labels; requires manual missing-PPE labeling and Pexels terms compliance.
- **Hard Hat Workers** (Northeastern Univ. / Roboflow, `CC BY 4.0`, 7,000+ imgs): Head protection only (no `vest`/`no_vest`).
- **SHWD** (MIT repo, 7,581 imgs): Head protection only; upstream SCUT-HEAD/web source rights require review.
- **CHV** (~1,330 imgs): Aggregated sources — requires upstream provenance & overlap audit.
- **Pictor-v3** (portions under `CC BY-NC-ND 4.0`): **Not recommended** without written permission.
- **Self-collected consenting site media / CC0 photos**: Recommended gold standard for Phase 8.3 independent evaluation.

---

## 5. Exact Media Needed to Unblock Phase 8.3

To unblock independent evaluation (`test` split):
1. **100–200+ raw, unannotated construction-site images** across multiple **distinct sites/angles** (disjoint from `construction-ppe.yaml`), OR **3–5 raw CCTV clips** (`≥ 30s` each, MP4/AVI/MOV/MKV/WEBM) with written site consent.
2. Balanced coverage across all **5 SafeSite AI target classes**: `Person`, `helmet`, `no_helmet`, `vest`, `no_vest`, including distant/occluded workers, low light, and hard negatives (orange cones, yellow machinery, caps, plain orange shirts).
3. Provenance metadata per file/batch (`source_site`, `source_video_id`, `license`, `attribution`, `consent_verified`).
4. Dual-reviewed YOLO `.txt` ground-truth labels following `training/dataset_prep/ANNOTATION_GUIDELINES.md`.

---

## 6. Split Integrity & Limitations

- **Split-leakage protections verified by unit test:** Union-Find clustering binds exact SHA-256 matches, dHash near-duplicates (`hamming ≤ 6`), same `source_video_id`, and same `source_site` into the same split. `verify_split_integrity()` detects and blocks all four leak classes.
- **Limitations:**
  - Zero real raw media available → readiness is `BLOCKED — REAL MEDIA REQUIRED`.
  - No training, fine-tuning, or real-world accuracy validation was performed.
  - dHash detects minor resizes/re-encodings/brightness shifts, not extreme crops or heavy perspective changes (site/video grouping addresses those when `source_site`/`source_video_id` are supplied).
  - Existing backend (`backend/`) and frontend (`frontend/`) source code were untouched; Phase 8.1 baselines remain unchanged (`91` backend pytest, `15` Vitest, `17` Playwright).

---

## 7. Next Step

Await approval and genuine raw licensed/consenting construction media before starting Phase 8.3.
