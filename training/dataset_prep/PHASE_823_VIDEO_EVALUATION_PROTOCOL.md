# SafeSite AI — Phase 8.2.3 C01 Video Evaluation Protocol

**Target dataset:** `Mariiiiiiiia/construction-site-ppe` — **7 clips only** (`clip01`–`clip05`, `clip07`, `clip08`).  
**Hard exclusion:** **`clip06_delhi_scaffolding` (`DEV`) is excluded entirely** (unverified Dailymotion license).  
**Status:** **PLAN ONLY — DO NOT EXECUTE** until licensing decision upgrades from `CONDITIONAL — EVIDENCE MISSING` to `APPROVED FOR SEVEN-CLIP DOWNLOAD` (see [PHASE_823_C01_LICENSE_VERIFICATION.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_823_C01_LICENSE_VERIFICATION.md)).

> [!IMPORTANT]
> **NO Five-Class PPE Bounding-Box mAP Claims:**  
> `C01` provides **person bounding boxes + mutable track-level attributes** (`helmet`, `vest`, `gloves` ∈ `{worn, not_worn, unseen}`), **NOT** independent ground-truth bounding boxes for `helmet`, `no_helmet`, `vest`, or `no_vest`. Consequently, this protocol evaluates **end-to-end SafeSite AI video-pipeline performance** (person detection, ByteTrack tracking, per-person PPE state classification, temporal smoothing, and false-positive rate on `unseen` regions) — **never** standalone 5-class PPE bounding-box mAP!

---

## 1. Strict Split Separation (DEV vs. TEST)

Because frames inside a single 25 fps clip are highly correlated, **split isolation is strictly at the clip/scene level** (zero cross-clip frame mixing, zero tuning on `TEST`):

| Split | Clip ID | Duration | Total Frames (`25 fps`) | Sampled Frames (`1 fps` repo ref) | GT Tracks | Key Evaluation Conditions |
|---|---|---:|---:|---:|---:|---|
| **`DEV`** *(tuning & ablations)* | `clip01_brickwork_no_ppe` | 16.0 s | 401 | 17 | 2 | Brickwork, bends/occlusions, no helmet & no vest |
| **`DEV`** | `clip02_rebar_elevated` | 14.7 s | 368 | 15 | 5 | Static rebar deck, yellow helmets + orange vests (compliant) |
| **`DEV`** | `clip03_roof_crane_view` | 14.8 s | 370 | 15 | 2 | High-angle crane-like roof framing, compliant |
| **`DEV`** | `clip04_night_concrete` | 18.0 s | 450 | 18 | 3 | Nighttime lighting at concrete mixer, no helmet & no vest |
| **`DEV`** | `clip05_scaffolding_no_ppe` | 15.6 s | 391 | 16 | 1 | Bright daylight scaffolding, no helmet & no vest |
| **`TEST`** *(locked final hold-out)* | `clip07_concrete_crew` | 30.0 s | 751 | 31 | 27 | Dense concrete-pouring crew (11–13 visible), mixed PPE, heavy occlusion (`source="manual"`) |
| **`TEST`** *(locked final hold-out)* | `clip08_mdina_ditch` | 21.3 s | 533 | 22 | 6 | Static top-down CCTV ditch, mini-excavator, vests **without helmets** (`source="file"` — QA check needed) |
| **Totals** | **7 clips (`5 DEV` / `2 TEST`)** | **130.4 s** | **3,264** | **134** | **46** | *`clip06` excluded (`38.0 s`, `1` track removed)* |

- **Rule:** Select any confidence/temporal threshold adjustments **only on `DEV` (`clip01`–`clip05`)**. Run **`TEST` (`clip07`–`clip08`) once** with locked parameters and report `DEV` and `TEST` **separately** (never pool them into one headline number).
- **Effective independent sample size:** **7 scenes** (`5` dev, `2` test). Report **per-clip tables** and warn readers against generalizing from `n = 2` test scenes.

---

## 2. SafeSite AI Pipeline Parameters Under Test

Verified from `backend/app/core/config.py`, `backend/app/vision/detector.py`, `backend/app/vision/tracker.py`, `backend/app/safety/ppe_validator.py`, and `backend/app/safety/rule_engine.py`:

