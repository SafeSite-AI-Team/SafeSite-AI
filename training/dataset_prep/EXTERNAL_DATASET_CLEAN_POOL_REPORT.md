# SafeSite AI — Phase 8.2.1 External Dataset Clean Candidate Pool Report

**Pool directory (gitignored):** `training/dataset_work/clean_candidate_pool/`  
**Original dataset (unchanged):** `training/dataset_work/external_candidate/vincent_ppe_detection/` (`265` images, `1,704` boxes)  
**Full exclusion log:** [EXTERNAL_DATASET_EXCLUSION_LOG.csv](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/EXTERNAL_DATASET_EXCLUSION_LOG.csv) (`265` rows)  
**Visual QA report:** [EXTERNAL_DATASET_VISUAL_QA_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/EXTERNAL_DATASET_VISUAL_QA_REPORT.md)  
**Final Decision:** **`REJECTED`**

---

## 1. Clean Pool Summary

| Metric | Original (`valid` + `test`) | Clean Candidate Pool | Retention |
|---|---:|---:|---:|
| Images | 265 (`164` `valid`, `101` `test`) | **16** (`12` `valid`, `4` `test`) | **6.0%** |
| Bounding boxes | 1,704 | **78** | **4.6%** |
| Label validation errors | — | **0** | — |
| Label validation warnings | — | **0** | — |
| Strong duplicates inside pool | 24 pairs (`8` clusters incl. borderline) | **0** | — |
| Borderline pairs linking 2 pool images | 102 pairs | **0** | — |
| Cross-dataset true duplicates vs. `Construction-PPE` | 0 (10/10 flagged were FP) | **0** | — |
| Verified upstream copyright clearance | 0 / 265 | **0 / 16 (`UNVERIFIED_WEB_SOURCE`)** | **0.0%** |

---

## 2. Class Mapping & Bounding-Box Validation

All **16** label files copied into `training/dataset_work/clean_candidate_pool/labels/` were remapped from the source 5-class taxonomy (`nc=5`) to the canonical `best.pt` 12-class ID schema (`nc=12`, written to `clean_candidate_pool/data.yaml` via [schema.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/schema.py)) and validated with `validate_yolo_label_file()` ([annotations.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/annotations.py)):

| Source ID | Source Name | Target `best.pt` ID | Target Name | Original Images | Original Boxes | Clean Pool Images | Clean Pool Boxes |
|---:|---|---:|---|---:|---:|---:|---:|
| 0 | `helmet` | **0** | `helmet` | 206 | 517 | **16** | **26** |
| 1 | `no-helmet` | **6** | `no_helmet` | 56 | 97 | **0** | **0** |
| 2 | `no-vest` | **11** | `no_vest` | 112 | 217 | **6** | **9** |
| 3 | `person` | **5** | `Person` | 263 | 621 | **16** | **26** |
| 4 | `vest` | **2** | `vest` | 112 | 252 | **10** | **17** |
| — | **Total** | — | — | 265 | 1,704 | **16** | **78** |

- **Validation result:** **16 / 16** label files valid (`0` out-of-range class IDs, `0` malformed lines, `0` non-finite coordinates, `0` out-of-bounds centers/sizes, `0` tiny-box or boundary warnings).
- **Critical gap:** `6:no_helmet` has **0 images and 0 boxes**, and `11:no_vest` has only **6 images / 9 boxes**.

---

## 3. Complete Inventory of the 16 Clean Pool Images

Every surviving file retains its **exact original filename** in `clean_candidate_pool/images/` (with matching `.txt` in `clean_candidate_pool/labels/`). **All 16 carry `copyright_clearance_status = UNVERIFIED_WEB_SOURCE`.**

