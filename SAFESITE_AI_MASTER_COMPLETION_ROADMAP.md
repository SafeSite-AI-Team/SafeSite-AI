# SafeSite AI — Master Completion Roadmap

**Generated:** `2026-12-24` *(Updated Phase 8.2.11 — Zero-Docker, Zero-New-Install Pilot Approach Adopted)*  
**Mode:** Read-only assessment + approved Phase 8.2.11 local tooling (zero Docker, zero CVAT, zero new system/pip installs, zero real footage processing, zero edits to `backend/app/`, `frontend/`, MongoDB, `.env`, datasets, `best.pt`, or VeraCrypt vaults).  
**Model Integrity Confirmed:** `backend/storage/models/best.pt` SHA-256 = **`6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863`** (unchanged).  
**Vaults Confirmed Dismounted:** `V:\` = `False`, `W:\` = `False` (`C:\SafeSite_Local_Data\{pilot_vault.vc, consents_vault.vc}` intact outside `OneDrive\`).

---

## 1. Existing Implementation Status (Phases 1–8.2.10)

| Phase | Scope | Current Status | Key Evidence / Notes |
|---|---|:---:|---|
| **Phase 1** | Backend foundation (FastAPI, Settings, MongoDB Atlas, health checks, logging, CORS) | **`COMPLETED`** | Live Atlas DB `safesite_ai`; `15` collections / `59` indexes (post-Phase 7). |
| **Phase 2** | Auth, Argon2id, JWT + revocation, RBAC (`ADMIN`/`SUPERVISOR`), cameras, zones, rules | **`COMPLETED`** | Live `ADMIN` account verified in Atlas; Fernet camera credential encryption. |
| **Phase 3** | Video upload/streaming (`cv2`), YOLO+ByteTrack interface, PPE validator, rule engine, temporal validation, evidence storage | **`COMPLETED`** | Default: `imgsz=640`, `conf=0.35`, `iou=0.45`, `interval=5`, `temporal=3`, `cooldown=30s`. |
| **Phase 4** | Groq (`openai/gpt-oss-120b`), RAG (PDF/DOCX/TXT, `all-MiniLM-L6-v2`, `FAISS CPU`), chatbot, cached explanations, daily/weekly reports | **`COMPLETED`** | Grounded citations + deterministic rule boundary preserved. |
| **Phase 5** | React + TypeScript + Vite dashboard | **`COMPLETED`** | Auth, role nav, cameras, zones, rules, videos, incidents, chatbot, KB, reports. |
| **Phase 6.1–6.6** | Live smoke testing, model readiness, capability UI, Colab training prep, YOLO26n artifact audit (`best.pt`), OpenMP conflict discovery | **`COMPLETED`** | Identified Windows `libomp140` vs. `libiomp5md` conflict; stopped direct merge safely. |
| **Phase 6.7** | Isolated 3-process architecture (FastAPI + Vision worker + Embedding worker) | **`COMPLETED`** | Zero `KMP_DUPLICATE_LIB_OK`; API process free of Torch/Ultralytics. |
| **Phase 6.8** | Real-media validation prep | **`BLOCKED`** *(external media)* | No raw consented construction-site footage yet. |
| **Phase 7** | End-to-end integration, hardening, deployment docs ([docs/deployment.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/docs/deployment.md)) | **`COMPLETED`** | `91` backend Pytest + `15` frontend Vitest + typecheck/lint/build baselines. |
| **Phase 8.1** | Playwright E2E browser testing | **`COMPLETED`** | `17 / 17` Playwright tests passing. |
| **Phase 8.2** | Dataset prep toolkit + `Construction-PPE` recovery + `VincentGOURBIN` download & dedup | **`COMPLETED`** *(toolkit)* / **`PARTIAL`** *(data)* | `9/9` dataset-prep pytest + Ruff pass; `1,000` ref imgs recovered (`reference_train/`). |
| **Phase 8.2.1** | Visual QA of all `265` `VincentGOURBIN` images | **`REJECTED`** *(completed)* | Only `16` clean (`0` `no_helmet`), `94%` excluded/uncertain, unverified copyright. **Do not use.** |
| **Phase 8.2.2** | Discovery & provenance audit of `22` alternative PPE datasets | **`COMPLETED`** | `0` `PROMISING`, `3` `CONDITIONAL` (`C01`, `SFCHD`, `SH17`), `19` `REJECTED`. |
| **Phase 8.2.3** | `C01` (`Mariiiiiiiia/construction-site-ppe`) license verification & protocol | **`CONDITIONAL — EVIDENCE MISSING`** | XML/repo have **no license** (`404`/`null`); Pexels ToS restricts ML/eval; `clip06` excluded; `clip08` video cleared (`CC BY-SA 3.0`). **Do not download `C01`.** |
| **Phase 8.2.4** | Independent video acquisition strategy | **`COMPLETED`** | Recommended **`V01`**: consented self-collected site footage pilot (≥3 sites, 6–8 clips). |
| **Phase 8.2.5** | Consented pilot readiness, draft templates, privacy/safety checklist & dual annotation schema | **`NOT READY — GAPS OPEN`** | Documents prepared; execution blocked on legal/safety/site/infra gates (see §2). |
| **Phase 8.2.6–8.2.9A/F** | Local infra audit, host checks, OneDrive check, BitLocker vs. VeraCrypt | **`COMPLETED`** | Confirmed Windows 11 Home (`CoreSingleLanguage`), `i5-1235U`, `HYPERVISOR_PRESENT=True`, WSL2, OneDrive sync active, VeraCrypt recommended over BitLocker. |
| **Phase 8.2.9B–E** | `VeraCrypt 1.26.31` install + `pilot_vault.vc` (`15 GiB`) & `consents_vault.vc` (`500 MiB`) + persistence test | **`PASS`** *(minor pending attestations)* | Exact SHA-256 round-trip persistence + clean dismounts verified (`08:18:28Z`); GUI `AES`/`HMAC-SHA-512` properties, distinct passwords & `C:` Device Encryption remain `PENDING`/`UNVERIFIED`. |
| **Phase 8.2.10** | Standalone `Gyan.FFmpeg 9.1` (`ffmpeg` + `ffprobe`) install & synthetic dry run | **`PASS`** | Strict lossless strip (`-an -map_metadata -1 -map_chapters -1 -c:v copy -fflags +bitexact -flags:v +bitexact`) verified bit-identical video MD5 + zero audio/tags + OpenCV compatible. |
| **Phase 8.2.11** | Zero-Docker offline pilot annotator (`local_annotator.py` + `annotator_ui.html`), isolated evaluator (`run_pilot_eval.py`), synthetic tests & Chromium smoke verification | **`PASS`** *(synthetic + browser smoke)* | Ruff `0`; `17/17` Pytest (`8` new + `9` existing); `9/9` Playwright Chromium checks PASS (3 `annotator_ui.html` defects fixed; `chrome_devtools` MCP blocked by remote debugging off). Replaces Docker/WSL2/CVAT for pilot. |

*(Note: `README.md` is still slightly behind — it stops at Phase 5/6 and can be updated during final documentation cleanup.)*

---

## 2. Exact Requirements for Phase 8.2.5 and Phase 8.2.6

### Phase 8.2.5 — Consented Video Pilot Readiness ([PHASE_825_PILOT_READINESS_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_PILOT_READINESS_REPORT.md))
- **Legal/Governance (`G1`, `G6`):** Convert **draft** templates ([PHASE_825_CONSENT_TEMPLATES.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_CONSENT_TEMPLATES.md)) into legally reviewed Site-Owner Authorization & Worker Informed Consent forms (confirming academic-only vs. commercial scope + IRB/ethics ruling if publishing).
- **Safety (`G2`):** Signed 9-point Safety-Supervisor Checklist ([PHASE_825_PRIVACY_AND_SAFETY_CHECKLIST.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_PRIVACY_AND_SAFETY_CHECKLIST.md)) per site/session — `no_helmet`/`no_vest` staging **exclusively** in barricaded, inactive, low-risk zones with immediate re-donning and a stop-work spotter.
- **Privacy & Vault Isolation (`G3`):** **DONE** at container level (`C:\SafeSite_Local_Data\{pilot_vault.vc, consents_vault.vc}` outside `OneDrive\`). Remaining: confirm `C:` Device Encryption, separate `W:\` consent forms from `V:\` media, strip audio/metadata on ingest using installed `ffmpeg 9.1` strict strip, zero cloud uploads, irreversible face blur for any published figures, 12-month max retention / 14-day withdrawal SLA.
- **Local Annotation (`G4` — Zero-Docker Path Adopted):** Dual-mode offline schema ([PHASE_825_LOCAL_ANNOTATION_SCHEMA.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_825_LOCAL_ANNOTATION_SCHEMA.md)) implemented via **`local_annotator.py` + `annotator_ui.html`** (`127.0.0.1` only, `< 100 MB` RAM, zero Docker/CVAT required!) writing directly into mounted `V:\`:
  - **5-class YOLO `.txt`:** `0: helmet`, `2: vest`, `5: Person`, `6: no_helmet`, `11: no_vest` (100% of visible workers labeled; validated via `validate_yolo_label_file()`).
  - **Sidecar JSON (`meta/<frame>.json`, zero PII):** `track_id`, `helmet_state` ∈ `{worn, not_worn, unseen}`, `vest_state` ∈ `{worn, not_worn, unseen}`, `distance_bin`, `hard_negative`, `frame_index`, `timestamp_seconds`, `review_status`, opaque `annotator_id` / `reviewer_id`.
- **Pilot Coverage Targets (indicative only — `95%` Wilson CI width `21.8 pp` at `n=50, p=0.80`):**
  - `≥ 3` independent sites, `6–8` fixed-camera clips (`20–45 s` each), `≥ 25–30` unique tracks
  - `≥ 50` independent track segments each for `helmet worn`, `helmet not_worn`, `vest worn`, `vest not_worn`, plus `≥ 20–30` `unseen`/occluded segments and hard negatives (`cap`/`beanie`/`plain orange shirt`/`helmet in hand`)
  - Strict `site_id`-level split (`DEV`: `1` site / `2–3` clips; `TEST`: `≥ 2` sites / `4–5` clips), `0` SHA-256/dHash leaks vs. `Construction-PPE`, 100% reviewer QA on `no_helmet`/`no_vest`/`unseen` + 20% random compliant frames.

### Phase 8.2.6 — Local Privacy-Preserving Infrastructure Setup ([PHASE_826_SETUP_PLAN.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_826_SETUP_PLAN.md))
| Step | Requirement | Status |
|---|---|---:|
| **Step 0** | Host read-only checks (virtualization, WSL2, RAM, OneDrive, Device Encryption) | **Mostly `PASS`** *(Device Encryption still `UNVERIFIED`)* |
| **Step 1** | `VeraCrypt 1.26.31` + `C:\SafeSite_Local_Data\` + `pilot_vault.vc` (`15 GiB`) & `consents_vault.vc` (`500 MiB`) + persistence test | **`PASS`** *(GUI properties & distinct-pw attestation `PENDING`)* |
| **Step 2** | Install `Gyan.FFmpeg 9.1` (`ffmpeg` + `ffprobe`) + synthetic dry run | **`PASS`** |
| **Step 3** | Create `%USERPROFILE%\.wslconfig` RAM/swap cap + start Docker Desktop + inspect existing containers | **`NOT REQUIRED`** *(pilot)* |
| **Step 4** | Deploy pinned **localhost-only (`127.0.0.1:8080`)** self-hosted CVAT | **`NOT REQUIRED`** *(pilot)* |
| **Step 5** | Replace CVAT smoke test with **Phase 8.2.11 zero-Docker offline annotator + isolated evaluator** synthetic & Chromium smoke test suite | **`PASS`** |
| **Step 6** | Legal/consent/safety/scope/site approvals (`G1`, `G2`, `G6`, `G7`) + `VC-03`/`VC-04` manual checks before recording any real worker/site | **`BLOCKED`** *(manual checkpoint)* |

---

## 3. Docker Desktop, WSL2 & Localhost-Only CVAT Prerequisites — **`NOT REQUIRED` For Pilot**

> **Decision (Phase 8.2.11):** **Docker Desktop**, **WSL2 `.wslconfig` tuning**, and **self-hosted CVAT** are **marked `NOT REQUIRED`** for the current 6–8 clip pilot. SafeSite AI runs natively on Windows (`backend/.venv` + `Gyan.FFmpeg 9.1` + `VeraCrypt 1.26.31` + stdlib offline annotator `< 100 MB` RAM). Revisit Docker/CVAT *only* if scaling later to a multi-annotator `25–40+` clip benchmark.

| Component | Pilot Status | Measured Host State (`2026-12-24`) | Notes |
|---|:---:|---|---|
| **Docker Desktop** | **`NOT REQUIRED`** | Installed (`4.103.0.249122`), stopped (`PIPE_EXISTS=False`) | Leave stopped; not needed to run SafeSite AI or pilot eval. |
| **WSL2 `.wslconfig`** | **`NOT REQUIRED`** | `WSLCONFIG_EXISTS=False`; `docker-desktop` `v2` `Stopped` | Avoids `5–6 GB` VM RAM overhead on `15.69 GB` host (`4.91 GB` free). |
| **Self-Hosted CVAT** | **`NOT REQUIRED`** | `CVAT_DIR_EXISTS=False` | Replaced by zero-install `training/dataset_prep/local_annotator.py` + `annotator_ui.html`. |
| **Host Disk (`C:\`) & CPU** | **`PASS`** | **`321.83 GB` free** / `475.27 GB`; `i5-1235U` (`10C / 12T`) | Ample headroom for native Python + `V:\` (`15 GiB`) + `W:\` (`500 MiB`). |

---

## 4. Pending Consent, Privacy, Security, Licensing & Safety Approvals

1. **Legal review of consent & authorization forms (`G1` — Blocker for filming):** Lawyer/DPO/IRB approval of Site-Owner Authorization and Worker Informed Consent (jurisdiction-specific e.g. DPDP Act 2023 / GDPR, withdrawal SLA, academic vs. commercial terms).
2. **Project scope freeze (`G6` — Medium):** Formal decision on **academic-only** vs. **commercial** deployment (determines **`best.pt` / Ultralytics `AGPL-3.0`** Enterprise License need and any future `CC BY-NC` dataset eligibility like `CMOT`).
3. **Safety-supervisor sign-off (`G2` — Blocker for filming):** Per-site signed 9-point checklist approving an inactive, barricaded staging zone for any `no_helmet`/`no_vest` recording.
4. **Host `C:` Device Encryption check (`ENC-02` / `VC-04` — Security):** User checks Windows *Settings → Privacy & security → Device encryption* (or elevated `manage-bde -status C:`) **before** storing unencrypted pilot frames inside Docker/WSL2 CVAT volumes.
5. **Vault GUI attestations (`VC-03` — Minor):** Next time `V:` and `W:` are mounted, visually verify VeraCrypt *Volume Properties* (`AES`, `HMAC-SHA-512`) and confirm two distinct passwords were used. *(Also optionally back up VeraCrypt volume headers offline into an encrypted record and delete the two harmless Phase 8.2.9E dummy text files once desired.)*
6. **Optional `clip08` (`Wikimedia Commons`, `CC BY-SA 3.0`) decision:** Requires separate approval if desired as a 1-scene public smoke-test clip (annotated fresh in local CVAT; **never** using `Mariiiiiiiia` XML or Pexels clips!).

---

## 5. Consolidated Task Status Matrix

### Completed (`PASS`)
- Full SafeSite AI Phases 1–5, 6.7 (isolated workers), 7 (hardening + deployment docs), 8.1 (`17/17` Playwright).
- Phase 8.2 dataset-prep toolkit (`9/9` pytest + Ruff) + `Construction-PPE` recovery (`1,000` ref imgs).
- Phase 8.2.1 `VincentGOURBIN` audit (`REJECTED`), Phase 8.2.2 22-dataset discovery, Phase 8.2.3 `C01` license verification (`CONDITIONAL`), Phase 8.2.4 acquisition strategy (`V01`).
- Phase 8.2.5 draft templates, privacy/safety checklist & dual annotation schema.
- Phase 8.2.6–8.2.9F infrastructure, host, OneDrive, and BitLocker-vs-VeraCrypt audits.
- Phase 8.2.9B/E `VeraCrypt 1.26.31` + `pilot_vault.vc` (`15 GiB`) + `consents_vault.vc` (`500 MiB`) + SHA-256 persistence & safe dismounts.
- Phase 8.2.10 `Gyan.FFmpeg 9.1` (`ffmpeg` + `ffprobe`) install + synthetic strict-strip & H.264/OpenCV dry run.
- Phase 8.2.11 zero-Docker offline annotator, UI, isolated pilot evaluator, synthetic tests (`17/17` Pytest, Ruff `0`), Playwright Chromium smoke check (`9/9` PASS after 3 UI fixes), Git hygiene check (`0` tracked `.env`/`.vc`/`*.pt`/`dataset_work`), and Phase 8.2.5 draft storage-path cleanup (`V:\pilot_eval\` / `W:\`). See [SAFESITE_AI_PROJECT_COMPLETION_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/SAFESITE_AI_PROJECT_COMPLETION_REPORT.md).

### Pending (Ready to Execute Once Approved)
1. **Manual checks (10 min):** Check Windows *Settings → Device encryption* (`C:`) + visually confirm VeraCrypt *Volume Properties* (`AES`, `HMAC-SHA-512`) and distinct-password attestation on next mount.
2. **Documentation polish:** Refresh root `README.md` (currently stops at Phase 5/6) + confirm release/demo decision (`academic` vs `commercial` `AGPL-3.0` handling).
3. **Post-pilot model improvement (optional Phase 8.3+):** Fine-tune/retrain `best.pt` *only* if pilot exposes severe recall/FP defects (e.g., add `unseen`/abstention handling to `ppe_validator.py` if absence-fallback causes excessive FPs).

### Marked `NOT REQUIRED` For Pilot
- **Docker Desktop**, **WSL2 `.wslconfig` tuning**, and **self-hosted CVAT** (replaced by zero-Docker Phase 8.2.11 offline annotator + isolated vision-worker evaluator).

### Blocked (Waiting on External Approvals / Real Media)
- **Consented pilot filming (`G1`, `G2`, `G7`):** Needs legal/IRB approval of draft consent forms, site recruitment (`≥ 3` sites), signed site-owner authorizations, signed worker consents, and signed safety-supervisor checklists.
- **Phase 6.8 / 8.2.x Real-Media Validation:** Blocked until consented pilot footage is recorded, ingested (`ffmpeg` strict strip → `V:\`), and dual-annotated locally in CVAT.
- **Statistically strong benchmark (25–40 clips, 8–12 sites):** Long-horizon milestone beyond the 6–8 clip pilot.
- **External public shortcuts remain blocked/banned:** `VincentGOURBIN` (`REJECTED`), `C01` (`CONDITIONAL — EVIDENCE MISSING`, Pexels + unlicensed XML), `clip06` (`EXCLUDED`), `SFCHD` (no license + chemical-plant domain), `CMOT` (`CC BY-NC 4.0`, missing vest/no-vest).

---

## 6. Estimated Remaining Work & Time

| Workstream | Active Hands-On Effort | Calendar Lead Time | Owner / Dependency |
|---|---:|---:|---|
| 1. Host Device-Encryption check + Vault GUI properties | `10 min` | Same day | User |
| 2. Phase 8.2.11 zero-Docker offline annotator + isolated evaluator + synthetic tests | `Done in Phase 8.2.11` | Same day | Agent |
| 3. Docker Desktop / WSL2 `.wslconfig` / CVAT | **`0 hrs` (`NOT REQUIRED`)** | — | Skipped for pilot |
| 4. Legal/IRB review of consent forms + scope freeze (`G1`, `G6`) | `2–4 hrs` | **`1–2 weeks`** *(external)* | Legal / advisor / user |
| 5. Partner site recruitment (`≥ 3` sites) + safety sign-offs (`G2`, `G7`) | `3–6 hrs` | **`1–3 weeks`** *(external)* | User / site owners |
| 6. Pilot recording (6–8 clips) + encrypted ingest (`ffmpeg` strict strip → `V:\`) | `3–5 hrs` | `1–3 days` | User + site supervisor |
| 7. Dual-pass offline annotation via `local_annotator.py` (`180–360` keyframes + QA) | `8–14 hrs` *(~1–2 hrs/clip + QA)* | `2–6 days` | User / reviewer |
| 8. Execute `run_pilot_eval.py` (approved real run) + pilot report + `README.md` update | `2–4 hrs` | `1 day` | Agent + user approval |
| **Total to Complete Pilot Evaluation** | **`~18–33 hrs`** | **`~2–5 weeks`** *(dominated by G1/G7 external lead time)* | — |
| *(Optional)* Statistically strong benchmark (`25–40` clips, `8–12` sites) | `+40–80 hrs` | `+4–8 weeks` | Multi-site expansion |
| *(Optional)* `ppe_validator.py` abstention fix / YOLO26n retraining + prod rollout | `+15–40 hrs` | `+1–3 weeks` | Post-pilot decision |

*(Tip: **Workstream 2–3** and **Workstream 4–5** can run in parallel so CVAT is smoke-tested before filming begins!)*

---

## 7. Non-Modification Confirmation
- Zero software installed (no Docker/WSL/CVAT changes made).
- Zero containers started or configured; zero `.wslconfig` created.
- Zero real footage processed; zero MongoDB, `.env`, datasets, application code, `best.pt`, or VeraCrypt vault modifications.

**STOP GATE:** All non-blocked engineering, synthetic testing, browser smoke verification, and documentation tasks are **`PASS`**. Next gate (manual checkpoint) before Stages 5–7 real pilot dataset preparation and `best.pt` evaluation: complete `G1` (legal/IRB consent forms), `G2` (signed worker consents + safety-supervisor sign-off), `G6` (academic vs. commercial scope freeze), `G7` (≥3 partner sites), `VC-03` (VeraCrypt GUI `AES`/`HMAC-SHA-512` + distinct passwords), and `VC-04` (host `C:` Device Encryption check).
