# SafeSite AI — Phase 8.2 Dataset Recovery Report

**Final Phase Status:** **`PARTIAL — LIMITATIONS IDENTIFIED`**  
**Date:** `2026-12-24`  

---

## 1. Authorized Downloads & Archive Verification

Both approved public datasets were downloaded using official public endpoints (zero API keys, zero authentication bypasses) strictly into gitignored `training/dataset_work/`:

| Dataset | Source URL | Declared License | Local Path | Integrity Result |
|---|---|---|---|---|
| **Ultralytics `Construction-PPE`** (`v0.0.0` release) | `https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip` | `CC BY 4.0` *(dataset)*; YAML carries Ultralytics `AGPL-3.0` header | `training/dataset_work/reference_train/` | Exact size match **`647,666,037` bytes** (resumed cleanly after initial EOF truncation at `504,545,280` bytes); `zipfile.testzip()` → **`None` (0 corrupt entries)**; archive SHA-256 `e5817aa9c73f33e525d76ca6bc6af4e4eac9dcea9bcfef1cfd1a71c09fbc1232`; safely extracted **`2,004` files** (path-traversal & symlink checks passed). |
| **`VincentGOURBIN/ppe-detection`** (`valid` + `test` only) | `https://huggingface.co/datasets/VincentGOURBIN/ppe-detection` (`vincentspace/ppe-detection-1-cniwr` v2) | `CC BY 4.0` *(declared; **upstream watermark red flags found — see §4!**)* | `training/dataset_work/external_candidate/vincent_ppe_detection/` | Downloaded **`534` files (`12,894,809` bytes)**: `valid` (`164` imgs + `164` labels), `test` (`101` imgs + `101` labels), + `4` metadata files (`data.yaml`, `README.*`). **`train` split (3,447 augmented images) was NOT downloaded.** |

---

## 2. Recovery Parity Check — Recovered `Construction-PPE` vs. Original Colab Run

Compared recovered `training/dataset_work/reference_train/extracted/construction-ppe/` against retained Colab artifacts (`p65_artifact/model_card.json`, `args.yaml`, `val_per_class_metrics.csv`, `class_distribution.png`, and 16 annotated preview JPEGs):

| Parity Check | Recovered `v0.0.0` Release | Original Colab Training Record | Match? |
|---|---|---|:---:|
| Image counts | **`800` train + `200` val = `1,000` images** | `construction-ppe.yaml` (`800` train / `200` val; doc later updated to `1,012`!) | **Matches `1,000`-image `v0.0.0` release** |
| Total bounding boxes | **`11,902` train + `2,961` val = `14,863` boxes** | Visual bars in `class_distribution.png` & published `14,863` count | **Exact match** |
| Class names & IDs (`0..11`) | `helmet, gloves, vest, boots, goggles, Person, no_helmet, no_goggle, no_gloves, no_boots, forklift, no_vest` | Identical in `model_card.json` & `val_per_class_metrics.csv` | **Exact match** |
| Preview filename stem parity (`error_review/` + `sample_predictions/`) | **`10 / 10` (`100%`) unique `source-*` stems found inside recovered `val/`** (`0` missing, `0` in `train`) | `10` unique `val` preview stems in `p65_artifact/` | **100% match** |
| All 24 class-distribution bar heights (`12` classes × `train`/`val`) | `helmet 1282/294`, `gloves 1548/381`, `vest 1476/340`, `boots 2003/481`, `goggles 612/139`, `Person 1962/481`, `no_helmet 634/179`, `no_goggle 265/82`, `no_gloves 839/203`, `no_boots 569/178`, `forklift 275/73`, `no_vest 437/130` | Visually matches every bar in `p65_artifact/class_distribution.png` | **Exact visual match** |

### Parity Verdict (Honest Qualification)
**High-confidence parity** with the `1,000`-image `v0.0.0` Ultralytics `Construction-PPE` dataset used in the Colab run (10/10 preview stems + all 24 class bars + total `14,863` boxes match). **We do not assume bit-for-bit parity** because the original Colab notebook did not save an archive SHA-256 or per-image hash manifest covering all 1,000 files.

---

## 3. Licensing & Provenance Concerns Uncovered

- **Ultralytics `Construction-PPE`:** Official release, `CC BY 4.0`, high-resolution images (`2048×1360`, `2048×2048`, `2048×1152`, etc.), zero stock watermarks seen in sampled previews. Used **strictly as a read-only deduplication reference pool**.
- **`VincentGOURBIN/ppe-detection` — CRITICAL UPSTREAM LICENSING FINDING:** Despite declaring `CC BY 4.0`, visual spot-checking just 4 images **immediately exposed two watermarked commercial stock photos**:
  1. `valid/standing_8_11_23-13-_jpg.rf.1e5fde11fffd5c5e388065262ee3d5d9.jpg` — **`alamy` watermark (`Image ID: WXHFN6`, `www.alamy.com`)** white-background studio cutout of a casual person (not a construction scene!).
  2. `test/ppe_0188_jpg.rf.8eaace27ab843b8ec6fd24369c11d3c5.jpg` — **`dreamstime` watermark (`ID 117869332`, `Download from Dreamstime.com`)** studio stock photo!
  3. Additionally, `test/ppe_0709_jpg...` is a press photo of two dignitaries visiting a site in suits/coats (not typical construction CCTV).
  - **Impact:** Upstream copyright clearance under `CC BY 4.0` **cannot be verified** for `VincentGOURBIN/ppe-detection`, and any image bearing commercial stock watermarks must be **excluded** before using even an internal academic benchmark.

---

## 4. Non-Modification & Safety Confirmation

- Original extracted datasets were **not altered** after extraction.
- `training/dataset_work/` is excluded from Git by `training/.gitignore`.
- `backend/storage/models/best.pt` SHA-256 verified unchanged: `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`.
- No training, fine-tuning, or evaluation of `best.pt` was run; no backend/frontend source code, MongoDB records, or `.env` files were modified.
