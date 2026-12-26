# SafeSite AI — Construction PPE Annotation Guidelines (Phase 8.2)

These guidelines define consistent ground-truth labeling rules compatible with the trained **YOLO26n `best.pt`** model (`SHA-256: 6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863`) and SafeSite AI's deterministic `ppe_validator.py`.

> **Core rule:** Never fabricate labels, guess hidden PPE, or treat model predictions as unreviewed ground truth.

---

## 1. Exact Class Schema (Do Not Reorder)

| Class ID | Exact Name | SafeSite AI Target? | Definition |
|---:|---|:---:|---|
| `0` | `helmet` | **Yes** | Rigid construction safety helmet / hard hat worn on a person's head. |
| `1` | `gloves` | Optional | Protective work gloves worn on hands. |
| `2` | `vest` | **Yes** | High-visibility / reflective safety vest or jacket worn over the torso. |
| `3` | `boots` | Optional | Safety/steel-toe work boots on feet. |
| `4` | `goggles` | Optional | Protective safety goggles/glasses on face/eyes. |
| `5` | `Person` | **Yes** | Visible human worker/person body (note capital **`P`** matches `best.pt` verbatim). |
| `6` | `no_helmet` | **Yes** | Clearly visible **exposed head** (or non-protective cap/hoodie) of a worker without a hard hat. |
| `7` | `no_goggle` | Optional | Clearly visible eyes/face without safety goggles (label consistently or omit if project does not evaluate goggles). |
| `8` | `no_gloves` | Optional | Clearly visible bare hands without gloves. |
| `9` | `no_boots` | Optional | Clearly visible footwear that is clearly not work boots. |
| `10` | `forklift` | Optional | Forklift / industrial lift truck body. |
| `11` | `no_vest` | **Yes** | Clearly visible **upper torso** of a worker wearing ordinary clothing (t-shirt/jacket/shirt) without a high-visibility vest. |

---

## 2. Bounding-Box Conventions

- Use **normalized YOLO format**: `<class_id> <x_center> <y_center> <width> <height>` in `[0.0, 1.0]`.
- Fit boxes **tightly** around the visible extent of the object (do not include empty sky, large shadows, or equipment handles unrelated to the class).
- **One box per visible instance.** A worker wearing a helmet and vest receives **3 boxes**:
  - `5` (`Person`) around the full visible body,
  - `0` (`helmet`) around the hard hat only,
  - `2` (`vest`) around the vest torso region only.
- A worker clearly lacking a helmet and vest receives **3 boxes**:
  - `5` (`Person`),
  - `6` (`no_helmet`) around the exposed head/hair region,
  - `11` (`no_vest`) around the exposed upper torso region.

---

## 3. Edge Cases: Partial Visibility, Occlusion & Ambiguity

### 3.1 Partially Visible Workers
- **Head visible, torso cropped out by frame edge:** Label `5` (`Person` visible region) + `0` (`helmet`) or `6` (`no_helmet`). Do **not** label `2` (`vest`) or `11` (`no_vest`) because the torso is not visible.
- **Torso visible, head cropped out by frame edge:** Label `5` (`Person`) + `2` (`vest`) or `11` (`no_vest`). Do **not** label `0` (`helmet`) or `6` (`no_helmet`).
- **Only legs/arm visible (< 25% of body, no head/torso):** Label `5` (`Person`) only if unmistakably human; otherwise skip. Never guess PPE classes.

### 3.2 Occlusion
- **Mild occlusion (< 50% hidden by scaffold, beam, or another worker):** Box only the visible contiguous area if the object class is still unmistakably identifiable.
- **Heavy occlusion (≥ 50% hidden) where helmet/vest presence cannot be verified:** Label `Person` if clear, and **omit** the ambiguous PPE/`no_*` label — **never label `no_helmet` or `no_vest` merely because PPE is hidden!**

### 3.3 Ambiguous PPE & Hard Negatives
- **Baseball cap, beanie, hood, welding mask, bump cap:**
  - Not a certified construction hard hat → label `6` (`no_helmet`) **only** when clearly distinguishable from a hard hat.
  - If indistinguishable at low resolution or backlighting → mark image/region `ambiguous` and record in manifest `notes`.
- **Ordinary bright orange/yellow t-shirt or raincoat without reflective strips / vest cut:**
  - Label `11` (`no_vest`) if clearly a plain shirt; if ambiguous, flag `ambiguous` rather than guessing.
- **Backpacks, tool harnesses, or hi-vis jackets partially covered by harnesses:**
  - If reflective bands/vest fabric remain clearly visible → label `2` (`vest`).
- **Hard negatives (do NOT label as PPE/Person):**
  - Traffic cones, orange barrels, painted bollards, mannequins, posters/billboards with workers, reflections in glass/mirrors, yellow hard hats resting on the ground/table (wait: label unattended helmet only if your training convention explicitly includes unworn helmets; for **independent evaluation of worker compliance**, flag unworn helmets in `notes` so they are reviewed separately!).

### 3.4 Tiny, Distant, Blurry, or Severely Dark Objects
- If a worker's head is smaller than **~12×12 pixels** or motion blur prevents reliable human verification: do **not** guess `no_helmet`/`no_vest`.
- Mark severely blurry, dark, or overexposed frames via `quality_flags` (`BLURRY`, `TOO_DARK`, `OVEREXPOSED`) and set `annotation_status = excluded` when unusable.

---

## 4. Uncertain Labels & Quality-Assurance Workflow

Use `annotation_status` in `manifest.csv`:
- `unlabeled` — raw frame registered, no labels yet.
- `in_progress` — being annotated.
- `labeled` — first annotator completed YOLO `.txt` file.
- `reviewed` — second reviewer (or QA lead) independently verified boxes, class IDs, occlusion rules, and target 5-class accuracy.
- `ambiguous` — held out pending adjudication (never count toward final accuracy without resolution).
- `excluded` — unusable (corrupt, severe blur, duplicate, annotated preview, or missing consent/license).

**Minimum QA requirements before calling a test set `READY`:**
1. Record `annotator`, `reviewer`, and `reviewed_at_utc` for every `reviewed` test image.
2. Perform **100% dual review** on the independent `test` split (small set, high impact on metrics).
3. Run `python -m training.dataset_prep.pipeline validate-labels --labels-dir <path>` to confirm zero schema errors.
4. Confirm `verify_split_integrity()` reports **0** exact SHA-256 leaks, **0** near-duplicate dHash leaks, **0** same-video leaks, and **0** same-site leaks.
5. Note class imbalance explicitly (especially `no_helmet` and `no_vest`, where current `best.pt` Colab `val` recall is `0.5970` and `0.6615`).

---

## 5. Privacy & Ethical Handling

- Never upload private CCTV footage containing identifiable workers to third-party web labeling tools without written site authorization and privacy compliance.
- Verify and record `consent_verified = true` only when written permission exists for privately captured site photos/videos.
- Temporary ByteTrack IDs in SafeSite AI never represent verified worker identities.
