# SafeSite AI — Roboflow `construction-site-safety` Version 30 Class Verification

**Target:** `roboflow-universe-projects / construction-site-safety / version 30 (raw-images_latestversion)`  
**Requested Format:** `YOLOv8`  
**Mode:** Strict read-only metadata inspection (no private API key, no dataset/image/label/archive downloads, no Cloudflare bypass, no repo/DB/model modifications)  
**Date:** `2026-12-24`  

---

## Overall Verification Verdict

**`UNVERIFIED`**

The exact Version 30 (`raw-images_latestversion`) class names, class ID ordering, and per-class annotation counts **cannot be verified via unauthenticated public endpoints or publicly accessible HTML without an API key, interactive human browser session, or dataset export**. Per strict inspection policy, no private API key was requested or used, no anti-bot challenge was bypassed, and no guessing was performed.

---

## 1. Live Read-Only Endpoint Inspection Results

Tested with unauthenticated HTTP `GET` requests (no API key, no cookies, no archive download):

| Endpoint | HTTP Status | Observed Response | Result |
|---|---:|---|---|
| `https://api.roboflow.com/roboflow-universe-projects/construction-site-safety` | **`401`** | `application/json` — `OAuthException`: `"This method requires your API key."` | **Blocked (auth required)** |
| `https://api.roboflow.com/roboflow-universe-projects/construction-site-safety/30` | **`401`** | `application/json` — `OAuthException`: `"This method requires your API key."` | **Blocked (auth required)** |
| `https://api.roboflow.com/roboflow-universe-projects/construction-site-safety/30/yolov8` | **`401`** | `application/json` — `OAuthException`: `"This method requires your API key."` | **Blocked (auth required)** |
| `https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety/dataset/30` | **`403`** | `text/html` — Cloudflare anti-bot challenge (`"Just a moment..."` / `challenges.cloudflare.com`) | **Blocked (anti-bot challenge — stopped immediately)** |

**Conclusion:** The public Roboflow REST API does **not** expose Version 30 metadata without an API key, and direct HTML inspection of `dataset/30` is gated by a Cloudflare challenge (not bypassed).

---

## 2. Five Target Classes — Version-Specific vs. Project-Level Taxonomy

| Requested Class Name | Confirmed in **Version 30** Metadata/Export? | Observed in **Project-Level** / Historical Mirror Taxonomy? | Evidence Status |
|---|:---:|:---:|---|
| `Person` | **`UNVERIFIED`** | Yes (both 10-class mirror & 25-class project taxonomy) | Project-level only; **not** verified directly inside `v30` |
| `Hardhat` | **`UNVERIFIED`** | Yes (both 10-class mirror & 25-class project taxonomy) | Project-level only; **not** verified directly inside `v30` |
| `NO-Hardhat` | **`UNVERIFIED`** | Yes (both 10-class mirror & 25-class project taxonomy) | Project-level only; **not** verified directly inside `v30` |
| `Safety Vest` | **`UNVERIFIED`** | Yes (both 10-class mirror & 25-class project taxonomy) | Project-level only; **not** verified directly inside `v30` |
| `NO-Safety Vest` | **`UNVERIFIED`** | Yes (both 10-class mirror & 25-class project taxonomy) | Project-level only; **not** verified directly inside `v30` |

### Why Project-Level Taxonomy Does **Not** Equal Verified Version 30 Classes

1. **Two conflicting public taxonomies appear in search indexes:**
   - **Project-level Roboflow Universe taxonomy (25 classes):** `truck`, `bus`, `Mask`, `vehicle`, `van`, `fire hydrant`, `SUV`, `Person`, `Excavator`, `Hardhat`, `sedan`, `trailer`, `Ladder`, `Safety Vest`, `dump truck`, `Gloves`, `machinery`, `mini-van`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Safety Cone`, `semi`, `truck and trailer`, `wheel loader`.
   - **Historical Kaggle mirror (`snehilsanyal/construction-site-safety-image-dataset-roboflow`, 2023 — 10 classes):** `Hardhat`, `Mask`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Person`, `Safety Cone`, `Safety Vest`, `machinery`, `vehicle`.
2. **No version-specific `v30` `data.yaml` or Health Check table could be directly fetched:**
   - Even when a class exists in a Roboflow project taxonomy, a specific version (`v30`) can exclude/filter classes or contain `0` annotated instances for a given class.
   - Exact **YOLOv8 integer class ID ordering** in `v30` is likewise **`UNVERIFIED`** (it cannot be inferred safely from alphabetically or arbitrarily ordered web lists).
3. **Per-class annotation counts in Version 30:** **`UNVERIFIED` / unavailable** without authenticated API access, browser Health Check access, or dataset export.

---

## 3. Search-Index Metadata Summary (Indirect, Secondary)

Previously indexed search snippets for `v30` (`raw-images_latestversion`) report (not independently verified from live Version 30 JSON/YAML):
- Total images: `717` (`train`: `521` / `73%`, `valid`: `114` / `16%`, `test`: `82` / `11%`)
- Preprocessing: `Auto-Orient`
- Augmentations: None at version layer
- License: `CC BY 4.0`

These summary fields do **not** verify exact `v30` class names, `data.yaml` class IDs, or per-class instance counts.

---

## 4. Safe Ways a Human Can Complete Verification (Without Bypassing Restrictions)

Because the Roboflow ZIP download is unavailable and unauthenticated API calls return `401`:
1. **Manual browser view (no download):** Log in yourself in a normal browser, open `https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety/dataset/30`, click **Dataset Health Check**, and record a screenshot or copy of:
   - Exact list of active classes in `v30`
   - Exact annotation counts per class (and total bounding boxes)
   - Whether `Person`, `Hardhat`, `NO-Hardhat`, `Safety Vest`, and `NO-Safety Vest` all have non-zero counts in `train` / `valid` / `test`
2. **Alternative public source / licensed media:** If `v30` remains unavailable to download, evaluate an alternative directly accessible, properly licensed dataset from [LICENSING_AND_DATASETS.md](LICENSING_AND_DATASETS.md) or collect consenting local raw construction images/CCTV clips.

---

## 5. Safety & Non-Modification Confirmation

- No private API key was requested, read, used, or exposed.
- No Cloudflare or access-control challenge was bypassed.
- No images, annotations, archives, or weights were downloaded.
- No application files, `.env` files, MongoDB collections, `best.pt`, training data, or dataset splits were modified.
- Only this report (`training/dataset_prep/ROBOFLOW_CSS_V30_CLASS_VERIFICATION.md`) was created.
