# SafeSite AI — Phase 8.2.1 External Dataset Visual QA Report

**Dataset screened:** `VincentGOURBIN/ppe-detection` (Roboflow Universe `vincentspace/ppe-detection-1-cniwr`, v2; `valid` + `test` subsets only — `train` was not downloaded)  
**Source directory (preserved unchanged):** `training/dataset_work/external_candidate/vincent_ppe_detection/`  
**Screening date:** 2026-12-24  
**Scope:** Complete visual inspection of all **265 / 265** images (`164` `valid`, `101` `test`, `1,704` bounding boxes), all **24** strong internal near-duplicate pairs, all **102** borderline internal duplicate pairs, and all **10** flagged cross-dataset pairs against `Construction-PPE` (`1,000` reference images).  
**Final Decision:** **`REJECTED`** (as an independent 5-class SafeSite AI evaluation benchmark)

---

## 1. Executive Summary

Every single image in the 265-image candidate set was visually reviewed on numbered contact sheets, paired with high-resolution bounding-box overlay verification on tentative clean candidates and non-crowd `no-helmet` candidates. Screening revealed pervasive commercial stock watermarks, non-construction images (including `12_Group_*` crowds and `standing_8_11_23-*` personal/meme/webcam frames), cross-split duplicate camera clusters, severe annotation defects, and unverified upstream copyright provenance.

| Outcome | Total | `valid` | `test` | Share of 265 |
|---|---:|---:|---:|---:|
| **`ELIGIBLE` (visually clean, complete labels; copyright unverified)** | **16** | 12 | 4 | **6.0%** |
| **`UNCERTAIN` (excluded from clean pool)** | **47** | 31 | 16 | **17.7%** |
| **`EXCLUDED` (hard defect / violation / non-construction / dup)** | **202** | 121 | 81 | **76.2%** |
| **Total reviewed** | **265** | **164** | **101** | **100.0%** |

> [!CAUTION]
> **Critical Legal Notice:** The publisher's `CC BY 4.0` tag in `data.yaml` does **not** clear upstream copyright for third-party photographs scraped from the web. The presence of **102** watermarked, stock, news, or promotional images (Alamy, Dreamstime, Getty Images, iStock, Shutterstock, Adobe Stock, Depositphotos, Fotosearch, Storyblocks, age fotostock, DISSOLVE, VCG, Quanjing, Paixin, Nipic, Redocn, Huitu, Cntuku, 16sucai, `© 东方IC`, `© Thomas Mundy`, AP/news outlets) demonstrates that upstream rights were not vetted. Accordingly, **all 265 images — including the 16 visually clean survivors — carry `copyright_clearance_status = UNVERIFIED_WEB_SOURCE`** in [EXTERNAL_DATASET_EXCLUSION_LOG.csv](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/EXTERNAL_DATASET_EXCLUSION_LOG.csv).

---

## 2. Visual QA Methodology & Artifacts

All contact sheets were generated strictly read-only into gitignored `training/dataset_work/qa_sheets/` via [build_qa_sheets.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/build_qa_sheets.py) and [apply_phase821_screening.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/apply_phase821_screening.py):

1. **Full 265-image visual scan:** `all_images/sheet_01.jpg`–`sheet_17.jpg` (`4×4` tiles, `380×380`, numbered `#001`–`#265`, indexed in `qa_sheets/qa_index.json`).
2. **Duplicate pair review:**
   - `strong_pairs/s_pairs_01.jpg`–`s_pairs_02.jpg` — all **24** strong internal near-duplicate pairs (`S001`–`S024`).
   - `borderline_pairs/b_pairs_01.jpg`–`b_pairs_09.jpg` — all **102** borderline internal duplicate pairs (`B001`–`B102`).
   - `cross_pairs/x_pairs_01.jpg` — all **10** flagged cross-dataset pairs (`X001`–`X010`) against `reference_train/extracted/construction-ppe/`.
