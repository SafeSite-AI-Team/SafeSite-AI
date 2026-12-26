# SafeSite AI — Phase 8.2.2 Provenance and License Audit

**Date:** 2026-12-24  
**Scope:** Independent legal, provenance, leakage, and redistribution audit of **22** public/reference PPE datasets inspected read-only via official APIs, repository READMEs, `data.yaml`, file trees, and peer-reviewed metadata (**zero dataset files downloaded**).  
**Important disclaimer:** This is a technical provenance and license-risk review, **not formal legal advice**. Where upstream photo rights or written consent cannot be verified from primary documentation, items are marked **UNVERIFIED**.

---

## 1. Guiding Principle: Platform Tags ≠ Upstream Rights

As demonstrated during Phase 8.2.1 (`VincentGOURBIN/ppe-detection`, tagged `CC BY 4.0` yet containing **102 / 265** watermarked commercial stock, news, and meme images), a dataset card's `CC BY 4.0` or `MIT` tag only reflects what the uploader *clicked*. Real provenance verification requires:
1. Original source URLs pointing to **first-party capture**, **permissive stock repositories** (e.g., Pexels), **public-domain/CC-licensed hosts** (e.g., Wikimedia Commons), or **funded institutional data releases** (e.g., BMAS/BAuA).
2. Explicit license text covering **both** the annotations **and** the underlying media.
3. Consent/privacy/anonymization posture when identifiable workers appear.
4. Verification that `valid`/`test` splits are unaugmented and separated by **camera/site/video**, not randomly shuffled frames.

---

## 2. Primary-Source Metadata Checks Performed

| Dataset | Endpoints Inspected (Read-Only Text/JSON Only) | HTTP Result | License File / Primary Statement |
|---|---|---|---|
| `C01` `Mariiiiiiiia/construction-site-ppe` | HF API, `README.md`, `SOURCES.md`, `sources.json`, `index/{dev,test}.csv`, GitHub repo/README | `200 OK` | No HF card license; **per-clip URLs + licenses in `SOURCES.md`** (`6` Pexels, `1` `CC BY-SA 3.0`, `1` Dailymotion unverified) |
| `C02` `SFCHD` (`lijfrank/SFCHD-SCALE`) | GitHub repo, `README.md`, `/license`, recursive git tree (`main`) | `200 OK` (`404` on `/license`) | **`license: null`** — NO LICENSE file in repo or README (`arXiv` API SSL cert error locally; verified title/authors/split via `search_web` + repo README) |
| `C03` `SH17` (`10.5281/zenodo.12659325`) | Zenodo API `12659325`, GitHub repo, `master/README.md`, `sh17.yaml`, `download_from_pexels.py`, tree | `200 OK` (`files: []` on Zenodo) | **Conflict:** Zenodo says `cc-by-nc-4.0`; GitHub README says `CC BY-NC-SA 4.0` + Pexels terms; `data/list_of_all_urls.csv` (`544 KB`) traces all images to Pexels |
| `C04` Mendeley `zkzghjvpn2.7` | Mendeley public API v2 (`zkzghjvpn2`) | `200 OK` | **API returns `license: null`** (external summaries cite `CC BY 4.0` for *Data in Brief* 2025 `10.1016/j.dib.2025.111988`) |
| `C05` `keremberke/construction-safety-object-detection` | HF API, `README.md` | `200 OK` | `CC BY 4.0` tag; links to Roboflow `construction-site-safety/dataset/1` (prior audit verified 2 YouTube URLs + 7 cloned Roboflow projects) |
| `C06` `LibreYOLO`/`Francesco` `gsnvb` (RF100) | HF API, `README.md`, `data.yaml`, `valid/images` & `test/images` trees | `200 OK` | `CC BY 4.0` tag; filenames `ppe_0024_jpg`, `ppe_0090_jpg` match rejected `VincentGOURBIN` pool |
| `C07` `HB1204/PPE_Detection` | HF API, `data.yaml`, `README.dataset.txt`, `README.roboflow.txt`, `valid/test` trees | `200 OK` | `CC BY 4.0` tag; `"Provided by a Roboflow user"`; **3× shear augmentation**, `576×576` stretch |
| `C09` `khadijah00/ppe-benchmark-eval` | HF API, `README.md`, tree | `200 OK` | `CC BY 4.0` tag; cites Roboflow `karabuk-university-kb29f/ppe-oevsc` |
| `C10` `Simuletic` | HF API, `README.md` | `200 OK` | `CC BY-NC 4.0` (100% synthetic by Simuletic) |
| `C11` `athkot/construction-ppe-synthetic-10k` | HF `README.md` | `200 OK` | `CC BY 4.0` (100% AI-generated, Flux + SAM3 + VLM critic) |
| `C12` `ciber-lab/pictor-ppe` (`Pictor-v3`) | GitHub repo, `README.md`, `/license` | `200 OK` (`404` on `/license`) | No LICENSE file; downstream cites `CC BY-NC-ND 4.0`; `774` crowd-sourced + `698` web-mined |
| `C14` `ZijianWang-ZW/PPE_detection` (`CHV`) | GitHub repo, `master/README.md`, `/license` | `200 OK` (`404` on `/license`) | No LICENSE file; README says `"open for free use"`; `1,330` selected from `10,000` web/open images |
| `C15` `SHEL5K` (`9rcv8mm682.4`) | Mendeley public API v2 | `200 OK` (truncated) | Based on Kaggle Hard Hat Detection (web-mined) |
| `C17` `aidresden` (`zenodo 13987179`) | Zenodo API `13987179`, GitHub `README.md` | `200 OK` | **`CC BY-SA 4.0`**; funded by BMAS / BAuA (Germany) |
| `C18` `min0619/ppe-dataset`, `C19` `51ddhesh` | HF `README.md` | `200 OK` | `MIT` / `CC BY 4.0` tags with **zero source URLs** |
| `C23` `IswaryaS/Aerial-PPE-Construction-Safety` | HF `README.md` | `401 Unauthorized` | Gated; inaccessible without auth (not bypassed) |