| Parameter | Default Value | Impact on `C01` Clips |
|---|---|---|
| `worker_yolo_imgsz` | `640` | Downscales `1280×720` (`16:9`) → `640×360` letterbox; measure small-head recall in `clip07`/`clip08`! |
| `yolo_confidence_threshold` | `0.35` | Single-frame filter for `Person`, `helmet`, `no_helmet`, `vest`, `no_vest` |
| `yolo_iou_threshold` | `0.45` | NMS threshold — watch dense occlusions in `clip07_concrete_crew` |
| `yolo_tracker` | `bytetrack.yaml` | Temporary visual track IDs (NOT employee identity!) |
| `video_frame_interval` | `5` | At `25 fps` → **5 sampled fps** (`0.2 s`/step); also evaluate at `interval=25` (`1 fps`) to match `C01` `frames/` reference |
| `ppe_temporal_window_frames` | `3` | At `5 fps` → **0.6 s** consecutive hit window; counter resets to `0` on **any** single missed frame! |
| `incident_dedup_cooldown_seconds` | `30.0` | **Exceeds duration of 6 of 7 clips** (`14.7–21.3 s`); expect at most `1` emitted incident per track/event per clip |
| `tracker_max_missing_frames` | `15` | At `5 fps` → **3.0 s** occlusion persistence before pruning track ID |
| `ppe_validator` head / torso bands | Head: top `40%`; Torso: `20%–80%`; `min_containment=0.25` | Check mismatch on crouching/bending workers (`clip01`, `clip08`) and high-angle foreshortening (`clip03`, `clip08`) |

> [!WARNING]
> **Known False-Positive Mechanism to Measure Explicitly:**  
> In `backend/app/safety/ppe_validator.py`, when `supports_helmet=True` (or `supports_vest=True`) and **neither** a positive (`helmet`/`vest`) **nor** explicit negative (`no_helmet`/`no_vest`) box overlaps the head/torso region, the validator **falls back to `"violation"` using `worker.confidence`**. On frames labeled **`unseen`** in `C01` (occluded head/torso, worker facing away, cropped edge), this fallback can generate false-positive violations — measure its exact rate separately!

---

## 3. CVAT XML Parsing & Ground-Truth Alignment Rules

