# SafeSite AI — Cloud PPE Model Training Preparation (Phase 6.4)

This directory contains the reproducible **Google Colab** training notebook and documentation for preparing a real, PPE-trained YOLO model compatible with SafeSite AI's existing `UltralyticsYOLODetector` (`backend/app/vision/detector.py`) and deterministic PPE/rule engine (`backend/app/safety/`).

> **Important:** Do **not** train on the CPU-only Windows backend workstation, do **not** install `ultralytics` locally in `backend/.venv` yet, and **never** commit `.pt`, `.onnx`, datasets, or raw test media to Git (guarded by `training/.gitignore` and root `.gitignore`).

---

## Files in This Directory

| File | Purpose |
| :--- | :--- |
| [safesite_ppe_yolo26n_colab.ipynb](safesite_ppe_yolo26n_colab.ipynb) | End-to-end Google Colab notebook (GPU check, dataset audit, class inspection, visualization, training, validation, independent test evaluation, FP/FN review, ByteTrack & CPU benchmark, export & download). |
| [README.md](README.md) | This guide: instructions, licensing, independent test-set preparation, compatibility notes, and future backend integration steps. |
| [.gitignore](.gitignore) | Blocks weights, datasets, runs, zipped exports, and test images from Git. |

---

## Quick Start — Running in Google Colab

1. Open [Google Colab](https://colab.research.google.com/) → **Upload** → select `training/safesite_ppe_yolo26n_colab.ipynb`.
2. Switch runtime to GPU: **Runtime → Change runtime type → Hardware accelerator: T4 GPU** (or better).
3. Run cells **1 → 3** to verify CUDA GPU availability and install `ultralytics` (recording exact package versions).
4. Review the **Configuration** cell (cell 4):
   - Default checkpoint: `yolo26n.pt` (subject to ByteTrack/API verification in cell 12).
   - Default dataset: `construction-ppe.yaml` (Ultralytics Construction-PPE).
   - Default settings: `imgsz=640`, `epochs=100`, `patience=25`, `seed=42`, `batch=-1` (auto-batch for Colab GPU VRAM).
5. Run cells **5 → 7** to download the dataset, verify image/label integrity and duplicate leakage, inspect the **actual** YAML class names/IDs, and visualize labeled samples.
6. Run cells **8 → 9** to train for up to 100 epochs and record validation metrics (Precision, Recall, mAP50, mAP50-95, per-class metrics, and confusion matrix).
7. *(Recommended before trusting metrics)* Prepare an **independent test set** (see section below), upload it to Colab/Drive, and run cells **10 → 11** to evaluate generalization and inspect false-positive / false-negative examples.
8. Run cell **12** to verify `ByteTrack` compatibility with `yolo26n.pt`'s NMS-free predictions and measure **CPU-only inference latency** (`device="cpu"`).
9. Run cell **13** to generate `model_card.json` (provenance, versions, SHA-256, class names, metrics) and download the archive containing `best.pt` + metadata + evaluation plots.

---

## Dataset & Model Licensing

### Dataset — Ultralytics Construction-PPE (**CC BY 4.0**)
- **Scale:** ~1,000–1,012 images (~800 train / ~200 val; **no official independent test split**).
- **License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**).
- **Requirements:** Give appropriate credit to the Ultralytics Construction-PPE creators, link to the CC BY 4.0 license, and note any changes made to labels, splits, or augmentations.
- **Limitation:** Small dataset size; validation performance alone does not prove reliability on unseen site angles, night/low-light scenes, distant workers, or severe occlusion.

