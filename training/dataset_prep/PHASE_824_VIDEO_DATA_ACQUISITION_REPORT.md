# SafeSite AI — Phase 8.2.4 Independent Evaluation Video Data Acquisition Strategy

**Date:** 2026-12-24  
**Mode:** Strategy & read-only metadata audit only (**zero downloads, zero inference, zero training, zero edits to `best.pt`, existing datasets, `.env`, MongoDB, or application code**).  
**Standing bans respected:** `C01` (`Mariiiiiiiia/construction-site-ppe`) **not** downloaded; Pexels footage and unlicensed CVAT XML **not** used; `clip06_delhi_scaffolding` **excluded entirely**; `VincentGOURBIN` 16-image pool **rejected and unused**.  
**Companion deliverables:**
- [PHASE_824_CANDIDATE_COMPARISON.csv](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_824_CANDIDATE_COMPARISON.csv) (**13** video/acquisition options compared)
- [PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md)

---

## 1. Executive Verdict

Across public repositories (`Zenodo`, `GitHub`, `Hugging Face`, `Wikimedia Commons`, `US Federal` portals, `Mendeley`), **no single existing public construction-site video dataset** currently provides all of the following simultaneously:
1. Genuine construction-site fixed CCTV / video,
2. Explicit, verifiable **both video AND annotation** licenses clearing ML evaluation,
3. Native labels for `Person`, `helmet` (`worn`/`not_worn`), and `vest` (`worn`/`not_worn`), and
4. Zero copyright/privacy/leakage ambiguity.

### Strongest Recommended Path: **`V01` — Consented Self-Collected Site Footage Pilot** *(optionally augmented with `V02` `clip08` directly from Wikimedia Commons under fresh local CVAT annotations)*

Collect **6–8 fixed-camera clips across ≥ 3 independent construction sites** under written site + worker consent, with safe low-risk/inactive-zone staging for `no_helmet` / `no_vest` test scenarios, and annotate fresh in a **local self-hosted CVAT** instance (person tracks + `worn`/`not_worn`/`unseen` attributes **plus** independent 5-class keyframe bounding boxes!). Full operational and privacy design is specified in [PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md).

---

## 2. Investigation of Public Construction-Site Video Alternatives

### 2.1 `XZ-YAN/CMOT-Dataset` (`V05` — *Journal of Computing in Civil Engineering*, 2024/2025)
- **URL:** `https://github.com/XZ-YAN/CMOT-Dataset` · DOI `10.1061/jccee5.cpeng-6178`
- **Scale & realism:** **100 real construction-site video sequences** (`>77,000` annotated frames, `155,000` instances; static/shaky/moving cameras; high/medium/low viewpoints; sunny, cloudy, rainy, night; `554×476`–`2560×1240`).
- **License (read-only README verified):** **`CC BY-NC 4.0`** (non-commercial scientific research only; no standalone `LICENSE` file in GitHub `/license` → `HTTP 404`).
- **Classes:** `people-helmet` & `people-no-helmet` + 1 material (`PC`) + 7 machinery classes. Test split (`40` videos) includes **5 clips containing `people-no-helmet`** (`0003`, `0014`, `0016`, `0053`, `0067`) and ~15 clips with `people-helmet` (train/val include additional `people-no-helmet`: `0004`, `0011`, `0013`, `0039`, `0077`).
- **Gaps blocking full 5-class evaluation:**
  - **Missing `vest` and `no_vest` completely.**
  - **Non-commercial restriction (`CC BY-NC 4.0`)** + no worker-consent/ethics statement verified in README.
  - Hosted on **`alipan.com`** (Aliyun Drive — may require login/regional access).
  - Unverified camera/site grouping across train/val/test.
- **Role:** Useful *only* as an optional **non-commercial helmet + ByteTrack sub-benchmark** if Alipan access and site independence are verified and NC terms match project scope.

### 2.2 Open-Licensed Real Construction Video Repositories *Without* PPE Labels
These datasets have **explicit, verified open licenses** and genuine construction-site video, making them legally clean **source video pools** if you are willing to create fresh local CVAT PPE annotations:

