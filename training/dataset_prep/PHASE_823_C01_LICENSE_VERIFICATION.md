# SafeSite AI — Phase 8.2.3 C01 License Verification Report

**Candidate:** `Mariiiiiiiia/construction-site-ppe` ([Hugging Face](https://huggingface.co/datasets/Mariiiiiiiia/construction-site-ppe)) & companion repository `Mariiiiiiiia/detection_at_the_construction_site` ([GitHub](https://github.com/Mariiiiiiiia/detection_at_the_construction_site))  
**Audit date:** 2026-12-24  
**Mode:** Strictly read-only documentation & API metadata inspection (**zero videos downloaded**, zero model inference or training, zero edits to `best.pt`, datasets, `.env`, MongoDB, or application code).  
**Excluded clip:** **`clip06_delhi_scaffolding`** — **excluded entirely** from download, attribution pool, and evaluation.  
**Disclaimer:** Technical licensing and provenance review — **not formal legal advice**.

---

## Final Decision: **`CONDITIONAL — EVIDENCE MISSING`**

> **Do NOT download the seven-clip set yet.** While `clip08_mdina_ditch`'s **underlying source video** is unambiguously verified via Wikimedia Commons (`CC BY-SA 3.0` + `GFDL`), **three material licensing gaps** remain unresolved across the repository and Pexels clips, and a missing license is **never** treated as permission.

---

## 1. Per-Component License Verification Matrix

| Component | Split | Source URL | Evidence Inspected | Verified License | Academic Use | Commercial Use | Redistribution | Status |
|---|---|---|---|---|---|---|---|---|
| `clip01_brickwork_no_ppe` | `DEV` | `https://www.pexels.com/video/11355903/` | `SOURCES.md`, `sources.json`, search index | **Pexels License** *(repo writes `"Free for research"` — author paraphrase)* | **Conditional** — see §2 Pexels ToS ML/eval clause | **Restricted / Unclear** — Pexels ToS restricts ML/dataset extraction; portrayal clause applies | **Not clearly permitted** as HF dataset copy | **EVIDENCE MISSING** |
| `clip02_rebar_elevated` | `DEV` | `https://www.pexels.com/video/12098511/` | `SOURCES.md`, `sources.json`, search index | **Pexels License** *(author paraphrase in repo)* | **Conditional** — §2 | **Restricted / Unclear** — §2 | **Not clearly permitted** — §2 | **EVIDENCE MISSING** |
| `clip03_roof_crane_view` | `DEV` | `https://www.pexels.com/video/13261762/` | `SOURCES.md`, `sources.json` | **Pexels License** *(creator unverified)* | **Conditional** — §2 | **Restricted / Unclear** — §2 | **Not clearly permitted** — §2 | **EVIDENCE MISSING** |
| `clip04_night_concrete` | `DEV` | `https://www.pexels.com/video/14990727/` | `SOURCES.md`, `sources.json` | **Pexels License** *(creator unverified; trimmed 0–18 s)* | **Conditional** — §2 | **Restricted / Unclear** — §2 | **Not clearly permitted** — §2 | **EVIDENCE MISSING** |
| `clip05_scaffolding_no_ppe` | `DEV` | `https://www.pexels.com/video/3078521/` | `SOURCES.md`, `sources.json`, search index | **Pexels License** *(author paraphrase in repo)* | **Conditional** — §2 | **Restricted / Unclear** — §2 | **Not clearly permitted** — §2 | **EVIDENCE MISSING** |
| ~~`clip06_delhi_scaffolding`~~ | ~~`DEV`~~ | `https://www.dailymotion.com/video/x2uc9kx` | `SOURCES.md`, `sources.json` | **`"Archival Footage"` — NO LICENSE** | **NO** | **NO** | **NO** | **EXCLUDED ENTIRELY** |
| `clip07_concrete_crew` | `TEST` | `https://www.pexels.com/video/14117669/` | `SOURCES.md`, `sources.json`, search index | **Pexels License** *(author paraphrase in repo)* | **Conditional** — §2 | **Restricted / Unclear** — §2 | **Not clearly permitted** — §2 | **EVIDENCE MISSING** |
| `clip08_mdina_ditch` | `TEST` | `https://commons.wikimedia.org/wiki/File:Malta_-_Mdina_-_Lorenzo_Calleja_ditch_-_Il-Foss_tal-Imdina_(construction)_01_(1)_ies.webm` | **Wikimedia Commons API** (`extmetadata`) | **`CC BY-SA 3.0`** + `GFDL (self made)` | **YES** (w/ attribution) | **YES** (w/ attribution + SA on adapted redistribution) | **YES** (under `CC BY-SA 3.0` or compatible, w/ attribution) | **VIDEO CLEARED** |
| **CVAT XML annotations** (`annotations/*.xml`, `labeled/*.npz`, `seq/*.npz`, `review_overview.html`) | All | `https://huggingface.co/datasets/Mariiiiiiiia/construction-site-ppe` | HF API, `/raw/main/LICENSE` (`404`), `README.md`, `xml_clip07/08` headers | **NONE DECLARED (`HTTP 404`, `tags: []`)** | **NO explicit grant** (all rights reserved by default) | **NO explicit grant** | **NO** (plus XML `<meta><job><owner>` contains personal username + email PII!) | **EVIDENCE MISSING** |
| **Annotation & evaluation repo** (`Mariiiiiiiia/detection_at_the_construction_site`) | Code | `https://github.com/Mariiiiiiiia/detection_at_the_construction_site` | GitHub API (`license: null`), `/license` (`404`), `/main/LICENSE` (`404`), `README.md`, `docs/annotation_guide.md` | **NONE DECLARED (`license: null`)** | **NO explicit grant** (default copyright) | **NO explicit grant** | **NO** | **EVIDENCE MISSING** |
| **Companion HF model repo** (`Mariiiiiiiia/detection-at-the-construction-site`) | Ref | `https://huggingface.co/api/models/Mariiiiiiiia/detection-at-the-construction-site` | HF API (`cardData: None`, `license` tags: `[]`) | **NONE DECLARED** | Not used | Not used | Not used | *(Reference only)* |

---

## 2. Critical Legal Findings

### 2.1 Missing Licenses on Annotations & Code (Blocking)
Direct API verification returned **no license** on every `Mariiiiiiiia`-authored repository:
- Hugging Face dataset `Mariiiiiiiia/construction-site-ppe`: `LICENSE` → **`HTTP 404`**; card `tags` contain **zero** `license:*` entries.
- GitHub repo `Mariiiiiiiia/detection_at_the_construction_site`: API `license: null`; `/license` → **`HTTP 404`**; `raw/.../main/LICENSE` → **`HTTP 404`**.
- Hugging Face model repo `Mariiiiiiiia/detection-at-the-construction-site`: `cardData: None`; **zero** `license:*` tags.

Per Phase 8.2.3 policy (**missing license ≠ permission**), the CVAT XML annotations, `.npz` sequences, `review_overview.html`, and scripts cannot be treated as open-source or freely reusable until the author adds an explicit license (e.g., `CC BY 4.0` / `MIT` / `Apache-2.0`) or provides written permission.

### 2.2 Pexels Terms of Service & ML/AI Restrictions (`clip01`–`clip05`, `clip07`)
- While the **Pexels License** generally permits free personal and commercial media use (no attribution required, though appreciated), Pexels' **Terms of Service / API rules** explicitly prohibit:
  - Using Pexels' API, scraping, data mining, or bulk/automated extraction to build datasets or **train, fine-tune, or *evaluate* ML/AI models** without explicit permission.
  - Using photos/videos portraying **identifiable people in a bad light or offensive manner** (directly relevant if publishing `"VIOLATION"` / `"UNSAFE"` bounding-box overlays on identifiable workers!).
  - Implying endorsement by depicted workers/brands, or redistributing unaltered copies as stock.
- `Mariiiiiiiia`'s `sources.json` labels the clips `"Pexels License (Free for research)"`. That wording is **not** an official Pexels grant and does **not** verify whether Pexels or the six video creators consented to redistribution inside a Hugging Face ML evaluation dataset.
- **Direct creator-page verification:** Individual Pexels HTML pages were **not** scraped to avoid violating Pexels' automated-access rules. Creator names for `clip03` (`13261762`) and `clip04` (`14990727`) remain unverified.
- **Commercial vs. academic impact:**
  - **Commercial ML evaluation/redistribution:** **Not cleared** without explicit Pexels / contributor permission.
  - **Academic internal evaluation:** **Conditional** — safest path is obtaining written confirmation (or reviewing Pexels ToS with institutional legal counsel) and downloading **individually from Pexels** directly if permitted, keeping any violation overlays strictly private/internal or face-blurred.

### 2.3 Wikimedia Commons Primary Verification (`clip08_mdina_ditch`)
Authoritative `commons.wikimedia.org/w/api.php` `extmetadata` confirmed:
- **File:** `Malta_-_Mdina_-_Lorenzo_Calleja_ditch_-_Il-Foss_tal-Imdina_(construction)_01_(1)_ies.webm` (`1920×1080`, `video/webm`, `73,256,182` bytes, uploaded `2014-12-11T12:50:39Z` by User `Ies`, filmed 2013 in Mdina, Malta).
- **Artist / Credit:** **`Frank Vincentz`** (`Own work`, `Copyrighted = True`, `Restrictions = ""`).
- **Dual License:** **`CC BY-SA 3.0`** (`https://creativecommons.org/licenses/by-sa/3.0`, `AttributionRequired = true`) and **`GFDL (self made)`**.
- **Academic & commercial use:** **Both permitted** under `CC BY-SA 3.0`.
- **ShareAlike (`SA`) scope:**
  - **Applies** if redistributing *adaptations/derivatives of the video itself* (e.g., transcoded 720p clip, extracted frame sets, or annotated overlay videos) — those redistributed works must be licensed under `CC BY-SA 3.0` (or compatible later version, e.g., `CC BY-SA 4.0`) with full attribution and indication of changes.
  - **Does NOT** force unrelated SafeSite AI backend source code or model weights to become `CC BY-SA 3.0` solely from running internal evaluation without redistributing the adapted video. *(Note separately: `best.pt` / Ultralytics YOLO26n remains subject to `AGPL-3.0`.)*

### 2.4 Annotator PII Detected in CVAT XML Headers
Read-only inspection of the first 12 KB of `annotations/clip07_concrete_crew.xml` and `annotations/clip08_mdina_ditch.xml` showed that `<meta><job><owner>` embeds a **personal annotator username and email address** *(redacted here; not reproduced)*. If annotation use is later authorized, strip `<owner>` metadata before any local archiving or sharing.

---

## 3. Additional Repository Checks
- **XML provenance difference:** `clip07_concrete_crew.xml` (`2,388,268` B, `stop_frame=750`, `1280×720`) shows `source="manual"`, whereas `clip08_mdina_ditch.xml` (`542,480` B, `stop_frame=532`, `1280×720`) shows `source="file"` (imported pre-annotations, then edited in CVAT). Verify annotation quality on `clip08` before relying on it.
- **`clip06_delhi_scaffolding`:** Confirmed **excluded** (`dailymotion.com/video/x2uc9kx`, `"Archival Footage"`, no license).
- **Non-modification check:** `best.pt`, `training/dataset_work/`, `.env`, MongoDB, and application code were untouched; zero videos downloaded.

---

## 4. Evidence Required to Upgrade to `APPROVED FOR SEVEN-CLIP DOWNLOAD`

1. **Explicit license from `Mariiiiiiiia`** (repo `LICENSE` file or written email/issue confirmation) covering `annotations/*.xml` (excluding `clip06`), `labeled/*.npz`, and evaluation scripts — specifying whether academic and/or commercial evaluation is permitted.
2. **Written confirmation of Pexels scope** (or legal sign-off for **non-commercial academic internal evaluation** of `clip01`–`clip05` and `clip07`), confirming that Pexels ToS allows single-copy internal academic evaluation without scraping, and confirming that negative `"VIOLATION"` overlays will not be published depicting identifiable workers.
3. **Manual verification (browser, not scraping)** of original creator name, title, and Pexels license badge for all 6 Pexels clips — especially `clip03` (`13261762`) and `clip04` (`14990727`).
4. **Alternative if Pexels ML clause blocks use:** Evaluate **only `clip08_mdina_ditch`** (`CC BY-SA 3.0`, downloaded directly from Wikimedia Commons) paired with freshly collected, consented construction-site videos (zero Pexels dependency!).
