# SafeSite AI — Phase 8.2.11: Zero-Docker Pilot Annotation & Evaluation Tools

**Date:** 2026-12-24  
**Scope:** Implementation and synthetic-only verification of the zero-Docker, zero-new-install offline keyframe annotator and isolated pilot evaluation runner.  
**Status:** **Synthetic Tooling + Browser Smoke Verification `PASS` | Real Pilot Evaluation `BLOCKED` (pending `G1`, `G2`, `G6`, `G7`, `VC-03`, `VC-04`)**

> [!IMPORTANT]
> No real worker footage, PII, or `best.pt` inference was executed in Phase 8.2.11.  
> No Docker, WSL2 configuration, CVAT, or new system/Python packages were installed.  
> `backend/app/`, `frontend/`, `backend/requirements.txt`, `backend/.env`, MongoDB, `training/dataset_work/`, `best.pt`, and VeraCrypt containers (`V:\`, `W:\`) were not modified.

---

## 1. Six Approved File Changes

| # | File | Action | Purpose |
|---|---|---|---|
| 1 | `SAFESITE_AI_MASTER_COMPLETION_ROADMAP.md` | Updated | Marked Docker Desktop, WSL2 `.wslconfig`, and CVAT as `NOT REQUIRED` for the current pilot; documented zero-Docker Phase 8.2.11 workflow. |
| 2 | `training/dataset_prep/local_annotator.py` | Created | Stdlib-only localhost (`127.0.0.1`) HTTP server with vault-root containment, path-traversal protection, CSP/nosniff/no-store headers, 5-class YOLO atomic writes, immediate `validate_yolo_label_file()` checks, PII rejection, and QA queue filtering. |
| 3 | `training/dataset_prep/annotator_ui.html` | Created | Self-contained offline dark-navy / white / safety-orange canvas annotator UI (zero CDN, zero external URLs) supporting 5-class drawing, `track_id`, `helmet_state`/`vest_state` (`worn`/`not_worn`/`unseen`), `distance_bin`, `hard_negative`, review status, copy-previous-boxes, undo, QA filters, and keyboard shortcuts. |
| 4 | `training/dataset_prep/run_pilot_eval.py` | Created | Isolated pilot evaluator reusing Phase 6.7 `VisionWorkerClient` and Phase 3 `evaluate_worker_ppe`, `evaluate_frame_rules`, and `TemporalIncidentValidator` without importing `torch`, `ultralytics`, `faiss`, `sentence_transformers`, `pymongo`, or `fastapi`. |
| 5 | `training/dataset_prep/test_phase8211_tools.py` | Created | 8 synthetic-only tests using `tmp_path`, synthetic OpenCV frames/videos, and mock worker responses covering security guards, HTTP headers, traversal blocking, round-trips, metrics math, leak gates, sanitized env, and forbidden-module checks. |
| 6 | `training/dataset_prep/PHASE_8211_ZERO_DOCKER_PILOT_TOOLS.md` | Created | This implementation and verification report. |

---

## 2. Verified Reused Interfaces (Zero Duplication)

- **Worker IPC (`backend/app/workers/clients.py`):**
  - `VisionWorkerClient(cwd, model_path, confidence_threshold, iou_threshold, tracker, default_imgsz, approved_dirs)`
  - `detect_image(image_path=..., confidence_threshold=...)`
  - `process_video(video_path=..., frame_interval=..., confidence_threshold=..., enable_tracking=True)`
  - `shutdown()` called in `finally:`
  - Verified `build_sanitized_worker_env()` in `backend/app/workers/protocol.py` strips `MONGODB_URI`, `JWT_SECRET_KEY`, `CAMERA_ENCRYPTION_KEY`, `GROQ_API_KEY`, and `ADMIN_BOOTSTRAP_PASSWORD` and raises on `KMP_DUPLICATE_LIB_OK`.
- **Safety Validation & Rules:**
  - `evaluate_worker_ppe(detections, capabilities, min_confidence=...)` (`backend/app/safety/ppe_validator.py`)
  - Exact absence-fallback detection via `WorkerPPEStatus.notes` substrings:
    - `"No helmet detected in worker head region."`
    - `"No reflective vest detected in worker torso region."`
  - `evaluate_frame_rules(...)` and `TemporalIncidentValidator(temporal_window_frames=..., cooldown_seconds=...)` (`backend/app/safety/rule_engine.py`)
- **Dataset-Prep Schema & Guards:**
  - Target 5-class IDs matching `best.pt`: `0: helmet`, `2: vest`, `5: Person`, `6: no_helmet`, `11: no_vest` (`training/dataset_prep/schema.py`).
  - `validate_yolo_label_file()` (`training/dataset_prep/annotations.py`).
  - `compute_sha256()`, `compute_dhash_variants()`, `best_variant_hamming()` (`training/dataset_prep/hashing.py`).

---

## 3. Intended Mounted Vault (`V:\`) Directory Layout (Not Yet Populated)

```text
V:\pilot_eval\
  clips_manifest.csv        # clip_id,site_id,split_role,video_rel_path,fps,keyframes_dir,labels_dir,meta_dir
  videos\
    <clip_id>.mp4           # audio-stripped, metadata-cleared via Gyan.FFmpeg 9.1
  images\
    <clip_id>\
      <frame_stem>.jpg
  labels\
    <clip_id>\
      <frame_stem>.txt      # 5-class YOLO format (IDs 0, 2, 5, 6, 11)
  meta\
    <clip_id>\
      <frame_stem>.json     # track_id, helmet_state, vest_state, distance_bin, hard_negative, review_status
  reports\
    pilot_eval_report.json
    pilot_eval_report.md
```

---

## 4. Command Reference (For Future Approved Pilot Run Only)

1. **Strict audio/metadata strip (Gyan.FFmpeg 9.1, already installed outside `.venv`):**
   ```powershell
   ffmpeg -i <raw_input.mp4> -an -map_metadata -1 -map_chapters -1 -c:v copy -fflags +bitexact -flags:v +bitexact -movflags +faststart V:\pilot_eval\videos\<clip_id>.mp4
   ```
2. **Launch offline annotator (strictly `127.0.0.1` + mounted `V:\`):**
   ```powershell
   backend\.venv\Scripts\python.exe training\dataset_prep\local_annotator.py --vault-root V:\pilot_eval --host 127.0.0.1 --port 8765
   ```
3. **Run leak-gated pilot evaluation (only after approvals `G1`/`G2`/`G6`/`G7` clear):**
   ```powershell
   backend\.venv\Scripts\python.exe training\dataset_prep\run_pilot_eval.py `
     --vault-root V:\pilot_eval `
     --manifest V:\pilot_eval\clips_manifest.csv `
     --output-dir V:\pilot_eval\reports `
     --ref-hashes-csv training\dataset_work\reference_train\reference_train_hashes.csv `
     --run-real-worker
   ```
   *(Do **not** combine `--run-real-worker` with `--allow-synthetic-test` — rejected by CLI with exit code `2`.)*

---

## 5. Security & Data-Integrity Controls Implemented

- **Loopback-only binding:** `local_annotator.py` rejects any `--host` other than `127.0.0.1`, validates `Host` headers against `127.0.0.1`, and rejects cross-origin `POST` requests with HTTP `403`.
- **HTTP hardening headers:** `Content-Security-Policy` (`default-src 'self'; ...; frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
- **Vault & repository isolation:** Both tools reject repository paths, `OneDrive`-synced directories, and non-`V:\` Windows paths unless `--allow-synthetic-test` is explicitly set. `run_pilot_eval.py` also validates the target `output_dir` ancestor *before* calling `mkdir`.
- **Path-traversal protection:** `resolve_contained_file()` rejects `..`, leading `/`, Windows drive letters, null bytes, unsupported extensions, and symlink escapes. `_contains_traversal_text()` additionally blocks traversal sequences in both URL paths and query parameter values.
- **No PII in sidecar JSON:** Rejects email-like strings in `annotator_id`, `reviewer_id`, and `notes`, clamps field lengths, and strips control characters.
- **Atomic writes & validation:** Writes `.txt` and `.json` files via temp-file + `fsync` + `os.replace`, immediately validating YOLO output with `validate_yolo_label_file()`.
- **Pre-evaluation leak gate:** `check_split_and_ref_leaks()` fails closed if any `site_id` appears in both `dev` and `test`, if duplicate `clip_id` entries exist, or if any keyframe matches a reference-train SHA-256 or dHash variant (including cropped/flipped).
- **Zero forbidden library imports:** Confirmed `torch`, `ultralytics`, `faiss`, `sentence_transformers`, `pymongo`, and `fastapi` are absent from `sys.modules` after executing `local_annotator` and `run_pilot_eval` with a mock worker.

---

## 6. Metrics Computed by `run_pilot_eval.py` (DEV / TEST Strictly Separated)

- **5-class keyframe detection (`IoU >= 0.50`):** per-class GT/Pred/TP/FP/FN, Precision, Recall, F1, 95% Wilson score CI, VOC/COCO all-point interpolated AP50, and mAP50 (over classes with GT > 0).
- **End-to-end video pipeline:**
  - `Person` detection P/R/F1 at `IoU >= 0.30` and `IoU >= 0.50` (with 95% Wilson CIs).
  - `helmet` and `vest` `worn`/`not_worn` outcomes split explicitly between `explicit` `no_*` detections and `fallback` absence-rule violations.
  - `unseen` false-positive violation count and rate (split `explicit` vs `fallback`) with 95% Wilson CI.
  - ByteTrack `track_count_ratio`, `id_switches` (IDSW), and `fragmentations` (FRAG).
  - Temporal `raw_candidate_count`, `confirmed_alert_count`, `suppressed_by_cooldown_est` (computed via exact `hits >= required_hits` mirror of `TemporalIncidentValidator`), `raw_flip_rate`, and `alert_latency_mean_s`.
  - Per-frame inference and wall latency (`ms_per_frame_mean`, keyframe `p50`/`p95`).

---

## 7. Verification Results (Actual Run — 2026-12-24)

Initial run surfaced 36 Ruff findings (all resolved) and 2 test failures (both resolved):
1. `validate_vault_root()` checked `OneDrive` before `repository` (reordered so repository paths emit the specific `"repository"` error first).
2. `_contains_traversal_text()` checked URL path segments but not query parameter values (extended to inspect query values as well).
3. `test_phase8211_tools.py` switched to package imports (`from training.dataset_prep import ...`) matching `test_dataset_prep.py`, and direct-script fallback blocks in `local_annotator.py` / `run_pilot_eval.py` were updated accordingly.

Final verified command results:

| Check | Command | Result | Status |
|---|---|---|---|
| Ruff lint | `backend\.venv\Scripts\ruff.exe check training/dataset_prep` | `All checks passed!` (`RUFF_EXIT=0`) | **PASS** |
| Pytest suite | `backend\.venv\Scripts\pytest.exe training/dataset_prep/test_phase8211_tools.py training/dataset_prep/test_dataset_prep.py -q` | `17 passed in 4.81s` (`8` new Phase 8.2.11 + `9` existing dataset-prep; `PYTEST_EXIT=0`) | **PASS** |
| Annotator CLI | `backend\.venv\Scripts\python.exe training/dataset_prep/local_annotator.py --help` | `ANNOT_HELP_EXIT=0` | **PASS** |
| Eval runner CLI | `backend\.venv\Scripts\python.exe training/dataset_prep/run_pilot_eval.py --help` | `EVAL_HELP_EXIT=0` | **PASS** |
| `best.pt` SHA-256 | `Get-FileHash -Algorithm SHA256 backend\storage\models\best.pt` | `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` (unchanged) | **PASS** |
| Vault mount state | `Test-Path V:\` / `Test-Path W:\` | `V_EXISTS=False`, `W_EXISTS=False` (safely dismounted) | **PASS** |

---

## 8. Final Verdict Table

| Area | Status | Notes |
|---|---|---|
| Zero-Docker roadmap update | **PASS** | Docker, WSL2 `.wslconfig`, and CVAT marked `NOT REQUIRED` for current pilot. |
| Offline annotator & UI (`local_annotator.py`, `annotator_ui.html`) | **PASS** | Synthetic & loopback security verified; zero external URLs or new dependencies. |
| Isolated pilot eval script (`run_pilot_eval.py`) | **PASS** | Mock-worker, leak-gate, metrics math, and worker-env sanitization verified. |
| Existing dataset-prep regression suite | **PASS** | `9/9` existing tests pass alongside `8/8` new Phase 8.2.11 tests (`17/17`). |
| Ruff check (`training/dataset_prep`) | **PASS** | Zero errors. |
| Real pilot video ingestion, annotation & `best.pt` evaluation | **BLOCKED** | Blocked pending legal approval of draft forms (`G1`), safety-supervisor sign-off & worker consents (`G2`), scope freeze (`G6`), ≥3 partner sites (`G7`), VeraCrypt GUI cipher/PRF + distinct-password attestation (`VC-03`), and host `C:` Device Encryption check (`VC-04`). |

---

## 9. Post-Implementation Browser Smoke Verification & Read-Only Readiness Audit (`2026-12-24`)

### 9.1 Browser Smoke Verification (`annotator_ui.html` — Synthetic Vault Only)
- **Interactive `chrome_devtools` MCP (`browser` subagent):** **`BLOCKED`** (`ENOENT` on `...\Google\Chrome\User Data\DevToolsActivePort` — Chrome remote debugging not enabled).
- **Playwright Chromium (`chromium-1260`, already installed, zero new installs):** **`PASS` (`9/9` checks)** after fixing 3 defects solely in `training/dataset_prep/annotator_ui.html` (`local_annotator.py` unchanged):
  1. Added 8-handle (`nw/n/ne/e/se/s/sw/w`) box resizing with cursors, `pushUndo()`, normalized `[0, 1]` clamping, and `Person.bbox_norm` sync.
  2. Fixed `.row-2` right-inspector horizontal clipping (`inspScrollOverflow = 0`, `overflow: []`).
  3. Preserved save confirmation banner (`Saved & validated (2 boxes)` / `Saved & validated (1 box)`) across post-save refresh with proper singular/plural wording.
  4. Added two-pass label drawing so the selected box's tag stays on top.
- **Network/console cleanliness:** `35/35` requests strictly to `http://127.0.0.1:8777`; `0` external requests, `0` console/page/HTTP errors.
- **Post-fix regression checks:** `ruff check training/dataset_prep` = `All checks passed!` (`exit 0`); `pytest test_phase8211_tools.py test_dataset_prep.py -q` = **`17 passed in 2.08s`** (`exit 0`).

### 9.2 Read-Only Pilot-Readiness Audit (`G1`–`G7`, `VC-03`, `VC-04`)
- **Harmonized Gate Status:**
  - `G1` (legal/IRB approval of draft forms): **`BLOCKED`**
  - `G2` (signed worker consents & safety-supervisor inactive-staging checklists): **`BLOCKED`**
  - `G3` (encrypted non-OneDrive storage): Containers **`PASS`** (`V:\`/`W:\` dismounted, `C:\SafeSite_Local_Data\` outside OneDrive); `VC-03` (`AES`/`HMAC-SHA-512` GUI check + distinct-password attestation) **`BLOCKED`**; `VC-04` (host `C:` Device Encryption check) **`BLOCKED`**
  - `G4` (offline annotation/eval tooling): **`PASS`** (zero-Docker Phase 8.2.11)
  - `G5` (`ffmpeg`/`ffprobe` tooling): **`PASS`** (`Gyan.FFmpeg 9.1`)
  - `G6` (academic vs. commercial scope freeze / `AGPL-3.0`): **`BLOCKED`**
  - `G7` (≥3 partner construction sites recruited): **`BLOCKED`**
- **Note on `suppressed_by_cooldown_est`:** Retains `_est` suffix for schema continuity though computed via an exact mirror of `TemporalIncidentValidator`'s `hits >= required_hits` counter.
- **Draft path cleanup:** Stale `training/dataset_work/consented_pilot_private/` references in `PHASE_825_CONSENT_TEMPLATES.md` and `PHASE_825_PRIVACY_AND_SAFETY_CHECKLIST.md` updated to `V:\pilot_eval\` / `W:\`.