3. **High-resolution bounding-box verification:**
   - `zoom_candidates/zoom_01.jpg`–`zoom_10.jpg` — 60 tentative survivors with color-coded GT overlays (caught tiny `www.vcg.com` watermark on `#221` and numerous missing/mislabeled boxes).
   - `verify_clean/verify_01.jpg`–`verify_03.jpg` — all 24 final candidate survivors plus all 7 non-crowd/non-`standing_8_11_23` `no-helmet` images (`#171`, `#183`, `#187`, `#196`, `#198`, `#204`, `#238`).
4. **Generated review sheets for deferred manual inspection:**
   - `excluded_sheets/excluded_sheet_01.jpg`–`excluded_sheet_13.jpg` (**202** excluded images).
   - `uncertain_sheets/uncertain_sheet_01.jpg`–`uncertain_sheet_03.jpg` (**47** uncertain images).

---

## 3. Primary Exclusion & Uncertainty Breakdown

Each non-eligible image receives one **primary** reason (mutually exclusive, summing to `249`) plus optional secondary tags recorded in `all_reasons`.

| Decision | Primary Reason | Count | Key Examples Observed |
|---|---|---:|---|
| `EXCLUDED` | `WATERMARK_STOCK` | **101** | Alamy (`#021, #126, #139, #211`), Dreamstime (`#029, #032, #045, #109, #115, #170, #174, #175, #181, #240, #255`), Getty (`#092, #152, #257`), Shutterstock (`#140, #264, #265`), iStock (`#101, #253`), Adobe Stock (`#151`, also `OVEREXPOSED`, `brightness_mean=236.95`), Depositphotos (`#213, #254`), Fotosearch (`#209, #210`), Storyblocks (`#065, #203`), age fotostock (`#234`), DISSOLVE (`#098`), VCG (`#116, #127, #191, #221, #222`), Quanjing (`#082, #192`), Paixin (`#122, #123, #227`), Huitu/Redocn/Nipic/Cntuku/16sucai, news portals (`people.cn`, `cnwest.com`, `csxnews.com`, `iqilu.com`, `jiaodong.net`, `FOCUS.CN`, `星辰在线`, `北方晨报`, `正北方网`, `© 东方IC`, `QIANLONG`, `BOAO FORUM`), `@kevinbparry` meme frames, promo banners (`#050, #187, #231, #261`), Instagram screenshot (`#055`), `© Thomas Mundy` (`#057`). |
| `EXCLUDED` | `LABEL_DEFECT` | **38** | Missing `P`/`H`/`V`/`NV` boxes (`#005, #008, #034, #046, #047, #054, #068, #070, #071, #075–#077, #079, #087, #094, #096, #100, #103, #105, #108, #110, #128, #129, #132, #134, #135, #176, #196, #214, #219, #225, #226, #236, #237`); severe mislabels where plain orange shirts are labeled `V` (`#048`), hi-vis vest under denim jacket is labeled `NV` (`#051`), or **bright orange reflective vests with silver stripes are labeled `NV`** (`#204, #238`). |
| `EXCLUDED` | `NON_CONSTRUCTION` | **30** | `12_Group_*` beach, pop band, library, family portrait, office, military (`#001–#004, #165, #166`); `standing_8_11_23-*` bedroom webcams, street fashion, fitness, motorcycles, dog park (`#138, #142–#147, #153–#155, #158, #249–#252`); classroom (`#006`), recycling warehouse (`#026`), port/ship (`#027, #074`), mine tourists (`#031`), film crew (`#114`), sleeping on steps (`#119`), ticket-kiosk cleaner (`#124`), football meme (`#245`). |
| `EXCLUDED` | `PRESS_EDITORIAL` | **15** | Groundbreaking ceremonies (`#022, #023`), dignitaries/royals/suits touring sites (`#097, #193, #194, #242`), AP frame (`#038`), credited lunch photo (`#036` `Photo by Stanley Li`), posed PR groups (`#009, #010, #053, #197`), stage banner (`#167`), excavator bucket publicity pose (`#180`), corporate headshot (`#220` `MULTIPLEX / 300 George Street`). |
| `EXCLUDED` | `STUDIO_CUTOUT` | **12** | Child toy costumes (`#020, #035, #186`), avatar/cartoon cutouts (`#025, #043`), white-background studio portraits (`#061, #141, #148–#150, #258`), transparent checkerboard PNG (`#256`). |
| `EXCLUDED` | `DUPLICATE_CLUSTER` | **6** | Redundant frames from `C01` rooftop camera (`#072, #088, #190, #198` — `#198` also bears timestamp overlay `2018/05/16 16:45:16`) and `C03` PTZ pier camera (`#244, #246`). |
| `UNCERTAIN` | `AMBIGUOUS_COPYRIGHT_OR_PROVENANCE` | **44** | Posed commercial/stock/editorial appearance without visible watermark, or ambiguous site context (e.g., `#030` `uvex` promo, `#067` window washer, `#173` `WIMCO/JE` close-up, `#182`/`#218` oil/gas rig, `#183` break-time outdoor scene with drink bottle and `no-helmet` box). |
| `UNCERTAIN` | `AMBIGUOUS_PPE_LABEL` | **2** | `#016` (orange full-body safety harness over dark shirt labeled `V`); `#083` (orange welding jacket without reflective strips labeled `V`). |
| `UNCERTAIN` | `UNLABELED_BACKGROUND_BYSTANDER` | **1** | `#136` (seated civilian bystander visible on bench behind detour barrier without annotation). |

