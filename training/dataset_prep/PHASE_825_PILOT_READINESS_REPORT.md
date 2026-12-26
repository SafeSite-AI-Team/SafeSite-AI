# SafeSite AI — Phase 8.2.5 Pilot Readiness Report

**Date:** 2026-12-24  
**Mode:** Read-only readiness inspection & template/schema preparation (**zero footage collected or downloaded, zero contacts made, zero packages/services installed, zero inference/training, zero modifications to `best.pt`, existing datasets, `.env`, MongoDB, or application code**).

**Companion deliverables:**
- [PHASE_825_CONSENT_TEMPLATES.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_CONSENT_TEMPLATES.md) *(DRAFT — NOT legally approved)*
- [PHASE_825_PRIVACY_AND_SAFETY_CHECKLIST.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_PRIVACY_AND_SAFETY_CHECKLIST.md)
- [PHASE_825_LOCAL_ANNOTATION_SCHEMA.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_LOCAL_ANNOTATION_SCHEMA.md)

---

## Overall Pilot Readiness Status: **`NOT READY — GAPS REQUIRE APPROVAL & SETUP`**

Documentation, draft templates, privacy/safety controls, and the dual-mode local annotation schema are **prepared**. Real-world execution remains **blocked** by legal/consent approvals, safety sign-offs, host encryption/OneDrive isolation, and local CVAT installation/startup.

---

## 1. Local Environment & Self-Hosted CVAT Availability (Read-Only Check)