From verified `annotations/clip07_concrete_crew.xml` & `clip08_mdina_ditch.xml` headers:
- **Schema:** CVAT for video `1.1`, `1280×720`, `<track id="..." label="person">`, `<box frame="..." outside="0|1" occluded="0|1" xtl ytl xbr ybr>`, mutable attributes `helmet`, `vest`, `gloves` ∈ `{worn, not_worn, unseen}`.
- **Class scope:** Evaluate **`helmet`** and **`vest`** only. **Ignore `gloves`** during SafeSite AI Phase 3 PPE validation (SafeSite AI's `ppe_validator.py` evaluates helmet and vest only — do not conflate with gloves).
- **Skip frames:** Ignore boxes with `outside="1"`.
- **Track matching:** Match predicted ByteTrack `Person` boxes to GT `person` boxes per sampled frame via Hungarian assignment (`scipy.optimize.linear_sum_assignment` or greedy IoU fallback) at **`IoU ≥ 0.30`** (matching `C01`'s `docs/annotation_guide.md`, since CVAT keyframe boxes are coarse!) AND report sensitivity at **`IoU ≥ 0.50`**.
- **Pre-evaluation deduplication:** Extract 1 fps keyframes and run SHA-256 + 64-bit dHash (+ flip) against `training/dataset_work/reference_train/extracted/construction-ppe/` (`1,000` images) to confirm zero training overlap.
- **Run strictly through the Phase 6.7 isolated vision worker** (never inside the FastAPI process; no `KMP_DUPLICATE_LIB_OK`; zero writes to MongoDB, production FAISS, or `backend/storage/evidence/`).
- **Note on `clip08` (`source="file"`):** Before locking `TEST` metrics, visually spot-check `clip08` keyframes for pre-annotation label errors (no modifications to ground truth without logging an explicit errata file).

---

## 4. Required Metrics & Reporting Dimensions

### 4.1 Person Detection (per clip & split)
- Precision, Recall, and F1 at **`IoU ≥ 0.30`** and **`IoU ≥ 0.50`** across sampled frames (plus total matched, missed/FN, and spurious/FP boxes).
- Mean / median `Person` detection confidence for TP vs. FP.
- Small-person breakdown (e.g., GT height `< 120 px` vs. `≥ 120 px`).

### 4.2 Helmet & Vest Attribute Evaluation (`worn` / `not_worn` / `unseen`)
Map SafeSite AI outputs onto ground-truth track attributes separately for **helmet** and **vest**:
- **Evaluated on `worn` + `not_worn` frames only (primary 2×2 confusion matrix per item):**
  - `TP`: GT `not_worn` → predicted `violation`
  - `FN`: GT `not_worn` → predicted `compliant` (missed violation)
  - `FP`: GT `worn` → predicted `violation` (false alarm)
  - `TN`: GT `worn` → predicted `compliant`
  - Report: Precision, Recall, F1, Specificity, Balanced Accuracy, **and explicit `explicit_no_ppe_box` vs. `absence_fallback` breakdown**!
- **Evaluated separately on `unseen` frames (ambiguity robustness):**
  - SafeSite AI currently has **no `"unseen"` / `"uncertain"` state** in `PPECheckStatus = Literal["compliant", "violation", "unsupported"]`.
  - Report exact fraction of `unseen` GT frames predicted as **`violation`** (false-alarm risk under occlusion!) vs. **`compliant`**.
- **Do NOT compute** `mAP50` or `mAP50-95` for `helmet`, `no_helmet`, `vest`, or `no_vest` bounding boxes!

### 4.3 ByteTrack Identity Tracking
- **Track count ratio:** predicted unique `track_id`s ÷ GT tracks (46 total across 7 clips; target ≈ `1.0`).
- **ID switches (IDSW):** count of frames where a GT track changes matched ByteTrack `track_id` (especially during `clip07` dense occlusions and `clip01` bending).
- **Fragmentation (FRAG):** count of interruptions per GT track where matched detection disappears and returns.
- **Track coverage:** fraction of visible GT frames receiving a matched prediction with non-null `track_id`.

### 4.4 Temporal Consistency & Alert Engine (`TemporalIncidentValidator`)
- **Frame-to-frame flip rate:** fraction of consecutive sampled-frame pairs where a matched track's raw `ppe_validator` status flips (`compliant ↔ violation`), compared before vs. after `ppe_temporal_window_frames = 3`.
- **Alert confirmation latency (s):** elapsed video time from first GT `not_worn` frame on a track to first confirmed incident emitted by `TemporalIncidentValidator`.
- **Spurious alert rate:** count of confirmed `MISSING_HELMET` / `MISSING_REFLECTIVE_JACKET` alerts fired on tracks whose GT state is `worn` (or `unseen`) throughout the confirmation window.
- **Deduplication check:** confirm at most `1` alert per `(clip, event_type, track_id)` within the `30.0 s` cooldown window (flag any duplicate caused by ByteTrack ID switches!).

### 4.5 Confidence Calibration & False-Positive Audit
- Confidence distribution (`min`, `median`, `p90`, `max`) separated by `TP` vs. `FP` and by trigger type (explicit `no_helmet`/`no_vest` box vs. absence fallback).
- CPU inference latency per sampled frame (`ms/frame`, `p50`, `p95`, total wall time per clip) via the isolated YOLO26n vision worker (`imgsz=640`).
- Save visual failure-case crops **only** to a gitignored local folder (`training/dataset_work/c01_eval_private/`) — **never** publish identifiable Pexels worker crops marked `"VIOLATION"`.

### 4.6 Scene-Level & Split-Level Reporting Structure
Report results in **three non-merged tables**:
1. **Per-clip table** (`clip01`–`clip05`, `clip07`, `clip08` individually — zero hidden averaging across easy/hard scenes!).
2. **`DEV` aggregate (`clip01`–`clip05`)** — labeled *"tuning split"*.
3. **`TEST` aggregate (`clip07`, `clip08`)** — labeled *"locked hold-out, `n = 2` camera scenes; indicative only"*.

Include an explicit **Limitations** box stating: `n = 7` scenes (`2` test), no standalone PPE box mAP, no `gloves` evaluation, Pexels clips vs. real fixed industrial CCTV domain differences, and absence of `unseen` abstention in `ppe_validator.py`.

---

## 5. Planned Output Directory (Post-Approval Only)

- Storage (gitignored): `training/dataset_work/c01_eval_private/` (raw 7 clips, stripped-PII XML copies, SHA-256 manifest, private error-inspection frames).
- Public-safe summary report (metrics only, no identifiable frames): `training/dataset_prep/PHASE_824_C01_VIDEO_EVAL_RESULTS.md`.
- Zero writes to `backend/storage/`, MongoDB, `training/dataset_work/reference_train/`, or `best.pt`.