| Candidate | Verified License | Scale | Existing Labels | Practical Caveat |
|---|---|---|---|---|
| **`SARD`** (`10.5281/zenodo.19926448`, `V06`) | **`CC BY 4.0`** | `CoreSet.zip` `8.25 GB` (`748` clips) + `ComplementarySet.zip` `35.00 GB` (`9` clips, `67,098` frames, `1,018,232` person boxes) | Person boxes + activity/HOI (**no helmet/vest**) | Huge (`43.25 GB`); description notes `"publicly releasable video files or source metadata"` — verify contents before download. |
| **`Matching Construction Workers across Views`** (`10.5281/zenodo.839674`, `V07`) | **`CC BY 4.0`** | `12` files (multi-camera real sites) | 2D/3D worker trajectories (**no PPE**) | Great for ByteTrack/occlusion tracking; must add fresh PPE labels. |
| **`3D Resource Tracking Trajectories`** (`10.5281/zenodo.45114`, `V08`) | **`CC0`** | `3` files | Jobsite tracking trajectories (**no PPE**) | Older dataset; verify raw video presence & resolution. |
| **`aidresden` Construction Sites** (`zenodo 13987179`, `V09`) | **`CC BY-SA 4.0`** | `6.96 GB` zip + `video_scene_descriptions.xlsx` (BMAS/BAuA funded) | `person` only (**no PPE**) | High legal integrity; useful for `Person` recall / fresh PPE labeling on selected scenes. |
| **US Federal PD (`DVIDS` / `USACE` / `FHWA` / `OSHA` / `NASA`, `V04`)** | **US Public Domain** *(verify per clip!)* | Thousands of HD/4K b-roll clips | None (fresh CVAT needed) | Mostly **compliant PPE** (hard to get `no_helmet`/`no_vest` without safe staging); watch out for contractor-copyrighted clips & moving b-roll cameras! |

### 2.3 Held / Blocked References (`V10`–`V13`)
- **`C01` (`Mariiiiiiiia/construction-site-ppe`, `V10`):** Blocked by missing annotation/repo license + Pexels ML/eval clause. **Do not download.**
- **`SFCHD` (`V11`):** Fixed CCTV **stills** (not video), **no `LICENSE` file**, chemical-plant uniforms ≠ reflective vests.
- **`Simuletic` (`V12`):** 100% synthetic CCTV stills (`CC BY-NC 4.0`) — optional *separate* synthetic stress test only, never real-world validation.
- **`clip06_delhi_scaffolding` (`V13`):** Unverified Dailymotion archival video — **excluded permanently**.

---

## 3. Can `clip08_mdina_ditch` Be Used Independently?

**YES — the raw source video *itself* is legally cleared for independent use, WITHOUT touching `Mariiiiiiiia` or its unlicensed CVAT XML!**

- **Authoritative Wikimedia Commons verification (Phase 8.2.3 API query):**
  - File: `File:Malta_-_Mdina_-_Lorenzo_Calleja_ditch_-_Il-Foss_tal-Imdina_(construction)_01_(1)_ies.webm` (`1920×1080`, `73.26 MB`, uploaded `2014-12-11` by `Ies`, filmed 2013 in Mdina, Malta).
  - Author: **`Frank Vincentz`** (`Own work`).
  - License: **`CC BY-SA 3.0`** + `GFDL (self made)` — **both academic and commercial evaluation permitted** with attribution (and ShareAlike if redistributing adapted video/frames derived from it).
- **How to annotate cleanly:** Download directly from **Wikimedia Commons** (when approved) and create **100% fresh annotations** in a local self-hosted CVAT instance (person tracks + `helmet`/`vest` attributes + keyframe 5-class PPE boxes). Do **not** download or copy `Mariiiiiiiia`'s `annotations/clip08_mdina_ditch.xml` (no license + owner PII).
- **Additional Wikimedia Commons clips found via read-only API (`V03`):**
  - Three more `Frank Vincentz` `CC BY-SA 3.0` Mdina clips (`Gate+bridge 01 (0)`, `01 (0)`, `02 (1)`) — **CRITICAL:** all 4 Mdina clips belong to **one single construction site (`n = 1` site!)** and cannot be split across train/test or counted as 4 independent sites.
  - One concrete-pump clip: `File:Mercedes-Benz_5051_-_Schwing_S52SX-_Avesco_-_Cand-Landi-07d.webm` (`1920×1080`, `6.74 MB`, `CC BY-SA 4.0`).
- **Bottom line:** `clip08` is a clean **`1`-scene smoke-test clip**, **not** an evaluation benchmark on its own.

---

## 4. Minimum Dataset Size & Scene Diversity: Pilot vs. Statistically Strong Benchmark

Statistical precision calculated using exact **95% Wilson confidence intervals** (assuming *independent* events — correlated frames from the same worker/camera provide **far less** effective sample size than raw frame count!):