### Model & Framework — Ultralytics YOLO26n (**AGPL-3.0**)
- **License:** Ultralytics software, `yolo26n.pt`, and **custom weights trained/fine-tuned with Ultralytics** default to **AGPL-3.0**.
- **Academic / research / open-source use:** Permitted under AGPL-3.0 (source code of derivative applications must be released under AGPL-3.0 if distributed or offered over a network).
- **Closed-source / commercial deployment:** Requires an **Ultralytics Enterprise License** (or switching to an Apache-2.0 detector implementation behind SafeSite AI's `ObjectDetector` protocol).

---

## SafeSite AI Class Compatibility Check

Based on Ultralytics' published `construction-ppe.yaml` documentation (the notebook **dynamically inspects** the downloaded YAML and trained `model.names` rather than hardcoding indices):

| Concept | Expected Construction-PPE Label | SafeSite AI `normalize_label()` | Matches `detector.py` Alias? |
| :--- | :--- | :--- | :---: |
| Person / Worker | `Person` | `person` | Yes (`PERSON_LABELS`) |
| Helmet | `helmet` | `helmet` | Yes (`HELMET_LABELS`) |
| No Helmet | `no_helmet` | `no helmet` | Yes (`NO_HELMET_LABELS`) |
| Reflective Vest | `vest` | `vest` | Yes (`VEST_LABELS`) |
| No Reflective Vest | `no_vest` | `no vest` | Yes (`NO_VEST_LABELS`) |
| Other dataset classes | `gloves`, `boots`, `goggles`, `no_goggle`, `no_gloves`, `no_boots`, `forklift` | Preserved in `capabilities.class_names` | Logged in detections only; not currently validated by `ppe_validator.py` |

*(If the downloaded dataset version uses different class names, cell 6 flags any mismatch immediately so no silent mapping bugs occur.)*

---

## Independent Test-Set Preparation (Do NOT Reuse `val`)

Because Construction-PPE ships only `train` and `val` splits, **do not treat `val` as your final unbiased test score** (it guides early stopping / hyperparameter choices).

Create an independent test set from **separately sourced, properly licensed images** (e.g., CC0/CC BY construction images with attribution, or your own consenting test photos — never copyrighted stock images without rights, and never images copied from `train` or `val`):

```text
independent_test/
├── images/
│   ├── site_001.jpg
│   └── ...
├── labels/
│   ├── site_001.txt    # YOLO format: <class_id> <xc> <yc> <w> <h> normalized [0..1]
│   └── ...
└── data.yaml           # MUST use the exact same class IDs/names printed by Cell 6!
```

Guidelines:
- Target **100–200+ diverse images** covering indoor/outdoor sites, bright/low light, distant/close workers, partial occlusion, helmets on/off, vests on/off, and hard negatives (orange traffic cones, yellow machinery, backpacks, caps).
- Verify image uniqueness via SHA-256 hashes (cell 10 checks for accidental overlap with `train`/`val`).
- Keep license/source attribution for every image in an `ATTRIBUTION.csv` file alongside the dataset.

---

## Expected Notebook Outputs

Inside `outputs/safesite_ppe_export/` (and zipped as `safesite_ppe_yolo26n_artifacts.zip`):
- `best.pt` — best checkpoint weights (by validation mAP).
- `model_card.json` — model SHA-256, `ultralytics`/`torch`/`numpy` versions, exact `model.names`, dataset attribution, overall & per-class metrics, independent test metrics (or `"not_run"` if no test set supplied), and CPU latency stats.
- `results.png`, `confusion_matrix.png`, `confusion_matrix_normalized.png`, PR/F1 curves.
- `sample_predictions/` and `error_review/` (false-positive / false-negative review sheets when ground-truth labels exist).

---

## Unresolved Compatibility Issues to Verify Before Backend Integration

1. **YOLO26n NMS-free dual-head + ByteTrack:** Verify cell 12 confirms `model.track(..., tracker="bytetrack.yaml")` produces populated `boxes.id`, `boxes.conf`, and `boxes.xyxy` tensors matching `UltralyticsYOLODetector.detect_and_track()`. If not, fall back to `yolo11n.pt` or adjust tracking after review.
2. **Backend dependency pinning:** Do **not** upgrade `torch`, `numpy`, or `faiss-cpu` blindly on Windows (`faiss-cpu` is pinned `<1.11.0` for Windows DLL compatibility, and `backend/.venv` currently runs `torch 2.16.0+cpu` without `torchvision`). Check the Colab `ultralytics` version in `model_card.json` and test compatibility in an isolated branch/venv later.
3. **CPU-only inference latency:** Measure cell 12's `device="cpu"` latency (`ms/frame`). Adjust `VIDEO_FRAME_INTERVAL` in `backend/.env` accordingly when deploying on CPU.
4. **Class balance:** Small PPE datasets often have fewer `no_helmet` / `no_vest` instances than positive examples — inspect per-class Recall and confusion matrix before enabling automated alerts.
5. **No local integration performed yet:** Per Phase 6.4 scope, `backend/.env`, `backend/app/vision/detector.py`, `backend/.venv`, and MongoDB remain completely unchanged.
