# SafeSite AI — Phase 8.2.3 C01 Attribution & Redistribution Requirements

**Dataset:** `Mariiiiiiiia/construction-site-ppe` (7-clip subset only; **`clip06_delhi_scaffolding` excluded entirely**)  
**Audit date:** 2026-12-24  
**Status:** Pre-download requirements register (**no clips downloaded yet**; license decision is `CONDITIONAL — EVIDENCE MISSING`).  
**Disclaimer:** Not formal legal advice. Verify Pexels and annotation-author terms before any external publication, demo, or commercial use.

---

## 1. Per-Clip Attribution Table

| Clip ID | Split | Creator / Copyright Holder | Source URL | License | Required Attribution? | Exact Attribution String / Pending Action |
|---|---|---|---|---|---|---|
| `clip01_brickwork_no_ppe` | `DEV` | `khanhhoangminh` *(indexed via search; verify manually on Pexels page)* | `https://www.pexels.com/video/11355903/` | Pexels License | Optional *(best practice)* | `"Bricklaying Construction Workers" (video 11355903) by khanhhoangminh via Pexels — verify creator handle directly on Pexels before citing.` |
| `clip02_rebar_elevated` | `DEV` | `Manas Patra` *(indexed via search; verify manually on Pexels page)* | `https://www.pexels.com/video/12098511/` | Pexels License | Optional *(best practice)* | `"Construction Workers on Rebar Deck" (video 12098511) by Manas Patra via Pexels — verify handle directly.` |
| `clip03_roof_crane_view` | `DEV` | **UNVERIFIED — check Pexels page manually** | `https://www.pexels.com/video/13261762/` | Pexels License | Optional *(best practice)* | **Pending:** record creator name & exact video title from `pexels.com/video/13261762/`. |
| `clip04_night_concrete` | `DEV` | **UNVERIFIED — check Pexels page manually** | `https://www.pexels.com/video/14990727/` | Pexels License | Optional *(best practice)* | **Pending:** record creator name & exact video title from `pexels.com/video/14990727/`. Note: trimmed `0–18 s` if using repo version. |
| `clip05_scaffolding_no_ppe` | `DEV` | **UNVERIFIED — check Pexels page manually** | `https://www.pexels.com/video/3078521/` | Pexels License | Optional *(best practice)* | **Pending:** record creator name & exact video title from `pexels.com/video/3078521/`. |
| ~~`clip06_delhi_scaffolding`~~ | ~~`DEV`~~ | ~~Dailymotion uploader (unknown)~~ | ~~`https://www.dailymotion.com/video/x2uc9kx`~~ | **NONE / EXCLUDED** | **DO NOT USE** | **Excluded entirely — must not be downloaded, stored, cited as cleared, or evaluated.** |
| `clip07_concrete_crew` | `TEST` | **UNVERIFIED — check Pexels page manually** *(title indexed: "Men Putting Cement on the Second the Floor")* | `https://www.pexels.com/video/14117669/` | Pexels License | Optional *(best practice)* | **Pending:** record creator name directly from `pexels.com/video/14117669/`. |
| `clip08_mdina_ditch` | `TEST` | **`Frank Vincentz`** *(verified via Wikimedia Commons API; uploader User `Ies`)* | `https://commons.wikimedia.org/wiki/File:Malta_-_Mdina_-_Lorenzo_Calleja_ditch_-_Il-Foss_tal-Imdina_(construction)_01_(1)_ies.webm` | **`CC BY-SA 3.0`** + `GFDL (self made)` | **MANDATORY** | `Video: "Malta - Mdina - Lorenzo Calleja ditch - Il-Foss tal-Imdina (construction) 01 (1) ies" by Frank Vincentz, via Wikimedia Commons, licensed under CC BY-SA 3.0 (https://creativecommons.org/licenses/by-sa/3.0). [If altered/transcoded: "Modified: trimmed/transcoded to 1280×720 25 fps MP4, overlaid with evaluation annotations."]` |