| Dimension | Pilot Evaluation *(Smoke Test / Pipeline Sanity)* | Statistically Strong Benchmark *(Deployment / Paper Grade)* |
|---|---|---|
| **Independent sites** | **≥ 3** sites | **≥ 8–12** independent sites |
| **Distinct fixed cameras / scenes** | **6–8** clips (`20–45 s` each; ~`3–6 min` total) | **25–40** clips (`30–90 s` each; ~`20–45 min` total) |
| **Unique person tracks** | **≥ 25–30** tracks | **≥ 150–250** tracks |
| **Independent instances per binary state** (`helmet worn`, `helmet not_worn`, `vest worn`, `vest not_worn`) | **≥ 50** worker-track segments per state | **≥ 300–400** worker-track segments per state |
| **`unseen` / occluded test cases** | **≥ 20–30** track segments | **≥ 100+** track segments |
| **Expected 95% Wilson CI width** *(at observed `p = 80%–85%`)* | `n=20, p=0.80` → `[58.4%, 91.9%]` (**33.5 pp**)<br>`n=50, p=0.80` → `[67.0%, 88.8%]` (**21.8 pp**) | `n=200, p=0.85` → `[79.4%, 89.3%]` (**9.9 pp**)<br>`n=400, p=0.85` → `[81.2%, 88.2%]` (**7.0 pp**) |
| **Environmental coverage** | Daylight + overcast/dim; 2 camera heights; ≥ 1 occlusion scene | Daylight, backlit, overcast, dusk/night floodlights, rain/dust; tower/pole high-angle + eye-level; near (`>200 px`) & far (`60–120 px`); dense scaffolding occlusion |
| **Hard negatives included** | ≥ 5 examples (cap/beanie, plain orange/yellow shirt w/o reflective strips) | ≥ 40+ examples (caps, beanies, hoodies, orange/lime shirts w/o strips, harnesses, helmets carried in hand, vests open/unfastened) |
| **What claims it supports** | Detects gross failures (`<60%` recall, broken ByteTrack, `ppe_validator` absence-fallback FP floods, latency bottlenecks). **Indicative only.** | Credible precision/recall comparisons, threshold calibration, model-upgrade A/B testing, academic publication & readiness gating. |

---

## 5. Strongest Recommended Path & Required Evidence Before Execution

### Recommended Path: **`V01` Consented Self-Collected Site Footage Pilot** *(+ optional `V02` `clip08` direct from Wikimedia Commons as 1 public `CC BY-SA 3.0` sanity-check scene)*

- **Why this single path wins decisively:**
  1. **Zero legal ambiguity:** Signed site + worker consent gives unambiguous rights for local ML evaluation, PPE annotation, safe internal failure analysis, and reproducible versioning.
  2. **100% independence:** Guaranteed zero overlap with `Construction-PPE` (`best.pt`'s training data) or scraped Roboflow pools.
  3. **True SafeSite AI domain fidelity:** Actual mounted CCTV/tripod geometry, compression artifacts, lighting, PPE color standards, and full coverage of all five classes (`Person`, `helmet`, `no_helmet`, `vest`, `no_vest`) — safely staged in low-risk/inactive zones.
  4. **Dual annotation value:** Supports **both** CVAT track-level temporal/ByteTrack metrics **and** true 5-class YOLO bounding-box mAP on sampled keyframes!

### Exact Evidence Still Required Before Any Download or Data Collection
1. **Explicit approval** to initiate the `V01` pilot collection protocol (and/or separate approval to download **only `clip08`** directly from Wikimedia Commons).
2. **Signed authorization & consent forms:** Written construction-site owner/manager permission + individual worker informed consent (templates outlined in [PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_824_CONSENTED_FOOTAGE_COLLECTION_PROTOCOL.md)), plus institutional ethics/IRB sign-off if applicable for academic publication.
3. **Safety sign-off from site supervisor:** Confirmation that any `no_helmet`/`no_vest` recording occurs **exclusively** in a barricaded, inactive, zero-overhead-hazard staging zone — never during live hazardous work.
4. **Local annotation environment confirmation:** Self-hosted CVAT (or offline Label Studio / local tool) so consented footage is **never** uploaded to third-party cloud annotators or external AI APIs.
5. **Project scope confirmation** (academic-only vs. future commercial product, which also determines whether `CC BY-NC 4.0` options like `CMOT` `V05` or `AGPL-3.0` `best.pt` require legal review).

**STOP GATE:** Zero files downloaded; zero videos collected; zero inference or training run. Awaiting your approval before taking any action.
