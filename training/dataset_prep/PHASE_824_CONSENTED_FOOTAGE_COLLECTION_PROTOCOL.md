# SafeSite AI — Phase 8.2.4 Consented Construction-Site Footage Collection Protocol

**Purpose:** Safely collect, govern, store, and annotate an independent, legally cleared real-world construction-site video pilot (`V01`: **6–8 fixed-camera clips across ≥ 3 sites**) for evaluating SafeSite AI (`best.pt` + ByteTrack + `ppe_validator.py` + `TemporalIncidentValidator`) with **zero copyright ambiguity, zero training leakage, and strong worker privacy protection**.  
**Status:** **DRAFT PROTOCOL — DO NOT COLLECT OR RECORD** until explicit approval, site authorization, safety sign-off, and written consent are executed.

---

## 1. Site & Camera Target Plan (Pilot Scope)

| Parameter | Pilot Minimum | Notes |
|---|---|---|
| **Independent sites** | **≥ 3** separate construction sites / training yards | All clips from one site share the same `site_id` — **never** split one site's clips across tuning and hold-out if scaling to `DEV`/`TEST`. |
| **Clips per site** | **2–3** fixed-camera clips (`20–45 s` each) | Total: **6–8 clips** (~`3–6 min` video). |
| **Camera mounting** | Fixed tripod or existing site CCTV (`2.5–6 m` height preferred) | Disable digital zoom/stabilization wobble where possible; record focal height & angle (`high` / `medium` / `eye`). |
| **Resolution & FPS** | **`1280×720` or `1920×1080`**, **`25–30 fps`**, `.mp4` (H.264) | Avoid heavy re-compression or proprietary CCTV wrappers; preserve native aspect ratio (`no` stretch, `no` watermarks, `no` baked-in overlays). |
| **Lighting & conditions** | ≥ 1 bright daylight, ≥ 1 overcast/shade, ≥ 1 low-light/indoor/dusk | Tests contrast robustness and YOLO26n `imgsz=640` recall. |
| **Scene scenarios** | Mixed PPE (`helmet`+`vest`), helmet-only (`no_vest`), vest-only (`no_helmet`), neither, walking occlusion behind pillar/materials, hard negatives (cap/beanie, plain orange shirt w/o reflective strips, helmet held in hand) | Target **≥ 50** independent worker-track observations per state (`helmet worn/not_worn`, `vest worn/not_worn`) + **≥ 20** `unseen`/occluded segments across **≥ 25–30** tracks. |

---

## 2. Workplace Safety Rule (Non-Negotiable)

> [!CAUTION]
> **Never ask workers to remove mandatory PPE in an active hazard zone.**  
> All `no_helmet` and `no_vest` test clips **must** be staged strictly inside a **barricaded, inactive, low-risk staging area** (no overhead loads, no active excavation edges, no moving heavy machinery within exclusion radius) approved in writing by the site safety supervisor, with PPE immediately re-donned upon leaving the staging box. Natural existing footage (if any) requires prior site + legal/ethics review.

---

## 3. Authorization & Written Consent Requirements

Before pressing record on any site:
1. **Site Owner / Contractor Authorization Form:** Signed document specifying permitted camera locations, recording dates/times, permitted uses (`internal academic evaluation` vs. `commercial evaluation`), storage location (local encrypted/access-controlled), retention period, and explicit prohibition on external sharing/uploading.
2. **Individual Worker Informed Consent:** Plain-language sheet (local language) signed by every participating worker appearing in frame, explaining:
   - Purpose: testing an automated PPE detection prototype (**not** disciplinary monitoring, payroll, performance evaluation, or facial recognition!).
   - Participation is **strictly voluntary** with right to withdraw consent and request deletion of clips containing them (mapped via `clip_id` + `consent_ref_id`, stored separately from media!).
   - Temporary ByteTrack `track_id`s are visual track numbers only — **zero biometric / identity recognition** is performed.
   - Public-report restriction: **no identifiable faces or unblurred violation screenshots** will be published in reports, slides, or repositories.
3. **Bystander Exclusion:** Post signage at staging-area entry points (`"Video recording for safety-software testing in progress"`); exclude/blur any non-consenting bystander or public street pedestrian prior to annotation.
4. **Academic Ethics / IRB Check (if applicable):** Confirm with faculty advisor/institution whether human-subject exemption or IRB approval is required before filming or publishing aggregate metrics.

---

## 4. Privacy Safeguards & Data Handling

