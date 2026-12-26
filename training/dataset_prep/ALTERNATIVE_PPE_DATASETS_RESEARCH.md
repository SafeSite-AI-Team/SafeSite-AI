# SafeSite AI — Alternative Public PPE Datasets Research (Phase 8.2)

**Purpose:** Identify publicly accessible, downloadable construction PPE datasets suitable for **independent evaluation** of SafeSite AI's `best.pt` (`YOLO26n`, trained on `construction-ppe.yaml`, `1,012` images, `12` classes, `CC BY 4.0`).  
**Mode:** Read-only metadata research only — **zero datasets downloaded**; no modifications to `best.pt`, training data, source code, MongoDB, or `.env`.  
**Date:** `2026-12-24`

---

## 1. Required Evaluation Criteria

SafeSite AI's `ppe_validator.py` and `best.pt` evaluate five target classes:

| Target Concept | `best.pt` ID | `best.pt` Class Name |
|---|---:|---|
| Worker / Person | `5` | `Person` |
| Helmet / Hard hat | `0` | `helmet` |
| Missing Helmet | `6` | `no_helmet` |
| Reflective / Safety Vest | `2` | `vest` |
| Missing Vest | `11` | `no_vest` |

An ideal independent evaluation dataset should provide: (1) all 5 classes, (2) downloadable annotations without anti-bot blocks or paid gates, (3) clear license allowing the intended use, (4) clean provenance with low overlap against `construction-ppe.yaml`, and (5) explicit `train` / `val` / `test` splits (unaugmented evaluation splits).

---

## 2. Full Candidate Comparison Matrix

