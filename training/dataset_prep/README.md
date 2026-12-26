# SafeSite AI — Real Construction Media Dataset Preparation (Phase 8.2)

This toolkit prepares raw, unannotated construction-site images and videos for independent validation and future fine-tuning of SafeSite AI's YOLO26n PPE model (`best.pt`).

> **Scope safety:** Keep all raw/private media, extracted frames, populated manifests, and reports **outside `backend/storage/`** (for example under `training/dataset_work/`, which is gitignored by `training/.gitignore`). Never commit private CCTV footage, images, labels derived from private footage, or `.pt` weights.

---

## Modules

| File | Responsibility |
|---|---|
| `schema.py` | Exact 12-class `best.pt` ID map (`0..11`), 5 target SafeSite classes, manifest columns, `dataset.yaml` renderer. |
| `hashing.py` | Streaming SHA-256 + 64-bit OpenCV dHash + Union-Find clustering for exact and near-duplicate detection. |
| `quality.py` | Corrupt-file detection, resolution, Laplacian blur, brightness, contrast, and aspect-ratio checks. |
| `video_extract.py` | Streaming `cv2.VideoCapture` frame extractor (`try ... finally: release()`) preserving `source_video_id` & timestamps. |
| `annotations.py` | YOLO `.txt` bounding-box validator checking class IDs `0..11`, normalized coords, finiteness, bounds, and tiny-box warnings. |
| `splits.py` | Leakage-free cluster-level `train`/`val`/`test` splitting + cross-split leakage audit (SHA-256, dHash, video, site). |
| `pipeline.py` | CLI exposing `inventory`, `extract-frames`, `validate-labels`, `split`, and `report`. |
| `ANNOTATION_GUIDELINES.md` | Rules for `Person`/`helmet`/`no_helmet`/`vest`/`no_vest`, occlusion, partial visibility, ambiguity, and dual-review QA. |
| `LICENSING_AND_DATASETS.md` | Public PPE dataset matrix, licensing status, overlap warnings, and approval checklist. |
| `dataset_template.yaml` | YOLO `dataset.yaml` template matching `best.pt` verbatim. |
| `manifest_template.csv` | Header-only tracking manifest for provenance, licensing, quality, QA, and splits. |
| `test_dataset_prep.py` | Automated pytest tests using tiny `tmp_path` fixtures only (no fake media stored in repo). |

---

## Typical Workflow (Run From Repo Root)

Uses the existing `backend\.venv\Scripts\python.exe` (OpenCV + NumPy only — **no Torch/FAISS imports**, zero OpenMP conflicts):

```powershell
# 1. Optional: extract sampled frames from a consenting raw CCTV video
backend\.venv\Scripts\python.exe -m training.dataset_prep.pipeline extract-frames `
  --video training\dataset_work\raw_videos\siteA_clip01.mp4 `
  --out-dir training\dataset_work\raw_images\siteA_clip01 `
  --source-video-id siteA_clip01 `
  --interval-seconds 2.0

# 2. Inventory raw images/videos, compute SHA-256/dHash, run quality checks
backend\.venv\Scripts\python.exe -m training.dataset_prep.pipeline inventory `
  --media-root training\dataset_work\raw_images `
  --labels-dir training\dataset_work\labels `
  --manifest-out training\dataset_work\manifest.csv `
  --report-out training\dataset_work\readiness_report.json `
  --source-site site_a `
  --license "CC BY 4.0" `
  --attribution "Replace with exact attribution"

# 3. Validate YOLO .txt labels against best.pt's 12-class schema
backend\.venv\Scripts\python.exe -m training.dataset_prep.pipeline validate-labels `
  --labels-dir training\dataset_work\labels

# 4. Create leakage-free group splits (no shared SHA-256, dHash, video, or site across splits)
backend\.venv\Scripts\python.exe -m training.dataset_prep.pipeline split `
  --manifest training\dataset_work\manifest.csv `
  --manifest-out training\dataset_work\manifest_split.csv `
  --yaml-out training\dataset_work\dataset.yaml `
  --dataset-root training\dataset_work\prepared_dataset

# 5. Audit readiness & split integrity
backend\.venv\Scripts\python.exe -m training.dataset_prep.pipeline report `
  --manifest training\dataset_work\manifest_split.csv `
  --labels-dir training\dataset_work\labels `
  --report-out training\dataset_work\readiness_report.json
```

---

## Automated Unit Tests

```powershell
backend\.venv\Scripts\pytest.exe training/dataset_prep/test_dataset_prep.py -q
```