| Control | Requirement |
|---|---|
| **No cloud uploads** | **Never** upload raw consented videos or frames to Roboflow Cloud, Hugging Face, Google Drive (public), Groq, or third-party AI APIs. |
| **Storage isolation** | Store locally in gitignored `training/dataset_work/consented_pilot_private/` (excluded from Git via `training/.gitignore`, **outside** `backend/storage/`, **never** indexed in MongoDB or FAISS). |
| **Face / plate de-identification** | Apply irreversible Gaussian blur/pixelation to faces (and vehicle license plates/site-name banners if requested) **only after** confirming it does not obscure helmet/head-state labels, OR keep unblurred originals strictly encrypted/offline and blur **all** exported academic figures/demos. |
| **Metadata stripping** | Strip GPS/EXIF/camera-serial/IP metadata from copied MP4s (`ffmpeg -map_metadata -1`) prior to annotation archive creation. |
| **Retention & deletion** | Define an explicit expiry/review date (e.g., 12 months post-evaluation or upon project completion) with secure deletion of raw clips and documented verification. |
| **Access control** | Restrict access to named project evaluators only; separate signed consent PDFs from the media directory and never commit either to Git. |

---

## 5. Recommended Annotation Protocol (Dual Track + Keyframe 5-Class BBox)

Use a **local, self-hosted CVAT instance** (zero external egress) to produce **both**:

1. **Track-level video annotations (CVAT for video 1.1 XML)** — for ByteTrack & `TemporalIncidentValidator`:
   - Label: `person` (rectangle track, keyframe every `12–25` frames, `outside=1` when leaving view).
   - Mutable attributes: `helmet` ∈ `{worn, not_worn, unseen}`, `vest` ∈ `{worn, not_worn, unseen}`.
   - Definitions:
     - `worn`: properly worn on head / torso (helmet held in hand or tucked under arm = `not_worn`; reflective vest worn open/unfastened = log as `hard_negative` note and define rule consistently before labeling!).
     - `not_worn`: head or torso **clearly visible** without required PPE (baseball cap/beanie/hoodie = `not_worn`; plain orange/yellow shirt without reflective strips = `not_worn` — flag `hard_negative=true`!).
     - `unseen`: head or torso occluded, cropped, blurred, too dark, or facing/positioned so status cannot be determined reliably by a human reviewer.
2. **Independent 5-class YOLO bounding-box keyframes (at `1 fps`, i.e., every 25th–30th frame)** — for true standalone `best.pt` precision/recall/mAP:
   - Exact `best.pt` IDs from [schema.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/schema.py): `0: helmet`, `2: vest`, `5: Person`, `6: no_helmet`, `11: no_vest`.
   - Annotate **every** visible worker in frame (never leave background workers unlabeled — the exact defect that ruined `VincentGOURBIN`!).
   - Mark ambiguous/partially occluded PPE consistently using [ANNOTATION_GUIDELINES.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/ANNOTATION_GUIDELINES.md).
3. **Two-pass QA:** Second reviewer audits **100%** of keyframe `no_helmet`/`no_vest` labels and a random **20%** sample of all remaining frames; resolve disagreements and record inter-annotator agreement (`IoU` & label Cohen's κ).
4. **Deduplication & leak check:** Generate SHA-256 + 64-bit dHash manifest using `training/dataset_prep/` utilities and confirm **zero** collisions against `reference_train/extracted/construction-ppe/`. Group strictly by **`site_id`** (never split frames of the same clip across tuning vs. hold-out!).

---

## 6. Per-Clip Metadata Manifest Fields

Record one row per clip inside `training/dataset_work/consented_pilot_private/clips_manifest.csv` (no worker names/emails — use opaque `consent_batch_id` pointing to offline signed forms):

`clip_id, site_id, camera_id, capture_date, duration_s, fps, width, height, sha256, lighting, weather, camera_height_m, viewing_angle, occlusion_level, hard_negatives_present, staged_safe_zone_approved, consent_batch_id, retention_delete_after, pii_stripped, qa_reviewer, split_role`

---

## 7. Pre-Collection Go / No-Go Checklist

- [ ] Written site-owner authorization signed for every participating site.
- [ ] Safety supervisor approved inactive staging area for any `no_helmet`/`no_vest` scenarios.
- [ ] Individual worker informed consent signed by all recorded participants.
- [ ] Non-consenting bystanders excluded from framing / signage posted.
- [ ] Local self-hosted CVAT ready (no cloud upload).
- [ ] Encrypted / gitignored local directory prepared (`training/dataset_work/consented_pilot_private/`).
- [ ] Written ethics/IRB determination recorded (if publishing academically).