---

## 3. Detailed Rights & Provenance Analysis of Top Candidates

### `C01` — `Mariiiiiiiia/construction-site-ppe`

| Clip ID | Split | Source URL | Declared Upstream License | Audit Status | Notes |
|---|---|---|---|---|---|
| `clip01_brickwork_no_ppe` | `dev` | `pexels.com/video/11355903/` | Pexels License | **Verifiable** | 16.0 s, 2 workers, no helmet/vest |
| `clip02_rebar_elevated` | `dev` | `pexels.com/video/12098511/` | Pexels License | **Verifiable** | 14.7 s, 5 workers, helmets + vests |
| `clip03_roof_crane_view` | `dev` | `pexels.com/video/13261762/` | Pexels License | **Verifiable** | 14.8 s, 3 workers, high-angle framing |
| `clip04_night_concrete` | `dev` | `pexels.com/video/14990727/` | Pexels License | **Verifiable** | 18.0 s (trimmed 0–18 s), night, no PPE |
| `clip05_scaffolding_no_ppe` | `dev` | `pexels.com/video/3078521/` | Pexels License | **Verifiable** | 15.6 s, daylight scaffolding, no PPE |
| `clip06_delhi_scaffolding` | `dev` | `dailymotion.com/video/x2uc9kx` | `"Archival Footage"` | **BLOCKED / EXCLUDE** | Unverified uploader rights; **exclude** from cleared pool |
| `clip07_concrete_crew` | `test` | `pexels.com/video/14117669/` | Pexels License | **Verifiable** | 30.0 s, 11–13 crew (mixed PPE, dense occlusions) |
| `clip08_mdina_ditch` | `test` | `commons.wikimedia.org/...Malta_-_Mdina...` | `CC BY-SA 3.0` (Frank Vincentz) | **Verifiable w/ ShareAlike** | 21.3 s, static top-down CCTV; requires attribution + ShareAlike on adapted redistribution |

- **Pexels License constraints (verify before public/commercial use):** Free to use and modify for research and commercial projects, attribution optional (good practice). **Must NOT:** portray identifiable people in a bad or offensive light (important when displaying `"VIOLATION"` overlays in public demos!), imply endorsement, resell unaltered clips as stock, or redistribute raw copies on stock platforms.
- **Note on annotation rights:** The HF repository has **no top-level `license:` tag**; before redistributing CVAT XML annotations or derived `.npz` files, verify the license file inside `Mariiiiiiiia/detection_at_the_construction_site` or contact the author.
- **Leakage risk:** Sequential frames inside a clip are strongly correlated. Evaluation must aggregate metrics **per track / per clip** and never split frames of the same clip across train/test.

