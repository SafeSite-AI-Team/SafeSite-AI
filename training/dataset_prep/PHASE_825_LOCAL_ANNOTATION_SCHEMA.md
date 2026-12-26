# SafeSite AI — Phase 8.2.5 Local Annotation Schema & Split Strategy

**Purpose:** Define an exact, dual-mode, fully offline annotation specification compatible with **both**:
1. SafeSite AI's end-to-end video pipeline (`ByteTrack` + `ppe_validator.py` + `TemporalIncidentValidator`), AND
2. Standalone 5-class YOLO bounding-box evaluation matching `best.pt` (`YOLO26n`, SHA-256 `6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`) and [schema.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/schema.py).

**Status:** Schema specification only — **no CVAT installed, no footage collected, no annotations created**.

---

## 1. Dual-Mode Local Annotation Schema

Every pilot clip (`20–45 s`, `25–30 fps`, `.mp4`, audio stripped) receives **two aligned annotation layers** exported from local self-hosted CVAT (`127.0.0.1` only):

### Layer A — Video Track Annotations (`CVAT for video 1.1` XML)
Evaluates **person detection, ByteTrack tracking continuity, temporal consistency, alert latency, and `unseen` false-positive rate**.

- **Label:** `person` (rectangle **Track**, `interpolation` mode; keyframe every `12–25` frames, adjust tighter during rapid bends/occlusions; set `outside=1` immediately when leaving frame and `occluded=1` when `≥ 50%` obscured).
- **CVAT Track ID:** Temporary sequential integer (`0, 1, 2, ...`) unique within one clip — represents **visual track continuity only**, **NOT** worker identity or name!
- **Timestamps:** Derived deterministically from `frame_index / clip_fps` (`timestamp_seconds`, rounded to 3 decimals) and recorded alongside `frame_index` in evaluation outputs.
- **Mutable `select` attributes on `person`:**

| Attribute | Allowed Values | Default | Strict Definition |
|---|---|---|---|
| `helmet` | `worn` \| `not_worn` \| `unseen` | `unseen` | **`worn`**: hard hat properly seated on head.<br>**`not_worn`**: head clearly visible without a hard hat (includes caps, beanies, hoodies, or helmet carried in hand / slung on belt).<br>**`unseen`**: head occluded, cropped, motion-blurred, `< ~12×12 px`, backlit, or angle prevents reliable human judgment. |
| `vest` | `worn` \| `not_worn` \| `unseen` | `unseen` | **`worn`**: high-visibility reflective vest/jacket worn on torso (if unfastened/open, flag `hard_negative=vest_open`).<br>**`not_worn`**: torso clearly visible wearing ordinary clothing (includes plain orange/yellow t-shirt or raincoat **without** reflective strips — flag `hard_negative=plain_hivis_color_shirt`).<br>**`unseen`**: torso occluded, cropped, `< ~20×20 px`, or obscured by equipment/harness so presence cannot be confirmed. |
| `distance_bin` | `near` \| `mid` \| `far` | `mid` | Person box height: `near` (`≥ 220 px`), `mid` (`100–219 px`), `far` (`< 100 px`) at `720p`/`1080p` (record native height!). |
| `hard_negative` | `none` \| `cap_or_beanie` \| `hoodie` \| `plain_hivis_color_shirt` \| `harness_only` \| `vest_open` \| `helmet_in_hand` | `none` | Optional diagnostic tag for error slicing (does not alter binary ground truth). |

- **Privacy rule for CVAT XML exports:** Use an opaque local CVAT username (e.g., `evaluator_local`) and placeholder non-personal email (e.g., `local@invalid.local`) so `<meta><job><owner>` contains **zero PII**!

### Layer B — Independent 5-Class Keyframe Bounding Boxes (`YOLO 1.1` `.txt`)
Extracted strictly at **`1 fps`** (every `25th` frame for `25 fps` clips, or `30th` for `30 fps` → ~`180–360` keyframes across 6–8 pilot clips) for **true standalone `best.pt` precision, recall, F1, and mAP50/50-95 evaluation**:

| `best.pt` Class ID | Exact Name | Box Extent Rule |
|---:|---|---|
| **`0`** | **`helmet`** | Tight box around the hard hat worn on a head. |
| **`2`** | **`vest`** | Tight box around the reflective vest/hi-vis jacket on the torso. |
| **`5`** | **`Person`** | Tight box around the full visible body (note capital **`P`**). |
| **`6`** | **`no_helmet`** | Tight box around the clearly visible exposed head (or cap/beanie/hoodie) lacking a hard hat. |
| **`11`** | **`no_vest`** | Tight box around the clearly visible upper torso lacking a reflective vest. |