| Candidate & Host | All 5 Target Classes? (Missing) | Exact Verified Classes | Image Count & Splits | Format | License & Commercial Use | Provenance & Leakage Risk | Access / Downloadability |
|---|---|---|---|---|---|---|---|
| **1. `VincentGOURBIN/ppe-detection`** (Hugging Face) | **Yes (5/5)** | `helmet`, `no-helmet`, `no-vest`, `person`, `vest` (`nc=5`, exact match!) | **`3,712` total** (`train: 3,447` **[3× offline augmented]**, `valid: 164`, `test: 101`) | YOLO `.txt` + `data.yaml` (`640×640` white-edge fit) | **`CC BY 4.0`** (commercial permitted w/ attribution; verify upstream image rights before redistribution) | Export of `vincentspace/ppe-detection-1-cniwr` v2 (Aug 2024). Upstream image origins **undocumented** → must dedup against `construction-ppe.yaml` & `train`; **use `valid + test` (`265` imgs) only**, not augmented `train`. | **Open** (HF API/files, no API key, no Cloudflare) |
| **2. `keremberke/construction-safety-object-detection`** (Hugging Face) | **Yes (5/5)** (+12 extra classes) | `barricade`, `dumpster`, `excavators`, `gloves`, `hardhat`, `mask`, `no-hardhat`, `no-mask`, `no-safety vest`, `person`, `safety net`, `safety shoes`, `safety vest`, `dump truck`, `mini-van`, `truck`, `wheel loader` (`17`) | **`398` raw/unaugmented** (`train: 307`, `valid: 57`, `test: 34`; Auto-Orient only) | COCO JSON (`data/{train,valid,test}.zip`) | **`CC BY 4.0`** (commercial permitted w/ attribution; upstream video/web rights unverified) | `README.dataset.txt` **explicitly lists 2 YouTube videos + 7 cloned Roboflow projects** (v1 of `roboflow-universe-projects/construction-site-safety`). High video-frame leakage risk across splits; must cluster & dedup vs. `construction-ppe.yaml`. | **Open** (HF zip downloads, no API key, no Cloudflare) |
| **3. `snehilsanyal/construction-site-safety-image-dataset-roboflow`** (Kaggle) | **Yes (5/5)** (+5 extra classes) | `Hardhat`, `Mask`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Person`, `Safety Cone`, `Safety Vest`, `machinery`, `vehicle` (`10`) | **`2,801` total** (`train: 2,605` **[augmented]**, `valid: 114`, `test: 82`) *(indexed metadata)* | YOLO `.txt` + `data.yaml` + `metadata.csv` + `count.csv` | **`CC BY 4.0`** (commercial permitted w/ attribution; same upstream Roboflow video/web caveat) | Mirror of Roboflow `construction-site-safety` (2023). Augmented `train` inflates count; `valid + test` (`196` imgs) overlaps project lineage with `keremberke` v1 and Roboflow v30. Must dedup vs. `construction-ppe.yaml`. | Free Kaggle account / token required |
| **`Simuletic/cctv-ppe-compliance-detection-dataset`** (Hugging Face) | **Yes (5/5)** (+`hardhat_wrong`, `vest_wrong`, `gloves`, `no_gloves`) | `person`, `hardhat`, `hardhat_wrong`, `no_hardhat`, `vest`, `vest_wrong`, `no_vest`, `gloves`, `no_gloves` (`9`) | **`200` sample** (`train: 162`, `val: 38`; `2,012` boxes; includes 50 compliant scenes) | YOLO + COCO | **`CC BY-NC 4.0`** (**non-commercial only**; paid license for commercial use) | **100% synthetic CCTV** (no real people → zero privacy risk, zero real-image leakage w/ `construction-ppe.yaml`). **Cannot replace real-world validation.** | **Open** (HF, no API key) |
| **`AlpaZZ/ppe-unified-v2`** (Hugging Face) | **No** (missing **`Person`**) | `helmet`, `no_helmet`, `vest`, `no_vest`, `gloves`, `no_gloves`, `goggles`, `no_goggles`, `boots`, `no_boots`, `mask`, `no_mask` (`12`) | `9,363` (`train: 7,824`, `val: 766`, `test: 773`) | YOLO (`tar` shards + `data.yaml`) | `CC BY 4.0` + `MIT` components | **DISQUALIFIED for independent evaluation:** Explicitly merges **`Ultralytics Construction-PPE`** (direct **train→test contamination** with `best.pt`!) plus `keremberke` sets. | Open (HF) |
| **SH17** (`10.5281/zenodo.12659325` / Kaggle / GitHub) | **No** (missing **`no_helmet`**, **`no_vest`**) | `Person`, `Head`, `Face`, `Glasses`, `Face-mask-medical`, `Face-guard`, `Ear`, `Earmuffs`, `Hands`, `Gloves`, `Foot`, `Shoes`, `Safety-vest`, `Tools`, `Helmet`, `Medical-suit`, `Safety-suit` (`17`) | `8,099` high-res images (`75,994` boxes; `train_files.txt`, `val_files.txt`) | YOLO + VOC | **`CC-BY-NC-4.0`** (**non-commercial**; Pexels source terms apply) | Pexels-sourced real photos (good diversity, low overlap risk vs. Roboflow video grabs), but lacks negative PPE labels; manual re-labeling required. | Zenodo API returned `files: []`; available via Kaggle / GitHub Pexels script |
| **Mendeley `10.17632/zkzghjvpn2.6`** | **No** (missing **`Person`**) | `Helmet`, `NoHelmet`, `NoVest`, `Vest` (`4`) | `2,286` (`640×640`) | YOLO | `CC BY 4.0` | Aggregates GitHub, Kaggle & **Roboflow** images — unverified overlap with `construction-ppe.yaml` & `snehilsanyal`. | Mendeley Data web download |
| **`jhboyo/ppe-dataset`** (Hugging Face) | **No** (missing **`Person`**, **`no_vest`**) | `helmet`, `head`, `vest` (`3`) | `15,500` (`train: 9,999`, `val: 2,750`, `test: 2,751`; `60,991` boxes) | YOLO | `MIT` (card metadata; verify upstream merged sources!) | Merges multiple public sources (Hard Hat Detection + Helmet/Vest); lacks `Person` and `no_vest`. | Open (HF) |
| **`farahtahir22/sitelens-ppe-four-class`** (Hugging Face) | **No** (likely 4-class; README gated) | Reported: `helmet`, `no-helmet`, `no-vest`, `vest` (no `Person`) | Unverified (`1K<n<10K` tag) | `dataset.zip` | `other` (`mixed-source-terms`) | Gated (`HTTP 401` on README); mixed license terms. | **Blocked / Gated (`401`)** |

---

## 3. Top Three Candidates for Independent Evaluation

### #1 — `VincentGOURBIN/ppe-detection` (Hugging Face) — **RECOMMENDED**
- **URL:** `https://huggingface.co/datasets/VincentGOURBIN/ppe-detection`
- **Verified details:** `nc=5` (`0: helmet`, `1: no-helmet`, `2: no-vest`, `3: person`, `4: vest`), `3,712` total images (`train: 3,447`, `valid: 164`, `test: 101`), `CC BY 4.0`, YOLO format, `640×640` white-edge letterbox, `Auto-Orient`, no Cloudflare/API gate.
- **Strengths:**
  - **Exact 5-for-5 class match** with SafeSite AI's validation classes — no unrelated classes (`mask`, `excavator`, `truck`, etc.) to strip out.
  - Native **YOLO `.txt` + `data.yaml`** requiring only a trivial 5-entry ID remap (`0→0`, `1→6`, `2→11`, `3→5`, `4→2`).
  - Largest unaugmented held-out candidate pair (`164 + 101 = 265` images) among the openly accessible 5-class YOLO datasets.
- **Risks & Mandatory Mitigations:**
  - `train` (`3,447`) contains **3× offline-augmented copies** (`±15°` rotation, `±10°` shear) of source images → **NEVER evaluate on `train`**, and verify `valid`/`test` images are unaugmented and disjoint from `train`.
  - Upstream image provenance inside `vincentspace/ppe-detection-1-cniwr` is undocumented → run **SHA-256 + 64-bit dHash (+ flip)** deduplication against all `1,012` `construction-ppe.yaml` images AND perform 100% manual label QA (box extents, occlusion policy, caps/shirts) before publishing metrics.
  - White-edge letterbox preprocessing (`640×640`) slightly reduces native aspect-ratio fidelity versus raw photographs.
  - Upstream photo copyright/consent is not individually verified; treat `CC BY 4.0` as suitable for **internal academic evaluation**, and audit upstream rights before any commercial redistribution.