| Component | Verified Check Result | Ready? | Notes |
|---|---|---:|---|
| **Docker CLI (`docker.exe`)** | Installed: **`Docker version 29.10.2, build 57d3ebd`** (`AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`) | Partial | Binary present; **daemon NOT running** (`npipe:////./pipe/docker_engine` not found; `.docker\config.json` access denied inside sandbox). |
| **Docker Compose (`docker-compose.exe`)** | Installed (`AppData\Local\Programs\DockerDesktop\resources\bin\docker-compose.exe`) | Partial | Usable once Docker Desktop is started (only if approved). |
| **Self-hosted CVAT** | **`NOT INSTALLED / NOT VERIFIED`** (`C:\cvat` = `False`, `<repo>\cvat` = `False`, no `cvat-cli` on PATH; Docker daemon unreachable to check containers) | **NO** | Do **not** install without explicit approval. Note: official CVAT self-host requires several Docker containers (≥ 8 GB RAM recommended). |
| **Alternative offline annotator (`label-studio`, etc.)** | Not found on PATH | **NO** | None detected. |
| **`ffmpeg` / `ffprobe`** | **Not found on PATH** (`FFMPEG_AVAIL=False`) | **NO** | Needed later for lossless audio/metadata stripping (`-an -map_metadata -1`) and clean 1 fps keyframe extraction (or OpenCV can extract frames, though `ffmpeg` is preferred for MP4 remux/metadata stripping). |
| **Host disk free space (`C:`)** | **Unavailable inside sandbox** (`Get-PSDrive C` reports `0`) | **UNVERIFIED** | Verify **≥ 25–30 GB free** on host before installing Docker/CVAT images and storing pilot clips. |
| **OneDrive sync risk** | Workspace is inside **`C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI\`** | **RISK** | Raw consented footage **must NOT** sit in a OneDrive-synced folder! Use an encrypted non-synced local drive/container outside `OneDrive\`. |
| **Disk / volume encryption** | BitLocker / VeraCrypt status unreadable inside sandbox | **UNVERIFIED** | Confirm BitLocker or VeraCrypt AES-256 vault exists outside `OneDrive\`. |
| **Production model `best.pt`** | SHA-256: `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` | Intact | Unchanged; zero inference or training run. |
| **Pilot folder `consented_pilot_private/`** | `False` (does not exist) | Clean | Zero footage collected or downloaded. |

---

## 2. Pilot Acceptance Checklist — All Five SafeSite AI Classes

Use this checklist **after** pilot collection and dual-pass annotation are complete, **before** running any evaluation of `best.pt`:

| SafeSite Class (`best.pt` ID) | Minimum Independent Pilot Coverage | Schema & Annotation Quality Gate | Ready? |
|---|---|---|---:|
| **`Person` (`5`)** | **≥ 25–30** unique tracks across **≥ 3 sites / 6–8 clips** | Capital **`P`** exact ID `5`; **100%** of visible workers boxed on `1 fps` keyframes (0 unlabeled background workers); ByteTrack XML tracks align cleanly (`outside=1` on exit). | `☐` |
| **`helmet` (`0`)** | **≥ 50** independent `worn` track segments / instances across ≥ 2 lighting conditions | Proper hard hat on head only; caps/beanies/hoodies NOT labeled `helmet`; Layer A `helmet=worn` aligns with Layer B box `0`. | `☐` |
| **`no_helmet` (`6`)** | **≥ 50** independent `not_worn` track segments / instances (staged safely in inactive barricaded zone!) + ≥ 3 hard negatives (`cap`/`beanie`/`hoodie`/helmet-in-hand) | Clearly visible exposed head only (never occluded/cropped/tiny); **100%** reviewer pass on all `no_helmet` labels; Layer A `helmet=not_worn` aligns with Layer B box `6`. | `☐` |
| **`vest` (`2`)** | **≥ 50** independent `worn` track segments / instances across ≥ 2 vest colors/styles (e.g., yellow/lime & orange reflective) | Reflective strips/hi-vis vest fabric visible; plain orange/yellow shirts NOT labeled `vest`; Layer A `vest=worn` aligns with Layer B box `2`. | `☐` |
| **`no_vest` (`11`)** | **≥ 50** independent `not_worn` track segments / instances (safe inactive staging!) + ≥ 3 hard negatives (plain orange/yellow shirt w/o reflective strips, harness only) | Clearly visible upper torso without reflective vest; **100%** reviewer pass on all `no_vest` labels; Layer A `vest=not_worn` aligns with Layer B box `11`. | `☐` |
| **`unseen` / occlusion controls** | **≥ 20–30** track segments (both head & torso occluded/cropped cases) | Marked `unseen` in Layer A XML; omitted (NOT guessed as `no_*`) in Layer B keyframe YOLO `.txt` files! | `☐` |
| **Split & leak integrity** | `DEV`: **1 site** (`2–3` clips); `TEST`: **≥ 2 sites** (`4–5` clips) | **0** shared `site_id`/`camera_id`/workers between `DEV` and `TEST`; **0** SHA-256/dHash matches vs. `Construction-PPE` (`1,000` reference images). | `☐` |
| **Validation & governance** | `validate_yolo_label_file()` passes **100%** of keyframes (`0` errors) | Signed site-owner authorizations, worker consents, safety-supervisor checklists, PII-free XML `<owner>`, audio/metadata stripped, stored encrypted outside `OneDrive\`. | `☐` |

*(Reminder: A 6–8 clip pilot is **indicative only** — Wilson 95% CI width at `n = 50, p = 0.80` is `21.8 pp` `[67.0%, 88.8%]`. Use a larger 25–40 clip / 8–12 site benchmark before claiming deployment readiness!)*

---

## 3. Readiness Gaps Register (Action Required Before Execution)

| Gap ID | Category | Missing Item / Blocker | Severity | Required Action (Needs Approval) |
|---|---|---|---|---|
| **G1** | **Legal** | Consent & site-authorization templates are **DRAFTS only** — no legal review, no jurisdiction-specific privacy wording (e.g., DPDP Act / GDPR), no IRB/ethics determination. | **BLOCKER** | Have legal counsel / faculty advisor review and approve final forms before contacting sites or workers. |
| **G2** | **Safety** | No signed Safety-Supervisor Authorization Checklist or inspected inactive staging area for `no_helmet`/`no_vest` clips. | **BLOCKER** | Identify partner sites and obtain written supervisor sign-off prior to any recording. |
| **G3** | **Privacy / Sync** | Repo lives inside `C:\Users\vamsi\OneDrive\...`; host BitLocker/VeraCrypt encryption status unverified. | **BLOCKER** | Provision an encrypted local vault **outside `OneDrive\`** (BitLocker or VeraCrypt AES-256) before ingesting any consented video. |
| **G4** | **Infrastructure** | Self-hosted CVAT is **not installed**; Docker Desktop daemon is **not running**; host free RAM/disk space unverified. | **HIGH** | Confirm ≥ 25–30 GB free disk and ≥ 8 GB free RAM; explicitly approve starting Docker Desktop and deploying local `127.0.0.1`-bound CVAT (or approving an alternate offline annotator). |
| **G5** | **Tooling** | `ffmpeg`/`ffprobe` not found on PATH. | **MEDIUM** | Approve installing `ffmpeg` (optional but strongly recommended for lossless `-an -map_metadata -1` stripping and keyframe extraction). |
| **G6** | **Scope** | Academic-only vs. commercial evaluation scope not yet formally frozen (affects consent forms and `AGPL-3.0` `best.pt` obligations). | **MEDIUM** | Confirm intended scope before finalizing consent wording. |
| **G7** | **Site Recruitment** | Zero partner construction sites recruited yet (`≥ 3` independent sites required for pilot). | **HIGH** | After G1–G3 pass, recruit partner sites and execute written authorizations before scheduling recording. |

---

## 4. Non-Modification & Safety Confirmation

- Zero footage collected or downloaded (`consented_pilot_private/` does not exist).
- Zero site owners or workers contacted.
- Zero packages, Docker images, or services installed or started.
- Zero inference or training executed.
- `backend/storage/models/best.pt` SHA-256 unchanged (`6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`).
- `backend/.env`, MongoDB, existing datasets, training splits, and application source code untouched.

**STOP GATE:** Awaiting your explicit approval on which readiness gap(s) to address next (e.g., legal/IRB review of draft forms, checking host disk/encryption, or approving local CVAT setup).
