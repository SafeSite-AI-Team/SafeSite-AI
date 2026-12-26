# SafeSite AI — Existing Training Dataset Deduplication Readiness Audit

**Mode:** **STRICT READ-ONLY AUDIT** (no downloads, no hash generation for datasets, no file/DB/weight modifications)  
**Target Comparison Dataset:** `VincentGOURBIN/ppe-detection` (`valid: 164`, `test: 101`)  
**Date:** `2026-12-24`  
**Overall Dedup Readiness:** **`NOT READY — REFERENCE TRAINING IMAGES & HASH MANIFESTS ABSENT LOCALLY`**

---

## 1. Executive Summary (Answers to Audit Questions)

| Audit Question | Result |
|---|---|
| Exact number of original training images **present locally** | **`0`** (`0` raw `train` images, `0` raw `val` images) |
| External published count of `construction-ppe.yaml` *(not verified locally)* | `1,012` (`810` train / `202` val; updated from initial `1,000`-image release). `model_card.json` and `args.yaml` did **not** record the exact downloaded count during the Colab run. |
| `training/construction-ppe.yaml` present in workspace? | **No** (does not exist anywhere in workspace or scratch; only header/template `training/dataset_prep/dataset_template.yaml` exists). |
| Existing training image directories | **None** in workspace or scratch. |
| Existing SHA-256 hash manifest | **No** (computed in-memory only inside Colab Cell 4; never saved or exported). |
| Existing perceptual-hash (dHash / pHash) manifest | **No** (not implemented in the Colab notebook). |
| Ready to deduplicate against `VincentGOURBIN/ppe-detection`? | **No — blocked** until `construction-ppe` reference images or exported SHA-256 + dHash hashes are made available locally (with approval). |
| `backend/storage/models/best.pt` SHA-256 unchanged? | **Confirmed unchanged:** `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` |

---

## 2. Detailed Inspection Findings

### 2.1 `construction-ppe.yaml` & Image Directory Search
Searched the entire repository (excluding `node_modules`, `.venv`, and `dist`), `training/`, and the external scratch directory (`p65_artifact/`):

- **`construction-ppe.yaml`:** **Not found.** In `training/safesite_ppe_yolo26n_colab.ipynb` Cell 3, `DATASET_YAML = "construction-ppe.yaml"` referred to Ultralytics' built-in dataset alias downloaded onto Google Colab's ephemeral VM (`/content/...`).
- **Workspace image directories:** **None exist** (`training/` contains only `.gitignore`, `README.md`, `safesite_ppe_yolo26n_colab.ipynb`, and `training/dataset_prep/`).
- **External scratch artifact (`p65_artifact/`):** Contains **no raw training or validation images**. It holds only **annotated** Colab preview outputs (`error_review/err_source-*.jpg` [10 files], `sample_predictions/pred_source-*.jpg` [6 files], `train_samples.png`, and `class_distribution.png`). Annotated preview overlays **cannot** be used to reliably compute exact SHA-256 or clean perceptual hashes of the original `1,000–1,012` training/val images.

### 2.2 Existing Dataset Metadata & Class Mappings Found Locally
- `p65_artifact/model_card.json` — Records `dataset: "construction-ppe.yaml"`, `dataset_license: "CC BY 4.0"`, `best_pt_sha256`, exact 12-class dictionary (`0: helmet`, `1: gloves`, `2: vest`, `3: boots`, `4: goggles`, `5: Person`, `6: no_helmet`, `7: no_goggle`, `8: no_gloves`, `9: no_boots`, `10: forklift`, `11: no_vest`), Colab `val` metrics, and `independent_test_metrics: "not_run"`.
- `p65_artifact/args.yaml` — Records `model: yolo26n.pt`, `data: construction-ppe.yaml`, `epochs: 100`, `imgsz: 640`, `seed: 42`.
- `p65_artifact/val_per_class_metrics.csv` — Per-class Colab `val` metrics for all 12 classes.
- `training/dataset_prep/schema.py` & `training/dataset_prep/dataset_template.yaml` — Exact 12-class schema matching `best.pt`.
- `training/dataset_prep/manifest_template.csv` — Empty **header-only** template (`407` bytes; `0` data rows).

### 2.3 SHA-256 & Perceptual-Hash Manifest Audit
Inspection of `training/safesite_ppe_yolo26n_colab.ipynb`:
- **Cell 4 (`code`):** Computes `hashlib.sha256(img_path.read_bytes()).hexdigest()` **in memory only** to print `Exact SHA-256 duplicates between train and val`. Does **not** persist hashes to CSV/JSON.
- **Cell 10 (`code`):** Computes SHA-256 hashes *in memory only* for an optional uploaded independent test set.
- **Cell 13 (`code`):** Exports `best.pt`, `model_card.json`, plots, and CSV metrics into `safesite_ppe_yolo26n_artifacts.zip` — does **not** include any image SHA-256 manifest, `construction-ppe` file list, or perceptual-hash manifest.
- **Perceptual hashing (`dHash` / `pHash`):** **Absent** from the Colab notebook. (Implemented only later in `training/dataset_prep/hashing.py` during Phase 8.2, with `0` generated hash rows.)

---

## 3. Deduplication Readiness Against `VincentGOURBIN/ppe-detection`

**Status: `NOT READY`**

Without the original `construction-ppe.yaml` `train` and `val` images (or a complete exported SHA-256 + 64-bit dHash manifest covering every training/validation image), SafeSite AI **cannot** verify whether any of `VincentGOURBIN/ppe-detection`'s `valid` (`164`) or `test` (`101`) images duplicate or near-duplicate `best.pt`'s training data.

### Note on Letterboxing Preprocessing in `VincentGOURBIN/ppe-detection`
Even once reference `construction-ppe` images are obtained, exact SHA-256 alone is **insufficient** because `VincentGOURBIN/ppe-detection` applies `Auto-Orient` + `Resize to 640×640 (Fit with white edges)`. Therefore, cross-dataset deduplication must strip/crop uniform white letterbox padding (or compare against letterboxed reference copies) before computing **64-bit dHash** (+ horizontal-flip check, Hamming distance `≤ 6` exclude, `7–10` manual review).

### Minimum Prerequisite to Unblock Deduplication (Requires Explicit Approval)
1. Approve obtaining the `construction-ppe` reference pool (either via Ultralytics' official `CC BY 4.0` archive in a **temporary, gitignored** directory `training/dataset_work/reference_train/`, OR by running a tiny hash-only export cell in Colab that outputs `sha256` + `dhash` CSV without transferring raw images).
2. Approve downloading `VincentGOURBIN/ppe-detection` (`valid` + `test` splits only, into gitignored `training/dataset_work/candidates/vincent_ppe_detection/`).
3. Run cross-dataset SHA-256 + letterbox-aware dHash (+ flip) deduplication locally using `training/dataset_prep/hashing.py`.

---

## 4. Model Integrity & Non-Modification Confirmation

- **`backend/storage/models/best.pt` SHA-256 (verified read-only):**  
  `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` (**unchanged**)
- No datasets were downloaded.
- No dataset hashes were generated or modified.
- No dataset splits, model weights, training files, source code, MongoDB collections, or `.env` files were modified.
- Only this audit report (`training/dataset_prep/EXISTING_DATASET_DEDUP_READINESS.md`) was created.