**Total secondary-inclusive tag mentions** across the `249` non-eligible rows (images may carry multiple tags in `all_reasons`): `WATERMARK_STOCK`: **102**, `NON_CONSTRUCTION`: **66**, `AMBIGUOUS_COPYRIGHT_OR_PROVENANCE`: **44**, `LABEL_DEFECT`: **42**, `PRESS_EDITORIAL`: **31**, `DUPLICATE_CLUSTER`: **30**, `STUDIO_CUTOUT`: **18**, `AMBIGUOUS_PPE_LABEL`: **2**, `UNLABELED_BACKGROUND_BYSTANDER`: **1**, `OVEREXPOSED`: **1**.

---

## 4. Duplicate & Cross-Split Leakage Audit

### 4.1 Cross-dataset pairs (`X001`–`X010` vs. `Construction-PPE`)
- Flagged by dHash: **1** strong + **9** borderline = **10** pairs.
- Visual review result: **10 / 10 false-positive dHash collisions** (`0` true cross-dataset duplicates confirmed against the `1,000` recovered `Construction-PPE` images).

### 4.2 Strong internal near-duplicate pairs (`24` total: `11` cross-split, `13` same-split)
- **8 true duplicate / same-camera clusters** spanning **30 images** were identified — **6 of 8 clusters span `valid` and `test`**, confirming source-split leakage:

| Cluster ID | Spans `valid` & `test`? | Member `qa_id`s | Visual Basis & Disposition |
|---|---:|---|---|
| `C01_rooftop_cam_2018` | Yes | `071, 072, 088, 190, 198` | Same 2018/04/12–05/16 rooftop CCTV camera (`S006`); all `EXCLUDED` (dup + defect/timestamp). |
| `C02_paixin_dup` | Yes | `122, 227` | Exact `Paixin.com` duplicate (`S007`); both `EXCLUDED`. |
| `C03_ptz_pier_20180604` | Yes | `128, 244, 246` | Same `2018-06-04` PTZ pier camera (`S008, S009, S022`); all `EXCLUDED`. |
| `C04_bedroom_webcam` | No (`valid`) | `142, 143` | Duplicate bedroom webcam frame (`S011`); both `EXCLUDED`. |
| `C05_street_fashion` | Yes | `145, 250` | Duplicate street-fashion portrait (`S012`); both `EXCLUDED`. |
| `C06_getty_dup` | Yes | `152, 257` | Duplicate Getty Images photo (`S016`); both `EXCLUDED`. |
| `C07_kevinbparry_video` | Yes | `156, 157, 159–164, 259, 260, 262, 263` | `@kevinbparry` meme/treadmill video sequence (`S017–S020, S023, B089–B095, B102`); all `EXCLUDED`. |
| `C08_shutterstock_dup` | No (`test`) | `264, 265` | Exact Shutterstock `1101555863` duplicate (`S024`); both `EXCLUDED`. |