---

## 2. `clip08_mdina_ditch` ShareAlike (`CC BY-SA 3.0`) Compliance Checklist

Verified against Wikimedia Commons API (`AttributionRequired = true`, `UsageTerms = Creative Commons Attribution-Share Alike 3.0`, `LicenseUrl = https://creativecommons.org/licenses/by-sa/3.0`):

- [ ] **Credit** the author (`Frank Vincentz`) and link to the original Wikimedia Commons file page.
- [ ] **Link** to the license (`https://creativecommons.org/licenses/by-sa/3.0`).
- [ ] **Indicate changes** if using the transcoded `1280×720 / 25 fps` copy, extracted frames, or bounding-box overlays.
- [ ] **ShareAlike (`SA`) on adapted media redistribution:** If distributing modified video files, annotated demo clips, or extracted frame datasets derived from `clip08`, distribute those **adaptations** under `CC BY-SA 3.0` (or a compatible later version, e.g., `CC BY-SA 4.0`) — do **not** apply additional legal or technological restrictions that block downstream rights.
- [ ] **Internal-only evaluation:** Running SafeSite AI's detector on `clip08` locally without redistributing adapted video/frames does **not** trigger ShareAlike disclosure of SafeSite AI's own backend source code or independent software. *(Remember separately: `best.pt` / Ultralytics YOLO26n carries its own `AGPL-3.0` license.)*
- [ ] **No endorsement implication:** Do not imply Frank Vincentz endorses SafeSite AI or its results.

---

## 3. Pexels Clips (`clip01`–`clip05`, `clip07`) Restrictions & Privacy Obligations

Even though attribution is technically optional under the Pexels License, **all** of the following obligations apply:

- [ ] **Do NOT scrape or bulk-collect via API** to build ML datasets or train/fine-tune/evaluate models without explicit permission from Pexels (check Pexels ToS / obtain written confirmation before downloading).
- [ ] **Do NOT depict identifiable people in a bad light or offensive manner:** Never publish screenshots, demo videos, or slides showing identifiable Pexels workers stamped with `"VIOLATION"`, `"UNSAFE"`, or `"NON-COMPLIANT"` labels. Keep failure-case inspection crops strictly private and internal (or anonymize faces with irreversible blur before any academic figure/report!).
- [ ] **Do NOT imply endorsement** by depicted workers, companies, or brands.
- [ ] **Do NOT redistribute** raw/unaltered Pexels video files or publish them inside a public Git repository, Hugging Face dataset, or stock-media platform.
- [ ] **Manual creator verification:** Confirm exact creator handles and titles for all 6 clips (`clip01`–`clip05`, `clip07`) in a normal browser before referencing them in any paper/thesis.

---

## 4. CVAT Annotations & Repository Attribution (`Mariiiiiiiia`)

- **Current status:** **NO LICENSE DECLARED** on `Mariiiiiiiia/construction-site-ppe` (`HTTP 404`), `Mariiiiiiiia/detection_at_the_construction_site` (`license: null`), or `Mariiiiiiiia/detection-at-the-construction-site` (`tags: []`).
- **Required before quoting/copying/redistributing annotations or scripts:** Obtain an explicit license declaration (e.g., `LICENSE` file or written author authorization) specifying attribution text and permitted academic/commercial uses.
- **PII scrubbing obligation:** If authorized to download `annotations/*.xml`, **strip `<meta><job><owner>`** (contains a personal username and email address) prior to archiving or sharing internally so personal contact data is not propagated.

---

## 5. Git & Storage Hygiene

- All downloaded clips, frames, XML copies, and evaluation overlays (once authorized) **must** remain inside gitignored `training/dataset_work/c01_eval_private/` — **never** committed to Git, stored in `backend/storage/`, uploaded to MongoDB, or sent to external services (e.g., Groq).
- Public-safe project reports may cite **aggregate/per-clip numeric metrics** and the attribution lines above **only** — no raw video files or identifiable worker violation screenshots.