| `qa_id` | Orig. Split | Original Filename | Boxes | Class Counts (Source) | Scene Summary |
|---|---|---|---:|---|---|
| `014` | `valid` | `ppe_0088_jpg.rf.c4370b12ebccd9f8bd1bf665de1ea1a3.jpg` | 3 | `helmet:1;person:1;vest:1` | Real site worker close-up (blue helmet, reflective vest) |
| `015` | `valid` | `ppe_0090_jpg.rf.a860d3b3e544b73047d9f5b4351c4436.jpg` | 6 | `helmet:2;person:2;vest:2` | Two utility/site workers beside SJJ truck |
| `039` | `valid` | `ppe_0323_jpg.rf.6404743b6c9cea2bf5e6ac1b2eb1175e.jpg` | 6 | `helmet:2;no-vest:2;person:2` | Concrete/pool demolition site with jackhammer (lime shirts w/o reflective strips) |
| `041` | `valid` | `ppe_0342_jpg.rf.2a6664f9ef2e7663e54b62162ffa786e.jpg` | 12 | `helmet:4;person:4;vest:4` | Concrete pump pour with four workers |
| `059` | `valid` | `ppe_0522_jpg.rf.17779a29091a2a08c31f6edd2127e4d8.jpg` | 3 | `helmet:1;person:1;vest:1` | UK construction site worker (`CAREY` branded vest) |
| `063` | `valid` | `ppe_0537_jpg.rf.30c6badc234f0e7369f38ebd5db16fe3.jpg` | 9 | `helmet:3;person:3;vest:3` | Three roofers in hi-vis vests and helmets on tile roof |
| `102` | `valid` | `ppe_0973_jpg.rf.4d43c2a67b438bbd290051acbb0c4579.jpg` | 6 | `helmet:2;no-vest:2;person:2` | Two workers at concrete mixer without vests |
| `113` | `valid` | `ppe_1131_jpg.rf.5df689c5922371d20543277ba83f7951.jpg` | 3 | `helmet:1;no-vest:1;person:1` | Interior blockwork site worker in helmet and gray shirt |
| `120` | `valid` | `ppe_1195_jpg.rf.1190b0505f6ed25b1983c91c717e76f0.jpg` | 3 | `helmet:1;person:1;vest:1` | Underground tunnel construction worker in hi-vis vest and helmet |
| `121` | `valid` | `ppe_1204_jpg.rf.3afdf519dbccd80afbf86ad132912817.jpg` | 3 | `helmet:1;no-vest:1;person:1` | Site worker shoveling wearing red helmet and white shirt |
| `125` | `valid` | `ppe_1215_jpg.rf.ada6a977d106e4016dfa091da171db20.jpg` | 6 | `helmet:2;no-vest:2;person:2` | Two workers in steel/industrial hall without vests |
| `133` | `valid` | `ppe_1272_jpg.rf.98e6fc9fbcd10d219429f31dac4ea3d7.jpg` | 3 | `helmet:1;no-vest:1;person:1` | Substation bucket-lift worker in helmet without vest |
| `185` | `test` | `ppe_0480_jpg.rf.28b59eb4d53f459facca3e1320716324.jpg` | 3 | `helmet:1;person:1;vest:1` | Carpenter measuring lumber in helmet and orange reflective vest |
| `207` | `test` | `ppe_0867_jpg.rf.6c159b10f7304a3845c0bfa2a3fefd99.jpg` | 3 | `helmet:1;person:1;vest:1` | Worker pushing wheelbarrow at rebar/formwork site |
| `217` | `test` | `ppe_1011_jpg.rf.9c127b74c3dc8412df3b0bd03607222f.jpg` | 6 | `helmet:2;person:2;vest:2` | Two roof-framing workers in white helmets and lime hi-vis vests |
| `243` | `test` | `ppe_1265_jpg.rf.9cd1260a49147b62d32a7b32d0a77895.jpg` | 3 | `helmet:1;person:1;vest:1` | Crane rigging modular cabin with worker in helmet and lime vest |

---

## 4. Generated Review Artifacts (Gitignored Locally)

- `training/dataset_work/clean_candidate_pool/` — 16 copied images, 16 remapped `.txt` labels, and `data.yaml`.
- `training/dataset_work/qa_sheets/excluded_sheets/excluded_sheet_01.jpg`–`excluded_sheet_13.jpg` — visual archive of all **202** excluded images with `qa_id`, split, and primary reason.
- `training/dataset_work/qa_sheets/uncertain_sheets/uncertain_sheet_01.jpg`–`uncertain_sheet_03.jpg` — visual archive of all **47** uncertain images (not included in the clean pool).
- `training/dataset_work/manifests/phase821_screening_summary.json` — machine-readable counts and integrity checks.

---

## 5. Final Benchmark Eligibility Decision: **`REJECTED`**

`VincentGOURBIN/ppe-detection` (`valid` + `test`) is **not suitable** as an independent 5-class evaluation benchmark for SafeSite AI:

1. **Missing violation class:** `no_helmet` has **`0` clean images and `0` boxes**. Without `no_helmet`, the benchmark cannot measure recall/precision/false-alarm rates on helmet non-compliance — a primary SafeSite AI safety rule.
2. **Insufficient sample size:** Only **16 images** (`6.0%`) and **78 boxes** (`4.6%`) survive conservative QA, with only **6 images** for `no_vest`. Statistical confidence intervals on `n = 16` are too wide for model validation.
3. **Source-split contamination & leakage:** **94.0%** of the published `valid`+`test` pool is excluded or uncertain (`102` watermarked/stock/news mentions, `66` non-construction mentions, `42` label-defect mentions), and **6 of 8** duplicate/same-camera clusters span `valid` and `test`.
4. **Unverified upstream copyright:** **100%** of the `16` clean survivors lack original source URLs, photographer attributions, or human/site consent documentation (`UNVERIFIED_WEB_SOURCE`). The dataset must not be redistributed or treated as legally cleared.

### Recommended Next Step (Do Not Execute Without Approval)
- **Do not** evaluate `best.pt` on `VincentGOURBIN/ppe-detection` or report metrics derived from these 16 images as independent validation.
- Keep `clean_candidate_pool/` strictly isolated as a small local sanity-check archive only (never merged into training or published).
- To achieve genuine Phase 8.2 / 6.8 real-world validation, collect **consented, site-specific raw construction-site photos/videos** (with documented camera/site grouping to prevent leakage and balanced coverage of `Person`, `helmet`, `no_helmet`, `vest`, and `no_vest`) — or explicitly authorize screening a different primary dataset with documented upstream provenance and licensing.