- Remaining strong pairs (`S001–S005, S010, S013–S015, S021`) were white-background studio cutout dHash collisions (member images independently excluded).
- Strong pairs touching `ELIGIBLE`: **0 / 24** (`0` linking two `ELIGIBLE` images).

### 4.3 Borderline internal duplicate pairs (`102` total: `58` cross-split, `44` same-split)
- All **102 / 102** pairs were reviewed (`b_pairs_01.jpg`–`b_pairs_09.jpg`). They consist of false-positive dHash collisions (shared bright/white letterbox backgrounds or silhouettes) plus additional `@kevinbparry` video pairs (`C07`, already excluded).
- Borderline pairs linking two `ELIGIBLE` images: **0 / 102**.
- Borderline pairs touching one `ELIGIBLE` image: **3 / 102** — `#045 ↔ #243` (`d=10`, cross-split), `#059 ↔ #082` (`d=10`, same-split), `#094 ↔ #243` (`d=9`, cross-split). All three partners (`#045` Dreamstime, `#082` Quanjing, `#094` defect) are visually distinct images and excluded.

---

## 5. Integrity & Non-Modification Checks

- Original `external_candidate/vincent_ppe_detection/` SHA-256 verification: **265 / 265 checked, 0 mismatches (`unchanged = true`)**.
- Production model `backend/storage/models/best.pt` SHA-256: **`6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`** (exact match; no training or inference run).
- `backend/.env`, MongoDB records, application source code, and existing training splits were **not** modified.

---

## 6. Why `no-helmet` Collapsed to Zero Clean Images

Out of **56** original images containing `no-helmet` boxes (`97` boxes total):

| Filename Series | Count | Breakdown |
|---|---:|---|
| `standing_8_11_23-*` | **41** | Non-construction webcams, street photos, studio cutouts, memes (`@kevinbparry`), and stock watermarks (`Alamy`, `Shutterstock`, `Adobe Stock`, `Getty`, `iStock`, `Depositphotos`, `Dreamstime`, `Life Fitness`). |
| `12_Group_*` | **6** | Non-construction group photos (`#001–#004, #165, #166`: beach, pop band, library, family portrait, office, military). |
| `ppe_*` | **9** | `#006` (classroom), `#026` (recycling warehouse), `#171` (`星辰在线` watermark + unlabeled crowd), `#183` (`UNCERTAIN`: outdoor break-time scene with drink bottle + unverified copyright), `#187` (emoji promo banner), `#196` (`LABEL_DEFECT`: far-right reflective vest unlabeled, `5P` vs. `1V+2NV`), `#198` (`DUPLICATE_CLUSTER` `C01` + timestamp overlay), `#204` (`LABEL_DEFECT`: reflective vest labeled `NV` + missing `P`), `#238` (`LABEL_DEFECT`: reflective vest labeled `NV`). |
| **Total** | **56** | **By primary reason:** `WATERMARK_STOCK`: `25`, `NON_CONSTRUCTION`: `22`, `STUDIO_CUTOUT`: `4`, `LABEL_DEFECT`: `3`, `DUPLICATE_CLUSTER`: `1`, `UNCERTAIN:AMBIGUOUS_COPYRIGHT_OR_PROVENANCE`: `1`. |

Result in clean pool: **`0` `no_helmet` images and `0` `no_helmet` boxes.**

---

## 7. Final Decision

**`REJECTED`** as an independent 5-class SafeSite AI evaluation benchmark. See [EXTERNAL_DATASET_CLEAN_POOL_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/EXTERNAL_DATASET_CLEAN_POOL_REPORT.md) for the exact 16-image clean pool inventory, class-mapping validation, and recommended path forward.
