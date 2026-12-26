# SafeSite AI — Construction-PPE Training Dataset Recovery Audit

**Mode:** **STRICT READ-ONLY AUDIT** (no downloads, no Google Drive access, no hash creation, no modifications to `best.pt`, source code, MongoDB, `.env`, or splits)  
**Date:** `2026-12-24`  

---

## Overall Verdict

**Local / Artifact Recovery: `NOT POSSIBLE` (Original raw `train` / `val` images were never saved locally or exported by the notebook)**  
**Upstream Recovery (Requires Explicit Approval): `POSSIBLE` (Re-download Ultralytics' official `CC BY 4.0` `construction-ppe` release into gitignored `training/dataset_work/reference_train/`, noting version-parity caveat below)**

---

## 1. Original Colab Notebook & Saved Outputs Inspection

Inspected [safesite_ppe_yolo26n_colab.ipynb](../safesite_ppe_yolo26n_colab.ipynb):
- **Total cells:** `14`
- **Cells with saved execution outputs:** **`0`** (this file is the unexecuted source template, not a saved post-run notebook).
- **Dataset loading (Cell 4):** Calls `check_det_dataset("construction-ppe.yaml", autodownload=True)` — downloads Ultralytics' `Construction-PPE` dataset onto **Colab's ephemeral VM disk** (`/content/...`).
- **Workspace paths used (Cell 3):**
  - `PROJECT_DIR = Path("/content/safesite_runs")`
  - `EXPORT_DIR = Path("/content/outputs/safesite_ppe_export")`
  - `INDEPENDENT_TEST_DIR = Path("/content/independent_test")` *(optional)*
- **Export archive contents (Cell 13):** Zips `EXPORT_DIR` into `/content/safesite_ppe_yolo26n_artifacts.zip` containing `best.pt`, `model_card.json`, plots, `val_per_class_metrics.csv`, `args.yaml`, and up to 10/6 annotated preview JPEGs (`error_review/` and `sample_predictions/`). It does **not** include raw dataset images, labels, `construction-ppe.yaml`, or any SHA-256/dHash manifest.

---

## 2. Exported Artifacts & Local Files Inspected

| Location | Contents Found | Raw Training / Val Images Present? |
|---|---|---|
| `training/` (workspace) | `.gitignore`, `README.md`, `safesite_ppe_yolo26n_colab.ipynb`, `dataset_prep/` (scripts, templates, docs) | **No (`0`)** |
| `scratch/p65_artifact/` (extracted artifact archive) | `best.pt`, `args.yaml`, `model_card.json`, `val_per_class_metrics.csv`, `class_distribution.png`, `train_samples.png`, `error_review/` (10 annotated JPEGs), `sample_predictions/` (6 annotated JPEGs) | **No (`0` raw; overlays only)** |
| `%USERPROFILE%\Downloads` | **`ACCESS_ERROR: Access is denied`** inside the sandbox (not inspected further; **not assumed empty**) | **Not verified in sandbox** |

No exported dataset archive (e.g., `construction-ppe.zip`) or hash manifest (`sha256` / `dhash`) was found in the workspace or scratch directory.

---

## 3. Google Drive References Audit

Searched all files under `training/` and `docs/` and all 14 cells of `safesite_ppe_yolo26n_colab.ipynb`:
- **`drive.mount` / `/content/drive` calls in notebook:** **None (`0`).**
- **Google Drive URLs / folder IDs / shared links referencing the `1,012` Construction-PPE images:** **None (`0`).**
- Only generic mention found: `training/README.md:30` says *"upload it to Colab/Drive"* — referring solely to an **optional future independent test set**, not to saving the `Construction-PPE` training images.
- Google Drive itself was **not** accessed.

---

## 4. Can the Original Train & Validation Images Be Recovered?

| Recovery Source | Possible? | Notes |
|---|:---:|---|
| Local workspace / `training/` | **No** | Never stored in repository. |
| Saved Colab notebook outputs | **No** | `0` saved cell outputs in `safesite_ppe_yolo26n_colab.ipynb`. |
| Extracted `safesite_ppe_yolo26n_artifacts.zip` (`p65_artifact/`) | **No** | Contains only `best.pt`, metadata/metrics, and annotated preview overlays. |
| Google Drive (from project references) | **No documented copy** | No Drive mount or reference exists in project files. Check your personal Google Drive manually only if you saved a separate manual copy. |
| **Upstream Ultralytics `Construction-PPE` (`CC BY 4.0`)** | **Yes *(with approval + parity caveat)*** | Re-fetching Ultralytics' official `construction-ppe` archive provides the published `train`/`val` pool (`1,012` images in current docs vs. `1,000` initial release). Because `model_card.json` did not record an archive hash or exact image count, **check both `train`/`val` counts and compare class counts against `p65_artifact/class_distribution.png`** to confirm version parity. |

*(Important note: `VincentGOURBIN/ppe-detection` overlap deduplication is safest when comparing against **both** the current `1,012`-image `Construction-PPE` release and any older `1,000`-image copy if Ultralytics ever updated files.)*

---

## 5. Exact Next Action

Approve **one** of the following (no action taken yet):

1. **Recommended:** Explicitly authorize downloading Ultralytics' official **`Construction-PPE` (`CC BY 4.0`)** archive into gitignored `training/dataset_work/reference_train/` **solely as a read-only deduplication reference pool**, alongside downloading **`VincentGOURBIN/ppe-detection` (`valid` 164 + `test` 101)** into gitignored `training/dataset_work/candidates/vincent_ppe_detection/` — then run SHA-256 + letterbox-aware 64-bit dHash (+ horizontal-flip) cross-dataset deduplication without modifying `best.pt`, app code, MongoDB, or `.env`.
2. **Optional manual check first:** If you personally uploaded an executed Colab notebook or `construction-ppe` copy to your Google Drive or keep a separate copy in `Downloads`, confirm its location before any upstream download.

---

## 6. Non-Modification Confirmation

- No datasets were downloaded.
- Google Drive was not accessed.
- No hashes were generated or saved.
- No changes were made to `best.pt`, source code, MongoDB, `.env`, or dataset splits.
- Only this report (`training/dataset_prep/CONSTRUCTION_PPE_RECOVERY_AUDIT.md`) was created.
