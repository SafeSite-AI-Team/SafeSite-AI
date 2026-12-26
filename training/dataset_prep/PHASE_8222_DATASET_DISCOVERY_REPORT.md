# SafeSite AI — Phase 8.2.2 Alternative Independent PPE Evaluation Dataset Discovery Report

**Date:** 2026-12-24  
**Mode:** Strictly read-only discovery & metadata audit (**zero datasets downloaded**, zero modifications to `best.pt`, existing datasets, training splits, `.env`, MongoDB, or application code).  
**Rejected baseline:** `VincentGOURBIN/ppe-detection` (including its 16-image clean pool — **must not be used for evaluation or training**).  
**Target classes required (`best.pt` IDs):** `0: helmet`, `6: no_helmet`, `11: no_vest`, `5: Person`, `2: vest`.  
**Companion deliverables:**
- [PHASE_8222_CANDIDATE_COMPARISON.csv](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_8222_CANDIDATE_COMPARISON.csv) (**22** audited entries)
- [PHASE_8222_PROVENANCE_AND_LICENSE_AUDIT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_8222_PROVENANCE_AND_LICENSE_AUDIT.md)

---

## 1. Executive Summary

Twenty-two candidate/baseline datasets were audited across Hugging Face, GitHub, Zenodo, Mendeley Data, Kaggle, Roboflow 100, and academic literature (`arXiv`, *Automation in Construction*, *Sensors*, *Data in Brief*, *JSSR*). Metadata was checked directly via public read-only JSON/README/YAML/tree endpoints (zero archives, images, videos, or weights downloaded).

| Decision Category | Count | Candidates |
|---|---:|---|
| **`PROMISING`** | **0** | *(None — see finding below)* |
| **`CONDITIONAL`** | **3** | `Mariiiiiiiia/construction-site-ppe` (`C01`), `SFCHD` (`C02`), `SH17` (`C03`) |
| **`REJECTED`** | **19** | `C04`–`C22` (Roboflow scrapes, missing classes, synthetic, NC-ND, or train leakage) |
| **Total audited** | **22** | — |

> [!IMPORTANT]
> **Key Ecosystem Finding — Zero `PROMISING` Public Datasets Found:**  
> No publicly downloadable, real-construction-site dataset discovered in this audit simultaneously satisfies **all four** Phase 8.2.2 requirements: (1) verifiable image-level rights/licensing, (2) genuine construction-site / CCTV imagery free of stock/watermark contamination, (3) native bounding-box labels for all five SafeSite AI classes (`helmet`, `no_helmet`, `vest`, `no_vest`, `Person`), and (4) statistically sufficient independent scenes for `no_helmet` and `no_vest`. Rather than inflate a rating, **0** candidates are labeled `PROMISING` and **3** genuinely traceable/real-camera datasets are labeled **`CONDITIONAL`** with exact missing-evidence gates.

---

## 2. Detailed Profiles of the Three `CONDITIONAL` Candidates