- **Remaining 7 classes (`1: gloves`, `3: boots`, `4: goggles`, `7: no_goggle`, `8: no_gloves`, `9: no_boots`, `10: forklift`)** are **not** annotated or evaluated in this 5-class PPE pilot (preventing partial-label confusion).
- **Completeness rule:** Annotate **every** visible person in every keyframe (zero unlabeled background workers!). If a worker's head or torso is `unseen` (occluded/cropped/tiny), label `5: Person` **only** and omit the ambiguous PPE/`no_*` box — aligning verbatim with [ANNOTATION_GUIDELINES.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/ANNOTATION_GUIDELINES.md).
- **Validation:** Every exported `.txt` label file must pass `validate_yolo_label_file()` ([annotations.py](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/annotations.py)) with `0` errors.

---

## 2. Scene-Level Development / Test Split Strategy (Zero Leakage)

> **Golden rule:** Split strictly by **`site_id`** — **never** by frame, **never** by clip when two clips come from the same site, and **never** by randomly shuffling keyframes!

| Pilot Size | `DEV` Split *(threshold tuning & sanity)* | `TEST` Split *(locked final hold-out)* | Leakage Guarantee |
|---|---|---|---|
| **Minimum Pilot (3 sites, 6–8 clips)** | **1 site** (`2–3` clips, ~`2–3` min, ~`60–90` keyframes) | **2 sites** (`4–5` clips, ~`2–4` min, ~`120–180` keyframes) | Zero shared `site_id`, zero shared `camera_id`, zero shared workers across `DEV` and `TEST`. |
| **Expanded Pilot (4 sites, 8–10 clips)** | **1 site** (`2–3` clips) | **3 sites** (`6–7` clips) | Same strict `site_id` isolation. |
| **Full Benchmark (8–12 sites, 25–40 clips)** | **2–3 sites** (`~25%`) | **6–9 sites** (`~75%`) | Stratified across lighting/angle/occlusion by `site_id`. |

- **Additional leak checks (mandatory before evaluation):**
  1. **Cross-training check:** Run SHA-256 + 64-bit dHash (+ horizontal flip) against `training/dataset_work/reference_train/extracted/construction-ppe/` (`1,000` images) → assert `0` matches.
  2. **Within-pilot check:** Verify `DEV` and `TEST` share `0` `site_id`s, `0` `camera_id`s, `0` duplicate SHA-256s, and `0` same-worker-session clips.
  3. **If `clip08` (`Wikimedia Commons`, `CC BY-SA 3.0`) is added separately:** Assign `site_id = WIKI_MDINA_01` strictly to **`TEST` (or separate `"Public Smoke Clip"` row)** — if any additional Mdina clips are ever added, keep ALL of them under `WIKI_MDINA_01`!

---

## 3. Quality Assurance & Inter-Annotator Check

1. **Pass 1 (Primary Annotator):** Completes Layer A (`CVAT video 1.1 XML`) + Layer B (`1 fps` YOLO `.txt` keyframes) locally.
2. **Pass 2 (Independent Reviewer):** Reviews **100%** of `no_helmet`, `no_vest`, `unseen`, and `hard_negative` labels + random **20%** of compliant frames.
3. **Adjudication:** Resolve disagreements before freezing `TEST`. Record annotator/reviewer opaque IDs, review date, and agreement rate (`≥ 90%` label agreement on `worn`/`not_worn`/`unseen` target).
4. **Locking:** Compute SHA-256 checksums for every finalized clip + XML + YOLO `.txt` file and store inside `clips_manifest.csv` (`annotation_status = reviewed`, zero worker PII).

---

## 4. Recommended Export Directory Layout (Post-Approval, Encrypted & Outside OneDrive!)

```text
<ENCRYPTED_NON_ONEDRIVE_VOLUME>/consented_pilot_private/
  clips_manifest.csv               # opaque site_id/camera_id/consent_batch_id (NO names/emails!)
  dev/
    videos/                        # metadata-stripped, audio-free H.264 MP4s
    cvat_xml/                      # Layer A (PII-free <owner>)
    keyframes_1fps/
      images/
      labels/                      # Layer B (best.pt IDs: 0, 2, 5, 6, 11)
  test/
    videos/
    cvat_xml/
    keyframes_1fps/
      images/
      labels/
  private_error_crops/             # NEVER commit, upload, or publish unblurred
```

*(Keep signed consent PDFs in a **separate** encrypted folder, never adjacent to media exports!)*
