# Public Construction PPE Datasets & Licensing Matrix (Phase 8.2)

> **No dataset listed below was downloaded automatically.** Review licensing, attribution obligations, upstream image rights, and privacy requirements before approving any download.

---

## 1. Dataset Comparison Matrix

| Dataset | Approx. Scale | Classes Relevant to SafeSite AI | License / Terms | Legal & Technical Caveats | Recommended Use |
|---|---|---|---|---|---|
| **Ultralytics Construction-PPE** (`construction-ppe.yaml`) | ~1,000–1,012 images (800 train / 200 val; **no test split**) | **Exact match (12 classes):** `Person`, `helmet`, `no_helmet`, `vest`, `no_vest` + gloves/boots/goggles/forklift | **CC BY 4.0** (attribution required) | Already used to train existing `best.pt` — **NEVER reuse as independent test data.** Small size; `no_helmet` (`R=0.597`) and `no_vest` (`R=0.662`) are weakest classes on `val`. | Training reference only; **excluded** from independent test. |
| **Construction Site Safety** (Roboflow Universe / Kaggle core mirror) | ~717 core images (forks vary; verify version provenance) | **Direct 5-class overlap:** `Person`, `Hardhat`, `NO-Hardhat`, `Safety Vest`, `NO-Safety Vest` (+ mask, cone, machinery, vehicle) | **CC BY 4.0** (verify exact fork license page before download) | Requires class-ID remapping to `best.pt` 12-class schema and SHA-256/dHash deduplication against Construction-PPE to ensure zero overlap. | Candidate for **external validation** (after deduplication + remapping + manual review). |
| **SH17** (`ahmadmughees/sh17dataset`, Zenodo / Kaggle) | 8,099 high-res images (75,994 boxes) | `Person`, `Helmet`, `Safety-vest`, `Head`, `Gloves`, `Shoes`, `Glasses` (17 classes; **no explicit `no_helmet`/`no_vest`**) | Base photos sourced from **Pexels** (free for research/ML under Pexels terms; check redistribution rules) | Lacks direct `no_helmet`/`no_vest` labels; requires manual re-labeling of missing-PPE states before evaluating SafeSite AI's negative classes. Strong visual diversity. | Good candidate for **diverse future training / hard-negative pool** or manually re-labeled test subset. |
| **Hard Hat Workers** (Northeastern Univ. / Roboflow Universe) | 7,000+ base images (augmented versions larger) | `Person`, `Helmet`, `Head` (exposed head ≈ `no_helmet`; **no vest/no_vest**) | **CC BY 4.0** (attribution required) | Head-protection only — **cannot evaluate `vest` / `no_vest`**. Verify whether Roboflow version is raw vs. pre-augmented (avoid splitting augmented copies across splits!). | Optional supplement for **helmet / no_helmet** recall testing only. |
| **SHWD** (`njvisionpower/Safety-Helmet-Wearing-Dataset`) | 7,581 images (9,044 helmet / 111,514 head boxes) | `hat`, `person` (head without helmet); **no vest/no_vest** | Repo under **MIT License** | Partially aggregated from **SCUT-HEAD** and web sources — **verify upstream image copyright** before commercial or redistributed use. | Academic head-only comparison only (review upstream terms first). |
| **CHV** (`ZijianWang-ZW/PPE_detection`) | ~1,330 curated images | Person, vest, 4 helmet colors (verify exact labels) | Check repo license & upstream sources (aggregates GDUT-HWD / SHWD / web images) | High risk of duplicate overlap with SHWD/web-mined sets; upstream source licenses vary. | Do **not** adopt without upstream provenance audit. |
| **Pictor-v3** (`ciber-lab/pictor-ppe`) | ~1,472+ images | Worker, hat, vest compliance | Restricted / non-commercial (**CC BY-NC-ND 4.0** noted on portions) | **No derivatives / non-commercial restrictions** conflict with modifying/re-packaging datasets or commercial deployment. | **Not recommended** without written permission. |
| **Self-Collected Consenting Site Media / CC0 & Licensed Photos** | Target 100–200+ images + 3–5 short CCTV clips (≥ 30s each) | All 5 target classes (`Person`, `helmet`, `no_helmet`, `vest`, `no_vest`) | Own rights / explicit written consent / CC0 / CC BY 4.0 | Safest legal & zero-leakage option; matches actual camera mounting height, lighting, lens distortion, and local PPE styles. | **Gold standard** for Phase 8.3 independent evaluation. |

---

## 2. Existing Model License Reminder

- **`best.pt` (Ultralytics YOLO26n):** Defaults to **AGPL-3.0** (academic/open-source use permitted with source disclosure obligations; closed-source commercial deployment requires an Ultralytics Enterprise License or switching to an Apache-2.0 detector behind `ObjectDetector`).

---

## 3. Pre-Download Approval Checklist

Before approving **any** external dataset download:
- [ ] Confirm exact license page URL and capture a dated snapshot/note.
- [ ] Confirm redistribution / derivative / attribution rules match the project's academic vs. commercial goal.
- [ ] Confirm raw (non-augmented) split files are used — never mix augmented copies across `train`/`val`/`test`.
- [ ] Record `source_dataset`, `source_site`, `license`, and `attribution` in `manifest.csv`.
- [ ] Run `find_duplicates()` against any prior training dataset hashes to prevent contamination.
- [ ] Verify written consent before collecting/labeling any private construction-site CCTV footage.