### #2 — `keremberke/construction-safety-object-detection` (Hugging Face)
- **URL:** `https://huggingface.co/datasets/keremberke/construction-safety-object-detection`
- **Verified details:** `17` classes (includes all 5 targets), **`398` raw/unaugmented images** (`train: 307`, `valid: 57`, `test: 34`), COCO JSON (`data/*.zip`), `CC BY 4.0`, open HF download.
- **Strengths:**
  - **100% raw / unaugmented** (`Auto-Orient` only) — all `398` images can be audited as a single clean unaugmented pool (since SafeSite AI is NOT training on it).
  - **Most transparent provenance** among public Roboflow-derived sets: explicitly lists 2 YouTube source videos and 7 cloned Roboflow projects.
- **Drawbacks:**
  - COCO format requires conversion to YOLO `.txt` + remapping + dropping 12 non-target classes.
  - Official `valid + test` (`57 + 34 = 91`) is small, and YouTube video origin elevates near-duplicate/same-scene risk unless clustered with `build_group_clusters()`.

### #3 — `snehilsanyal/construction-site-safety-image-dataset-roboflow` (Kaggle)
- **URL:** `https://www.kaggle.com/datasets/snehilsanyal/construction-site-safety-image-dataset-roboflow`
- **Verified details:** `10` classes (includes all 5 targets), `2,801` total (`train: 2,605` augmented, `valid: 114`, `test: 82`), YOLO `.txt` + `metadata.csv`, `CC BY 4.0`.
- **Strengths:** Clean YOLO format, includes `metadata.csv` & `count.csv`, familiar 10-class schema.
- **Drawbacks:** Requires Kaggle login/API token; `train` split is heavily augmented; overlaps lineage with `keremberke` v1 and Roboflow v30 (do **not** combine blindly with #2 expecting independent sites!).

---

## 4. Final Recommendation

1. **Primary Candidate Recommended for Approval:** **`VincentGOURBIN/ppe-detection`** (`valid` `164` + `test` `101` = **`265` images** as an external public-photo benchmark candidate).
   - **Reason:** Only openly downloadable, non-gated, `CC BY 4.0` real-image dataset verified directly via live metadata to carry **all 5 exact SafeSite AI target classes in native YOLO format with zero extraneous classes** and a sizable `valid+test` split (`265` images).
2. **Optional Companion Checks (Strictly Separate Reporting):**
   - **`keremberke/construction-safety-object-detection` (`398` raw images)** as an optional cross-check (deduplicated against #1 so shared Roboflow scenes are not double-counted).
   - **`Simuletic/cctv-ppe-compliance-detection-dataset` (`200` synthetic CCTV images, `CC BY-NC 4.0`)** strictly as a **separate, labeled *synthetic* stress test** (night IR, `hardhat_wrong`/`vest_wrong`, and 50 compliant false-alarm scenes) — **never** mixed into real-world accuracy numbers or used commercially without a paid license.
3. **Important Caveat:** None of these public datasets can replace **consenting, continuous real-site CCTV video** for validating SafeSite AI's ByteTrack continuity, temporal PPE smoothing, zone entry geometry, and real camera-angle performance.

---

## 5. Required Actions Before Any Download (STOP Gate)

No dataset has been downloaded. Before downloading **`VincentGOURBIN/ppe-detection`**:
1. Explicitly approve downloading **`VincentGOURBIN/ppe-detection`** (or an alternate choice above) strictly into gitignored `training/dataset_work/candidates/vincent_ppe_detection/`.
2. Confirm academic/research vs. commercial scope (affects `CC BY 4.0` upstream-image audit, `CC BY-NC 4.0` eligibility for Simuletic/SH17, and `best.pt` `AGPL-3.0`).
3. Confirm whether `construction-ppe.yaml` image hashes are available for cross-dataset SHA-256 + dHash (+ horizontal-flip) deduplication before locking the final evaluation set.
4. Keep `training/dataset_work/` completely outside `backend/storage/`, MongoDB, and Git.

---

## 6. Verification Scope & Non-Modification Confirmation

- Metadata inspected via **read-only** public Hugging Face API (`README`, `data.yaml`, `README.roboflow.txt`, `README.dataset.txt`, file tree counts), Zenodo API (`12659325`), and public web-search indexes.
- **No images, labels, archives, parquet files, or model weights were downloaded.**
- **No modifications** were made to `best.pt`, training data, backend/frontend source code, MongoDB, or `.env` files.
- Only this report (`training/dataset_prep/ALTERNATIVE_PPE_DATASETS_RESEARCH.md`) was created.