### `C02` — `SFCHD` (`lijfrank/SFCHD-SCALE`)
- **Upstream origin:** First-party industrial surveillance cameras from **two real chemical plants** (40 operational scenes). Far cleaner provenance than scraped Roboflow sets, **but** no written permission/license accompanies the repo (`HTTP 404` on `/license`).
- **Privacy & redistribution:** Identifiable workers on real plant CCTV without documented consent/ethics approval or anonymization. **Do not redistribute** images or publish identifiable worker crops without checking the paper's ethics/data-availability statement or obtaining written confirmation from HUST authors.
- **Missing check:** `sfchd-scale.pdf` (`4.6 MB`) and `sfchd-scale-suppl.pdf` (`5.2 MB`) sit in the repo — **not downloaded** during this read-only metadata pass. Inspecting those PDFs for license/data-availability/split-protocol terms is the single highest-value next step *before* considering any dataset download.

### `C03` — `SH17` (`10.5281/zenodo.12659325`)
- **Upstream origin:** Scraped from **Pexels** with `data/list_of_all_urls.csv` enabling per-image audit (`8,099` URLs). Best image-level traceability among large still-image PPE sets.
- **License conflict:** Zenodo declares **`cc-by-nc-4.0`** (non-commercial), whereas GitHub README declares **`CC BY-NC-SA 4.0`** (non-commercial + ShareAlike) and also reproduces Pexels License text (note Pexels prohibits redistributing unmodified photos on stock platforms). Under **either** annotation license, **commercial use is prohibited without separate permission**.

---

## 4. Confirmed Red Flags Across Rejected Datasets

1. **Roboflow lineage clustering (avoid double-counting or reusing):**
   - `VincentGOURBIN/ppe-detection` (`C22`, rejected Phase 8.2.1) and **`LibreYOLO`/`Francesco` `construction-safety-gsnvb`** (`C06`, RF100) share **`ppe_0024_jpg` / `ppe_0090_jpg`** filenames → **same contaminated upstream web pool**.
   - `keremberke` (`C05`), `snehilsanyal` (`C08`), and Roboflow CSS v30 share the same `construction-site-safety` lineage (2 YouTube videos + 7 cloned Roboflow projects).
   - `HB1204/PPE_Detection` (`C07`) is 3× offline shear-augmented (`±16°` H / `±34°` V) with zero source URLs.
   - `khadijah00/ppe-benchmark-eval` (`C09`) independently documented **`~40%` contamination** inside Roboflow `karabuk-university` `no-hardhat + vest` images before manual cleanup.
2. **Direct training-set contamination:**
   - `AlpaZZ/ppe-unified-v2` (`C20`) explicitly merges **`Ultralytics Construction-PPE`** (`C21`, `best.pt`'s training set). Never use for evaluation!
3. **API vs. web-summary license mismatch:**
   - Mendeley `zkzghjvpn2.7` (`C04`) returns `license: null` via public API v2 despite secondary sources claiming `CC BY 4.0`. Always verify the exact primary download page and archive `LICENSE` before trusting a summary.
4. **No-derivatives & missing repo licenses:**
   - `Pictor-v3` (`C12`) lacks a GitHub `LICENSE` file and is cited downstream as `CC BY-NC-ND 4.0` (blocks derivative packaging and commercial use).
   - `CHV` (`C14`) and `SFCHD` (`C02`) both lack GitHub `LICENSE` files (`HTTP 404` on `/license`).

---

## 5. Summary of Non-Modification & Safety Compliance

- **Downloads performed:** **0** datasets, **0** archives, **0** images, **0** videos, **0** model weights. Only small read-only text/JSON metadata endpoints (`README`, `data.yaml`, API JSON, directory listings) were queried and stored in the conversation scratch directory outside the repository.
- **Unmodified assets:** `backend/storage/models/best.pt`, `training/dataset_work/`, existing training splits, `backend/.env`, MongoDB, and all backend/frontend application code remain completely untouched.
- **Rejected clean pool:** The 16-image `VincentGOURBIN` clean pool from Phase 8.2.1 was **not** used and remains banned from evaluation/training.