### `C01` — `Mariiiiiiiia/construction-site-ppe` (**Strongest Traceable Construction-Site Candidate**)
- **Host / Code:** [Hugging Face](https://huggingface.co/datasets/Mariiiiiiiia/construction-site-ppe) · [GitHub](https://github.com/Mariiiiiiiia/detection_at_the_construction_site) (metadata `lastModified: 2026-12-14`)
- **Imagery:** **8 real static-camera 1280×720 / 25 fps construction-site video clips** (`168.4 s`, `4,213` total frames, `152` sampled frames, **`47` person tracks**). Designed specifically for evaluating temporal post-processing in PPE monitoring!
- **Splits (`dev` / `test`):**
  - `dev`: `clip01`–`clip06` (`14` tracks, `119` sampled frames; **`clip06` MUST be excluded** due to unverified Dailymotion license → **5 clean dev clips, 13 tracks**).
  - `test`: `clip07_concrete_crew` (`27` tracks, `31` sampled frames, Pexels `14117669`) + `clip08_mdina_ditch` (`6` tracks, `22` sampled frames, Wikimedia Commons `CC BY-SA 3.0`, Frank Vincentz) → **2 clean test clips, 33 tracks**.
- **Provenance strength:** **Only candidate discovered with explicit clip-level URLs and license attribution for every single clip** (`SOURCES.md` + `sources.json`). 7/8 clips trace to verifiable Pexels License (6 clips) or Wikimedia Commons `CC BY-SA 3.0` (1 clip).
- **Class coverage:** Person bounding boxes + track-level attributes `helmet`, `vest`, `gloves` ∈ `{worn, not_worn, unseen}` — covers **all 5 SafeSite AI concepts semantically** (including hard cases like nighttime concrete mixing in `clip04`, dense occlusions in `clip07`, and top-down excavator CCTV in `clip08`).
- **Why `CONDITIONAL` (not `PROMISING`):**
  1. **Annotation format mismatch:** Provides **person boxes + track attributes**, not standalone YOLO boxes for `helmet`, `no_helmet`, `vest`, `no_vest`. Evaluates SafeSite AI's **end-to-end video pipeline** (ByteTrack + PPE association + temporal validation), NOT standalone `best.pt` per-class box mAP unless PPE boxes are annotated manually.
  2. **Tiny independent scene count:** Only **7 cleanly licensed camera views** (`2` in `test`, `5` in `dev`). Sequential frames within one clip are correlated; effective independent `n = 7` scenes.
  3. **Missing HF top-level license & `clip06` gap:** HF card omits a repository-level `license:` field; `clip06_delhi_scaffolding` (Dailymotion `x2uc9kx`) lacks a verifiable license; `clip08` carries `CC BY-SA 3.0` ShareAlike obligations.
  4. **Unverified dedup vs. `Construction-PPE`:** Frame-level dHash deduplication still required after authorized download.

### `C02` — `SFCHD` (`lijfrank/SFCHD-SCALE`, HUST) (**Strongest Large-Scale Real CCTV Box-Detection Candidate**)
- **Host / Paper:** [GitHub](https://github.com/lijfrank/SFCHD-SCALE) · `arXiv:2306.02098` (Huazhong University of Science and Technology; README cites 2025 article entry)
- **Imagery:** **12,373 real RGB surveillance images** captured across **40 operational scenes from two authentic chemical plants**, with **50,559** manual annotations (`4:1` train/test split; `10,336` test instances).
- **Exact reported class distribution (README table):**
  - `Person`: `13,528` train / **`3,482` test** (`17,010` total)
  - `Safety Helmet`: `11,378` train / **`2,920` test** (`14,298` total)
  - `Safety Clothing`: `11,781` train / **`3,032` test** (`14,813` total)
  - `Other Clothing`: `626` train / **`154` test** (`780` total)
  - `Head`: `961` train / **`239` test** (`1,200` total)
  - `Blurred Clothing`: `1,053` train / **`271` test** (`1,324` total)
  - `Blurred Head`: `896` train / **`238` test** (`1,134` total)
- **Why `CONDITIONAL`:**
  1. **NO LICENSE file or SPDX tag** anywhere on GitHub (`repo.license = null`, `/license` → `HTTP 404`) or in README.
  2. **Semantic class mismatch:** `Safety Clothing` denotes chemical-plant protective uniforms/workwear (not guaranteed reflective construction vests); `Other Clothing` (`154` test) is civilian clothing (`no_vest` proxy); `Head` (`239` test) is exposed head (`no_helmet` proxy). Cannot assume 1:1 equivalence with construction PPE without visual inspection.
  3. **Domain shift:** Chemical plants, not construction sites (though authentic industrial fixed CCTV!).
  4. **Unverified split integrity & privacy:** No confirmation that the `4:1` split separates all `40` camera scenes across train/test (high same-camera leakage risk if split randomly), and no consent/anonymization statement for identifiable workers.
  5. **Access / integrity:** External Google Drive / Baidu Netdisk links without published SHA-256 checksums.

### `C03` — `SH17` (`10.5281/zenodo.12659325` / `ahmadmughees/sh17dataset`) (**Largest Image-Level Traceable Photo Corpus**)
- **Host / Paper:** [Zenodo `12659325`](https://zenodo.org/records/12659325) · [GitHub](https://github.com/ahmadmughees/sh17dataset) · *JSSR* 2024 (`10.1016/j.jnlssr.2024.09.002`)
- **Imagery:** **8,099** high-res (`1920×1002`–`8192×5462`) manufacturing/industrial photos (`75,994` boxes), **100% traceable to original Pexels URLs** via `data/list_of_all_urls.csv` (`544 KB`).
- **Why `CONDITIONAL`:**
  1. **Missing explicit `no_helmet` and `no_vest` classes** (`17` classes: `person`, `helmet`, `safety-vest`, `head`, `ear`, `face`, `gloves`, `shoes`, etc.). Evaluating `no_helmet`/`no_vest` requires manual verification/relabeling of negative boxes.
  2. **License conflict & NC restriction:** Zenodo API reports **`cc-by-nc-4.0`**, while GitHub README references **`CC BY-NC-SA 4.0`**, plus underlying **Pexels License** terms.
  3. **Distribution issue:** Zenodo API returned `files: []` (requires Kaggle account or re-fetching via `download_from_pexels.py`, where deleted Pexels URLs may cause drift).
  4. **Style gap:** Curated Pexels stock-style photography rather than fixed CCTV footage.

---

## 3. Summary of Key `REJECTED` Candidates (`C04`–`C22`)

- **Roboflow-scraped / unverified web pools (`C05`, `C06`, `C07`, `C08`, `C09`, `C22`):**
  - **`LibreYOLO/construction-safety-gsnvb` (`C06`, RF100):** Directly verified via HF tree metadata (`ppe_0024_jpg`, `ppe_0090_jpg`, etc.) to share the **exact same `ppe_*` Roboflow source lineage** as Phase 8.2.1's rejected `VincentGOURBIN/ppe-detection`.
  - **`HB1204/PPE_Detection` (`C07`):** **3× offline shear-augmented** (`±16°` H / `±34°` V), `576×576` stretch resize, `"Provided by a Roboflow user"` with zero provenance.
  - **`keremberke/construction-safety-object-detection` (`C05`) & `snehilsanyal` (`C08`):** Share Roboflow `construction-site-safety` lineage (2 YouTube videos + 7 cloned Roboflow projects); unverified upstream rights.
  - **`khadijah00/ppe-benchmark-eval` (`C09`):** VQA classification only (no bounding boxes!), `96` mostly studio/indoor images. Notably, its author independently confirmed **`~40%` contamination in raw Roboflow `no-hardhat + vest` buckets** — corroborating our Phase 8.2.1 finding!
- **Missing required classes (`C04`, `C12`–`C19`):**
  - `Mendeley 10.17632/zkzghjvpn2.7` (`C04`, *Data in Brief* 2025): Missing `Person`; aggregates GitHub/Kaggle/Roboflow; Mendeley API v2 returns `license: None`.
  - `Pictor-v3` (`C12`): No explicit `no_helmet`/`no_vest` box classes; `CC BY-NC-ND 4.0` noted downstream; no GitHub LICENSE; `698` web-mined images.
  - `SODA` (`C13`), `CHV` (`C14`), `SHEL5K` (`C15`), `Safety Helmet & Reflective Jacket` (`C16`), `aidresden` (`C17`, BMAS/BAuA `CC BY-SA 4.0` — `person` only!), `min0619` (`C18`), `51ddhesh` (`C19`).
- **Synthetic (`C10`, `C11`):**
  - `Simuletic` (`C10`): 100% synthetic CCTV, `CC BY-NC 4.0` — usable only as a *separate, labeled synthetic stress test*, never real-world validation.
  - `athkot/construction-ppe-synthetic-10k` (`C11`): 100% AI-generated (Flux + SAM3 + VLM critic), missing `no_helmet`/`no_vest`.
- **Direct training-set leakage (`C20`, `C21`):**
  - `AlpaZZ/ppe-unified-v2` (`C20`) explicitly merges `Ultralytics Construction-PPE` (`C21`, `best.pt`'s training set!) and misses `Person`.

---

## 4. Notable Non-Benchmark Building Blocks

Two `REJECTED` (for 5-class PPE) entries remain genuinely valuable for narrow secondary checks *if* separately authorized:
- **`aidresden/person_detection_construction_sites` (`C17`, Zenodo `13987179`, `CC BY-SA 4.0`):** Government-funded (BMAS/BAuA) real construction-site `person` detection benchmark (`6.96 GB`). Cannot evaluate PPE, only `Person` recall.
- **`Simuletic/cctv-ppe-compliance-detection-dataset` (`C10`, `CC BY-NC 4.0`):** Optional **separate synthetic** stress test for `hardhat_wrong`, `vest_wrong`, night IR, and compliant false-alarm scenes — strictly non-commercial and never blended into real-world metrics.

---

## 5. Final Recommendation & Missing Evidence Gate

### Strongest Candidate: **`Mariiiiiiiia/construction-site-ppe` (`C01`, excluding `clip06`)**
- **Why it wins:** It is the **only** audited dataset with **authentic construction-site camera video**, **semantic coverage of all 5 target classes** (`Person`, `helmet`, `no_helmet`, `vest`, `no_vest`), **explicit clip-level source URLs and verifiable licenses on 7/8 clips** (6 Pexels + 1 Wikimedia `CC BY-SA 3.0`), and **built-in multi-frame tracking evaluation** matching SafeSite AI's actual CCTV + ByteTrack + temporal PPE pipeline.
- **Exact missing evidence before any download/evaluation:**
  1. Explicit authorization to download **only the 7 cleared clips + XML annotations** (`clip01`–`clip05`, `clip07`, `clip08`), **explicitly excluding `clip06_delhi_scaffolding`** (unverified Dailymotion license).
  2. Confirmation of **academic vs. commercial use** (governs Pexels endorsement/negative-portrayal clauses and `CC BY-SA 3.0` ShareAlike obligations on `clip08`).
  3. Agreement on evaluation scope: **end-to-end video pipeline metrics** (per-track compliance/violation accuracy, latency, tracking stability) directly from CVAT XML, **OR** adding manual PPE bounding boxes on sampled keyframes if standalone `best.pt` box mAP is required.
  4. **Post-download check:** Frame extraction + SHA-256 / dHash check against `reference_train/extracted/construction-ppe/` (`1,000` images) to verify zero overlap.
- **Parallel Gold-Standard Option (for statistical 5-class box mAP):** Because `C01` has only **7 unique camera scenes**, a statistically robust 5-class object-detection benchmark still requires either **(a)** obtaining written license + scene-split + visual-semantics verification for **`SFCHD` (`C02`)** from its HUST authors, OR **(b)** collecting **consented, site-specific raw construction-site photos/videos** (target ≥ 150–250 frames across ≥ 10 cameras with balanced `no_helmet` and `no_vest` instances), OR **(c)** manually relabeling a balanced Pexels-traced subset of **`SH17` (`C03`)** (academic/NC only).

**STOP GATE:** No dataset has been downloaded. Awaiting explicit authorization before fetching any files.
